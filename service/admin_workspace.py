"""Internal knowledge-management workflow. No HTTP routes are registered here."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import yaml

from scripts.chunk_documents import FRONTMATTER_RE
from service.knowledge_catalog import Catalog
from service.machine_store import CODE, kb_path, parse_machine, registered_machine_metadata
from service.scenario_store import _read_registry, validate_scenario
from service.knowledge_catalog import FirebaseCatalog, FirestoreCloudinaryCatalog


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def upload_limit() -> int:
    try:
        value = int(os.getenv("ADMIN_MAX_UPLOAD_BYTES", "20971520"))
    except ValueError:
        value = 20971520
    return max(1, min(value, 50 * 1024 * 1024))


def source_id(relative: str) -> str:
    return "source_" + hashlib.sha256(relative.encode()).hexdigest()[:24]


def source_inventory(root: Path) -> dict[str, dict]:
    """Describe the original source files without copying or modifying them."""
    records = {}
    folders = {"machines": "sop", "general": "general", "scenarios": "scenario",
               "sample_SOPs": "reference"}
    for folder, kind in folders.items():
        for path in sorted((root / folder).rglob("*")):
            if not path.is_file() or path.suffix.lower() not in (".md", ".pdf", ".json"):
                continue
            relative = path.relative_to(root).as_posix()
            meta = {}
            if path.suffix.lower() == ".md":
                text = path.read_text(encoding="utf-8-sig")
                match = FRONTMATTER_RE.match(text)
                if match:
                    meta = yaml.safe_load(match.group(1)) or {}
            elif kind == "scenario":
                meta = json.loads(path.read_text(encoding="utf-8-sig"))
            key = source_id(relative)
            records[key] = {
                "id": key, "origin": "source", "type": kind,
                "filename": path.name, "source_filename": relative,
                "machine_code": meta.get("machine_code") or meta.get("machineCode"),
                "machine_name": meta.get("machine_name"), "aliases": meta.get("aliases", []),
                "scenario_id": meta.get("id"), "version": 1,
                "uploaded_at": None, "updated_at": None,
            }
    return records


class AdminWorkspace:
    """Stage versions and track recoverable indexing operations through adapters."""

    def __init__(self, catalog: Catalog, index, root: Path | None = None,
                 scenario_registry=_read_registry, machine_metadata=registered_machine_metadata,
                 health=None):
        self.catalog = catalog
        self.index = index
        self.root = root or kb_path()
        self.scenario_registry = scenario_registry
        self.machine_metadata = machine_metadata
        self.health = health or self.service_health
        self.lock = threading.RLock()

    def documents(self) -> list[dict]:
        sources = source_inventory(self.root)
        registry = self.scenario_registry()["scenarios"]
        for record in sources.values():
            if record["type"] == "scenario" and record.get("scenario_id") in registry:
                record["updated_at"] = registry[record["scenario_id"]].get("registered_at_utc")
        stored_documents = self.catalog.list("documents")
        known_scenarios = {r.get("scenario_id") for r in sources.values() if r["type"] == "scenario"}
        known_scenarios.update(
            r.get("scenario_id") for r in stored_documents if r.get("type") == "scenario"
        )
        for scenario_id, entry in registry.items():
            if scenario_id in known_scenarios:
                continue
            key = "scenario_" + hashlib.sha256(scenario_id.encode()).hexdigest()[:24]
            scenario = entry["scenario"]
            sources[key] = {"id": key, "origin": "registry", "type": "scenario",
                            "filename": entry["source_filename"],
                            "source_filename": "scenarios/" + entry["source_filename"],
                            "scenario_id": scenario_id, "machine_code": scenario["machineCode"],
                            "version": 1, "uploaded_at": None, "updated_at": entry.get("registered_at_utc")}
        try:
            counts = self.index.counts()
        except Exception:
            counts = None
        for record in sources.values():
            record["chunk_count"] = counts.get((record["type"], record["source_filename"]), 0) if counts is not None else 0
            record["index_status"] = ("unknown" if counts is None else
                                      "indexed" if record["chunk_count"] else "not_indexed")
        sources.update({r["id"]: r for r in stored_documents})
        return sorted(sources.values(), key=lambda r: r["filename"].casefold())

    def document(self, key: str) -> dict:
        stored = self.catalog.get("documents", key)
        if stored:
            return stored
        source = next((r for r in self.documents() if r["id"] == key), None)
        if not source:
            raise KeyError(key)
        return source

    def read_document(self, key: str) -> bytes:
        record = self.document(key)
        if record.get("secure_url") or record.get("storage_path"):
            return self.catalog.get_blob(record.get("secure_url") or record["storage_path"])
        if record.get("origin") == "registry":
            scenario = self.scenario_registry()["scenarios"][record["scenario_id"]]["scenario"]
            return json.dumps(scenario, ensure_ascii=False, indent=2).encode()
        source = source_inventory(self.root)[key]
        return (self.root / source["source_filename"]).read_bytes()

    def machines(self) -> list[dict]:
        try:
            counts = self.index.machine_counts()
        except Exception:
            counts = {}
        machines = {}
        for record in source_inventory(self.root).values():
            code = record.get("machine_code")
            if record["type"] == "sop" and code:
                machines[code] = {"id": code, "code": code, "name": record.get("machine_name") or code,
                                  "aliases": record.get("aliases", []), "description": "",
                                  "status": "active", "chunk_count": counts.get(code, 0)}
        for code, meta in self.machine_metadata().items():
            machines[code] = {"id": code, "code": code, "name": meta["name"], "aliases": meta["aliases"],
                              "description": "", "status": "active", "chunk_count": counts.get(code, 0)}
        machines.update({r["code"]: {**r, "chunk_count": counts.get(r["code"], 0)}
                         for r in self.catalog.list("machines")})
        return sorted(machines.values(), key=lambda r: r["code"])

    def save_machine(self, code: str, name: str, description: str = "", aliases: list[str] | None = None) -> dict:
        if not CODE.fullmatch(code) or not name.strip():
            raise ValueError("A valid machine code and name are required.")
        with self.lock:
            prior = next((r for r in self.machines() if r["code"] == code), None)
            record = {"id": code, "code": code, "name": name.strip(), "description": description,
                      "aliases": aliases or [], "status": (prior or {}).get("status", "active"),
                      "updated_at": now()}
            self.catalog.put("machines", code, record)
        return record

    def deactivate_machine(self, code: str, confirmed: bool = False) -> dict:
        if not confirmed:
            raise ValueError("Confirmation is required.")
        with self.lock:
            prior = next((r for r in self.machines() if r["code"] == code), None)
            if not prior:
                raise KeyError(code)
            record = {**prior, "status": "inactive", "updated_at": now()}
            self.catalog.put("machines", code, record)
        return record

    def activate_machine(self, code: str, confirmed: bool = False) -> dict:
        if not confirmed:
            raise ValueError("Confirmation is required.")
        with self.lock:
            prior = next((r for r in self.machines() if r["code"] == code), None)
            if not prior:
                raise KeyError(code)
            record = {**prior, "status": "active", "updated_at": now()}
            self.catalog.put("machines", code, record)
        return record

    def stage(self, filename: str, data: bytes, machine_code: str | None = None,
              document_id: str | None = None) -> dict:
        """A supplied document ID explicitly creates a new version of that document."""
        suffix = Path(filename).suffix.lower()
        if suffix not in (".md", ".pdf", ".json", ".txt"):
            raise ValueError("Use Markdown, PDF, TXT, or scenario JSON.")
        if not data:
            raise ValueError("The file is empty.")
        if len(data) > upload_limit():
            raise ValueError("The file exceeds the upload size limit.")
        with self.lock:
            prior = self.document(document_id) if document_id else None
            if prior and prior["type"] in ("general", "reference"):
                raise ValueError("This source is available for reference only.")
            kind = "scenario" if suffix == ".json" else "sop"
            if prior and prior["type"] != kind:
                raise ValueError("A replacement must have the same document type.")
            scenario_id = None
            machine_name = (prior or {}).get("machine_name")
            aliases = list((prior or {}).get("aliases") or [])
            if kind == "scenario":
                scenario = validate_scenario(json.loads(data.decode("utf-8-sig")))
                scenario_id = scenario["id"]
                machine_code = scenario["machineCode"]
                if prior and prior.get("scenario_id") != scenario_id:
                    raise ValueError("A replacement must keep the scenario ID.")
                if any(r.get("scenario_id") == scenario_id and r["id"] != document_id for r in self.documents()):
                    raise ValueError("This scenario ID already belongs to another document.")
            elif suffix == ".md":
                parsed = parse_machine(data.decode("utf-8-sig"), machine_code)
                machine_code = parsed["code"]
                machine_name = parsed["name"]
                aliases = parsed["aliases"]
            elif not machine_code or not CODE.fullmatch(machine_code):
                raise ValueError("A PDF or text file needs a machine code such as VM-DISP.")
            if kind != "scenario" and machine_code and not machine_name:
                known = next((m for m in self.machines() if m.get("code") == machine_code), None)
                if known:
                    machine_name = known.get("name")
                    if not aliases:
                        aliases = list(known.get("aliases") or [])
            key = document_id or uuid.uuid4().hex
            version = (prior or {}).get("version", 0) + 1
            folder = "scenarios" if kind == "scenario" else "machines/" + str(machine_code)
            storage_path = f"knowledge-base/{folder}/{key}/v{version}-{uuid.uuid4().hex}{suffix}"
            record = {
                **(prior or {}), "id": key, "origin": (prior or {}).get("origin", "upload"),
                "type": kind, "filename": filename, "machine_code": machine_code,
                "machine_name": machine_name, "aliases": aliases,
                "scenario_id": scenario_id, "version": version, "storage_path": storage_path,
                "source_filename": (prior or {}).get("source_filename") or f"managed/{key}/{filename}",
                "uploaded_at": (prior or {}).get("uploaded_at") or now(), "updated_at": now(),
                "index_status": "pending", "operation": "index", "index_error": None,
                "chunk_count": (prior or {}).get("chunk_count", 0),
                "indexed_version": (prior or {}).get("indexed_version", 0),
                "previous_storage_paths": [*(prior or {}).get("previous_storage_paths", []),
                                           *([(prior or {})["storage_path"]] if (prior or {}).get("storage_path") else [])],
            }
            upload_info = self.catalog.put_blob(
                storage_path,
                data,
                mimetypes.guess_type(filename)[0] or "application/octet-stream",
            )
            if isinstance(upload_info, dict):
                record["public_id"] = upload_info.get("public_id") or storage_path
                if upload_info.get("secure_url"):
                    record["secure_url"] = upload_info["secure_url"]
            self.catalog.put("documents", key, record)
            return record

    def process(self, key: str) -> dict:
        with self.lock:
            record = self.document(key)
            if record.get("operation") == "delete":
                raise ValueError("Use the deletion retry for this document.")
            record = {**record, "index_status": "indexing", "operation": "index", "index_error": None}
            self.catalog.put("documents", key, record)
            try:
                count = self.index.index(record, self.read_document(key))
            except Exception as exc:
                self.catalog.put("documents", key, {**record, "index_status": "failed", "index_error": str(exc)})
                raise
            result = {**record, "index_status": "indexed", "indexed_version": record["version"],
                      "chunk_count": count, "last_indexed_at": now(), "index_error": None}
            self.catalog.put("documents", key, result)
            return result

    def delete_document(self, key: str) -> dict:
        """Remove an admin upload from storage, metadata, and dynamic chunks."""
        with self.lock:
            record = self.document(key)
            if record.get("origin") != "upload":
                raise PermissionError("Original prepacked knowledge cannot be deleted.")
            if record["type"] in ("general", "reference"):
                raise PermissionError("This source is available for reference only.")
            record = {**record, "operation": "delete", "index_status": "deleting", "index_error": None}
            self.catalog.put("documents", key, record)
            try:
                self.index.remove(record)
                paths = list(record.get("previous_storage_paths") or [])
                if record.get("storage_path"):
                    paths.append(record["storage_path"])
                for path in dict.fromkeys(paths):
                    try:
                        self.catalog.delete_blob(path)
                    except KeyError:
                        pass
                self.catalog.delete("documents", key)
            except Exception as exc:
                self.catalog.put("documents", key, {**record, "index_status": "failed", "index_error": str(exc)})
                raise
            return {"id": key, "status": "deleted"}

    def archive(self, key: str, confirmed: bool = False) -> dict:
        if not confirmed:
            raise ValueError("Confirmation is required.")
        with self.lock:
            record = self.document(key)
            if record["type"] in ("general", "reference"):
                raise ValueError("This source is available for reference only.")
            record = {**record, "operation": "delete", "index_status": "deleting", "index_error": None}
            self.catalog.put("documents", key, record)
            try:
                self.index.remove(record)
            except Exception as exc:
                self.catalog.put("documents", key, {**record, "index_status": "failed", "index_error": str(exc)})
                raise
            result = {**record, "index_status": "archived", "chunk_count": 0, "updated_at": now()}
            self.catalog.put("documents", key, result)
            return result

    def retry(self, key: str) -> dict:
        record = self.document(key)
        return self.archive(key, confirmed=True) if record.get("operation") == "delete" else self.process(key)

    def overview(self) -> dict:
        documents = self.documents()
        try:
            chunks = self.index.total_chunks()
        except Exception:
            chunks = None
        if isinstance(self.catalog, FirestoreCloudinaryCatalog):
            storage_mode = "cloudinary"
        else:
            remote = getattr(self.catalog, "remote", self.catalog)
            storage_mode = "firebase" if isinstance(remote, FirebaseCatalog) else "local"
        return {
            "machines": len(self.machines()),
            "sops": sum(r["type"] == "sop" for r in documents),
            "scenarios": sum(r["type"] == "scenario" for r in documents),
            "indexed_chunks": chunks,
            "indexed_files": sum(r.get("index_status") == "indexed" for r in documents),
            "pending_files": sum(r.get("index_status") in ("pending", "indexing", "deleting") for r in documents),
            "failed_files": sum(r.get("index_status") == "failed" for r in documents),
            "last_indexed_at": max((r.get("last_indexed_at") or "" for r in documents), default="") or None,
            "storage_mode": storage_mode,
            "services": self.health(chunks),
        }

    def service_health(self, chunks: int | None) -> dict:
        from service.ollama_client import CHAT_MODEL, EMBED_MODEL, installed_models, model_is_installed
        services = {"ChromaDB": "Available" if chunks is not None else "Unavailable",
                    "Ollama": "Unavailable"}
        if isinstance(self.catalog, FirestoreCloudinaryCatalog):
            services["Firestore"] = "Unavailable"
            services["Cloudinary"] = "Unavailable"
            try:
                self.catalog.firestore.collection("rag_machines").limit(1).get()
                services["Firestore"] = "Connected"
            except Exception:
                pass
            try:
                services["Cloudinary"] = "Connected" if self.catalog.storage.ping() else "Unavailable"
            except Exception:
                pass
        else:
            services["Firebase"] = "Not configured"
            remote = getattr(self.catalog, "remote", self.catalog)
            if isinstance(remote, FirebaseCatalog):
                try:
                    remote.firestore.collection("rag_machines").limit(1).get()
                    services["Firebase"] = "Connected" if remote.bucket.exists() else "Storage unavailable"
                except Exception:
                    services["Firebase"] = "Unavailable"
        try:
            models = installed_models()
            services["Ollama"] = ("Ready" if all(model_is_installed(m, models) for m in (CHAT_MODEL, EMBED_MODEL))
                                   else "Configured model missing")
        except Exception:
            pass
        return services
