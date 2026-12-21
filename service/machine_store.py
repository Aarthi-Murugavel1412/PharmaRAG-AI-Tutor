"""Persistent machine registrations and incremental SOP indexing."""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from scripts.chunk_documents import (
    FRONTMATTER_RE, HEADING_RE, SOPChunk, _read_sop, chunk_sop_sections,
    create_chunks, load_nomic_tokenizer, load_settings, resolve_project_path,
)
from scripts.reindex_knowledge_base import backup_collection, embed_texts
from service.scenario_store import LOCK as SCENARIO_LOCK, _resolve_path, existing_collection
from service.knowledge_catalog import local_records

ROOT = Path(__file__).resolve().parents[1]
LOCK = threading.RLock()
CODE = re.compile(r"VM-[A-Z0-9]+(?:-[A-Z0-9]+)*\Z")


class MachineValidationError(ValueError):
    pass


def machine_registry_path() -> Path:
    return _resolve_path(os.getenv("MACHINE_REGISTRY_PATH", ""), ROOT / "data" / "registered_machines.json")


def kb_path() -> Path:
    return resolve_project_path(load_settings()["kb_dir"])


def read_machine_registry() -> dict:
    path = machine_registry_path()
    if not path.exists():
        return {"schema_version": 1, "machines": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Could not read machine registry {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("machines"), dict):
        raise RuntimeError(f"Unsupported machine registry at {path}.")
    return data


def write_machine_registry(data: dict) -> None:
    path = machine_registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def parse_machine(markdown: Any, expected_code: str | None = None) -> dict:
    if not isinstance(markdown, str) or not markdown.strip():
        raise MachineValidationError("markdown must contain a machine SOP.")
    front = FRONTMATTER_RE.match(markdown)
    if not front:
        raise MachineValidationError("Markdown must begin with YAML front matter.")
    try:
        metadata = yaml.safe_load(front.group(1))
    except yaml.YAMLError as exc:
        raise MachineValidationError("The YAML front matter is malformed.") from exc
    if not isinstance(metadata, dict):
        raise MachineValidationError("YAML front matter must be a mapping.")
    for key in ("doc_type", "scope", "machine_code", "machine_name"):
        if not isinstance(metadata.get(key), str) or not metadata[key].strip():
            raise MachineValidationError(f"{key} is required in the YAML metadata.")
    code = metadata["machine_code"].strip()
    if metadata["doc_type"] != "machine" or metadata["scope"] != "machine_specific":
        raise MachineValidationError("Use doc_type: machine and scope: machine_specific.")
    if not CODE.fullmatch(code):
        raise MachineValidationError("machine_code must be a code such as VM-TEST.")
    if expected_code is not None and expected_code != code:
        raise MachineValidationError("machineCode must match the YAML machine_code.")
    aliases = metadata.get("aliases")
    if not isinstance(aliases, list) or any(not isinstance(a, str) or not a.strip() for a in aliases):
        raise MachineValidationError("aliases must be a list of non-empty strings.")
    aliases = [a.strip() for a in aliases]
    if len({a.casefold() for a in aliases}) != len(aliases):
        raise MachineValidationError("aliases must not contain duplicates.")
    body = markdown[front.end():].strip()
    title = re.search(r"(?m)^#[ \t]+(.+?)[ \t]*\r?$", body)
    headings = list(HEADING_RE.finditer(body + "\n"))
    if not title or not headings:
        raise MachineValidationError("Markdown needs a # title and at least one ## section.")
    sections = []
    seen = set()
    for index, heading in enumerate(headings):
        name = heading.group(1).strip()
        end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
        content = body[heading.end():end].strip()
        if not name or not content or name.casefold() in seen:
            raise MachineValidationError("Each ## section needs a unique heading and non-empty content.")
        seen.add(name.casefold())
        sections.append((name, content))
    return {
        "code": code, "name": metadata["machine_name"].strip(), "scope": metadata["scope"],
        "aliases": aliases, "title": title.group(1).strip(), "sections": sections,
    }


@lru_cache(maxsize=1)
def tokenizer():
    return load_nomic_tokenizer()


def _static_documents(root: Path) -> dict[str, tuple[str, str]]:
    documents = {}
    for path in sorted((root / "machines").rglob("*.md")):
        code, _, _, filename, _, _ = _read_sop(path, root)
        if code in documents:
            raise RuntimeError(f"Duplicate machine code {code} in the source pack.")
        documents[code] = (filename, path.read_text(encoding="utf-8-sig"))
    return documents


def registered_machine_metadata() -> dict[str, dict]:
    registry = read_machine_registry()
    return {
        code: parse_machine(entry["markdown"], code)
        for code, entry in registry["machines"].items()
    }


def document_chunks(
    markdown: str, filename: str, code: str, chunk_size: int = 400, overlap: int = 50,
) -> list[SOPChunk]:
    parsed = parse_machine(markdown, code)
    return chunk_sop_sections(
        code, parsed["scope"], parsed["aliases"], filename, parsed["title"], parsed["sections"],
        hashlib.sha256(markdown.encode("utf-8")).hexdigest(), tokenizer(), chunk_size, overlap,
    )


def machine_chunks(root: Path, overrides: dict, chunk_size: int = 400, overlap: int = 50) -> list[SOPChunk]:
    base = create_chunks(root, tokenizer=tokenizer(), chunk_size=chunk_size, overlap=overlap)
    chunks = [c for c in base if c.metadata["machine_code"] not in overrides]
    for code, entry in overrides.items():
        chunks.extend(document_chunks(entry["markdown"], entry["source_filename"], code, chunk_size, overlap))
    replaced_sources = {
        r["source_filename"] for r in local_records("documents")
        if r.get("origin") == "source" and r.get("type") == "sop"
        and (r.get("indexed_version", 0) or r.get("index_status") == "archived")
    }
    return [c for c in chunks if c.metadata["source_filename"] not in replaced_sources]


def _rows(collection: Any, ids: list[str]) -> dict[str, dict]:
    if not ids:
        return {}
    result = collection.get(ids=ids, include=["documents", "metadatas", "embeddings"])
    vectors = result["embeddings"]
    return {
        key: {
            "document": result["documents"][i], "metadata": result["metadatas"][i],
            "embedding": vectors[i].tolist() if hasattr(vectors[i], "tolist") else vectors[i],
        }
        for i, key in enumerate(result["ids"])
    }


def _apply(collection: Any, chunks: list[SOPChunk], vectors: list[list[float]], stale: set[str], save=None) -> None:
    ids = [chunk.id for chunk in chunks]
    before = _rows(collection, sorted(set(ids) | stale))
    try:
        if ids:
            collection.upsert(
                ids=ids, documents=[c.text for c in chunks],
                metadatas=[c.metadata for c in chunks], embeddings=vectors,
            )
        if stale:
            collection.delete(ids=sorted(stale))
        if save:
            save()
    except Exception:
        changed = sorted((set(ids) | stale) - set(before))
        if changed:
            collection.delete(ids=changed)
        if before:
            collection.upsert(
                ids=list(before), documents=[r["document"] for r in before.values()],
                metadatas=[r["metadata"] for r in before.values()],
                embeddings=[r["embedding"] for r in before.values()],
            )
        raise


def _machine_ids(collection: Any, code: str) -> set[str]:
    result = collection.get(where={"$and": [
        {"record_type": "sop_chunk"}, {"machine_code": code},
    ]}, include=["metadatas"])
    return {record_id for record_id in result["ids"] if record_id.startswith("sopchunk:")}


def register_machine(markdown: str, expected_code: str | None = None) -> dict:
    parsed = parse_machine(markdown, expected_code)
    code = parsed["code"]
    settings = load_settings()
    with LOCK:
        registry = read_machine_registry()
        original = _static_documents(kb_path())
        prior = registry["machines"].get(code)
        filename = prior["source_filename"] if prior else original.get(
            code, (f"machines/machine_{code}.md", "")
        )[0]
        chunks = document_chunks(markdown, filename, code)
        collection = existing_collection()
        old_ids = _machine_ids(collection, code)
        desired_ids = {c.id for c in chunks}
        if len(desired_ids) != len(chunks):
            raise MachineValidationError("The SOP produces duplicate chunk IDs.")
        # Identical registrations retain their existing embeddings.
        old = _rows(collection, sorted(old_ids))
        changed = [c for c in chunks if c.id not in old or
                   old[c.id]["document"] != c.text or old[c.id]["metadata"] != c.metadata]
        vectors = embed_texts([c.text for c in changed], settings["ollama_base_url"], settings["embed_model"])
        entry = {
            "markdown": markdown, "source_filename": filename,
            "registered_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        updated = {**registry, "machines": {**registry["machines"], code: entry}}
        _apply(collection, changed, vectors, old_ids - desired_ids, lambda: write_machine_registry(updated))
    return {
        "status": "indexed", "machineCode": code, "chunks": len(chunks),
        "aliases": parsed["aliases"], "sourceFilename": filename,
        "replaced": bool(prior or code in original or old_ids),
        "removedChunks": len(old_ids - desired_ids),
    }


def reindex_all() -> dict:
    """Rebuild managed sources while retaining legacy and unrelated records."""
    from scripts.index_general_controls import general_chunks
    from service.scenario_store import _read_registry, scenario_chunks

    settings = load_settings()
    root = kb_path()
    with LOCK, SCENARIO_LOCK:
        registry = read_machine_registry()
        originals = _static_documents(root)
        overrides = registry["machines"]
        chunks = machine_chunks(root, overrides)
        chunks.extend(general_chunks(root))
        scenarios = _read_registry()["scenarios"]
        for entry in scenarios.values():
            for piece in scenario_chunks(entry["scenario"], entry["source_filename"]):
                chunks.append(SOPChunk(piece["id"], piece["text"], piece["metadata"]))
        if len({c.id for c in chunks}) != len(chunks):
            raise RuntimeError("Reindex produced duplicate chunk IDs.")
        collection = existing_collection()
        known_codes = set(originals) | set(overrides)
        old_ids = set().union(*(_machine_ids(collection, code) for code in known_codes))
        desired = {c.id for c in chunks}
        old = _rows(collection, sorted(desired))
        changed = [c for c in chunks if c.id not in old or
                   old[c.id]["document"] != c.text or old[c.id]["metadata"] != c.metadata]
        vectors = embed_texts([c.text for c in changed], settings["ollama_base_url"], settings["embed_model"])
        backup = backup_collection(collection, ROOT / "data" / "chroma_backups")
        _apply(collection, changed, vectors, old_ids - desired)
    return {
        "status": "ok", "machines": len(known_codes), "scenarios": len(scenarios),
        "chunks": len(chunks), "removedChunks": len(old_ids - desired), "backup": str(backup),
    }
