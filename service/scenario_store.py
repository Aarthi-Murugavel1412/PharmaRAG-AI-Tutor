"""Persistent scenario registration and indexing for the Task 4 API routes."""

from __future__ import annotations

import hashlib
import json
import math
import os
import threading
from collections.abc import Mapping
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

import chromadb
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
COLLECTION_NAME = "pharma_sop"
SCENARIO_REGISTRY_ENV = "SCENARIO_REGISTRY_PATH"
LOCK = threading.RLock()


def create_http_opener():
    """Build a proxy-free opener without inheriting an unusable Avast key-log path."""
    keylog_path = os.environ.pop("SSLKEYLOGFILE", None)
    try:
        return build_opener(ProxyHandler({}))
    finally:
        if keylog_path is not None:
            os.environ["SSLKEYLOGFILE"] = keylog_path


HTTP = create_http_opener()


class ScenarioValidationError(ValueError):
    """Raised when a scenario is missing required structure or content."""


class ScenarioNotFoundError(KeyError):
    """Raised when a requested registered scenario does not exist."""


def _resolve_path(value: str, default: Path) -> Path:
    path = Path(value).expanduser() if value else default
    return path.resolve() if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def chroma_path() -> Path:
    return _resolve_path(os.getenv("CHROMA_DIR", ""), PROJECT_ROOT.parent / "jss-pharma-rag-demo" / "chroma_db")


def registry_path() -> Path:
    return _resolve_path(
        os.getenv(SCENARIO_REGISTRY_ENV, ""),
        PROJECT_ROOT / "data" / "registered_scenarios.json",
    )


def _nonempty_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ScenarioValidationError(f"'{field}' must be a non-empty string.")
    return value


def validate_scenario(payload: Any) -> dict[str, Any]:
    """Validate and return a JSON-compatible scenario object."""
    if not isinstance(payload, Mapping):
        raise ScenarioValidationError("Scenario request body must be a JSON object.")

    scenario_id = _nonempty_text(payload.get("id"), "id")
    if len(scenario_id) > 128 or any(char in scenario_id for char in ("/", "\\", "\x00")):
        raise ScenarioValidationError("'id' must be at most 128 characters and contain no path separators.")
    _nonempty_text(payload.get("machineCode"), "machineCode")
    for field in ("title", "description", "learningObjective", "faultCondition", "targetParameter"):
        _nonempty_text(payload.get(field), field)

    initial_state = payload.get("initialState")
    if not isinstance(initial_state, Mapping):
        raise ScenarioValidationError("'initialState' must be a JSON object.")

    guidance = payload.get("ragGuidance")
    if not isinstance(guidance, Mapping):
        raise ScenarioValidationError("'ragGuidance' must be a JSON object.")
    hints = guidance.get("socraticHints")
    if not isinstance(hints, list) or not hints:
        raise ScenarioValidationError("'ragGuidance.socraticHints' must be a non-empty array of strings.")
    for index, hint in enumerate(hints):
        _nonempty_text(hint, f"ragGuidance.socraticHints[{index}]")
    _nonempty_text(guidance.get("expectedDecision"), "ragGuidance.expectedDecision")
    _nonempty_text(guidance.get("scientificRationale"), "ragGuidance.scientificRationale")

    # The ASGI JSON parser already constrains normal requests to JSON values;
    # this round-trip also catches non-serializable payloads passed internally.
    try:
        return json.loads(json.dumps(dict(payload), ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise ScenarioValidationError(f"Scenario contains a non-JSON value: {exc}") from exc


def _source_filename(scenario_id: str, requested: Any = None) -> str:
    if requested is not None:
        name = _nonempty_text(requested, "source_filename")
        return Path(name.replace("\\", "/")).name

    scenario_dir = _resolve_path(os.getenv("KB_DIR", "./knowledge_base"), PROJECT_ROOT / "knowledge_base") / "scenarios"
    for path in sorted(scenario_dir.glob("*.json")) if scenario_dir.is_dir() else []:
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("id") == scenario_id:
                return path.name
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            continue
    return f"{scenario_id}.json"


def scenario_chunks(scenario: Mapping[str, Any], source_filename: str) -> list[dict[str, Any]]:
    scenario_id = str(scenario["id"])
    machine_code = str(scenario["machineCode"])
    guidance = scenario["ragGuidance"]
    safe_context = "\n".join(
        (
            f"Scenario: {scenario['title']}",
            f"Description: {scenario['description']}",
            f"Learning objective: {scenario['learningObjective']}",
            "Initial state: "
            + json.dumps(scenario["initialState"], ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            f"Fault condition: {scenario['faultCondition']}",
            f"Target parameter: {scenario['targetParameter']}",
        )
    )
    solution = "\n".join(
        (
            f"Scenario: {scenario['title']}",
            "Socratic hints:",
            *[f"- {hint}" for hint in guidance["socraticHints"]],
            f"Expected decision: {guidance['expectedDecision']}",
            f"Scientific rationale: {guidance['scientificRationale']}",
        )
    )

    chunks: list[dict[str, Any]] = []
    for chunk_type, is_solution, text in (
        ("safe_context", False, safe_context),
        ("solution", True, solution),
    ):
        chunk_id = "scenario:" + hashlib.sha256(
            f"{scenario_id}\0{chunk_type}".encode("utf-8")
        ).hexdigest()[:32]
        chunks.append(
            {
                "id": chunk_id,
                "text": text,
                "metadata": {
                    "record_type": "scenario_chunk",
                    "scenario_id": scenario_id,
                    "machine_code": machine_code,
                    "chunk_type": chunk_type,
                    "is_solution": is_solution,
                    "source_filename": source_filename,
                    "chunk_id": chunk_id,
                    "scenario_title": str(scenario["title"]),
                },
            }
        )
    return chunks


@lru_cache(maxsize=4)
def _persistent_collection(path_text: str) -> Any:
    client = chromadb.PersistentClient(path=path_text)
    return client, client.get_collection(name=COLLECTION_NAME)


def existing_collection() -> Any:
    """Open the current collection.

    The default is the existing on-disk Chroma database. CHROMA_HOST is an
    optional server address and is used only when it is set, so the persistent
    knowledge base is not replaced by an empty server.
    """
    host = os.getenv("CHROMA_HOST", "").strip()
    if host:
        port = int(os.getenv("CHROMA_PORT", "8000"))
        client = chromadb.HttpClient(host=host, port=port)
        return client.get_collection(name=COLLECTION_NAME)
    path = chroma_path().resolve()
    if not (path / "chroma.sqlite3").is_file():
        raise RuntimeError(f"Existing ChromaDB was not found at {path}.")
    return _persistent_collection(str(path))[1]


def _collection() -> Any:
    return existing_collection()


def _embed(texts: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    request = Request(
        f"{OLLAMA_BASE_URL}/api/embed",
        data=json.dumps({"model": EMBED_MODEL, "input": texts, "keep_alive": 0}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with HTTP.open(request, timeout=180) as response:
            payload = json.load(response)
    except (OSError, HTTPError, URLError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"Ollama embedding request failed at {OLLAMA_BASE_URL} for {EMBED_MODEL}. "
            f"Check that Ollama is running and the model is available. Details: {exc}"
        ) from exc
    raw_vectors = payload.get("embeddings") if isinstance(payload, dict) else None
    if not isinstance(raw_vectors, list) or len(raw_vectors) != len(texts):
        raise RuntimeError("Ollama returned an unexpected number of scenario embeddings.")
    for vector in raw_vectors:
        if not isinstance(vector, list) or not vector:
            raise RuntimeError("Ollama returned an empty scenario embedding.")
        if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in vector):
            raise RuntimeError("Ollama returned an invalid scenario embedding.")
        vectors.append([float(value) for value in vector])
    if len({len(vector) for vector in vectors}) != 1:
        raise RuntimeError("Ollama returned inconsistent scenario embedding dimensions.")
    return vectors


def _read_registry() -> dict[str, Any]:
    path = registry_path()
    if not path.exists():
        return {"schema_version": 1, "scenarios": {}}
    try:
        registry = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not read registered scenario store {path}: {exc}") from exc
    if not isinstance(registry, dict) or registry.get("schema_version") != 1 or not isinstance(
        registry.get("scenarios"), dict
    ):
        raise RuntimeError(f"Registered scenario store {path} has an unsupported structure.")
    return registry


def _write_registry(registry: dict[str, Any]) -> None:
    path = registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _scenario_rows(collection: Any, scenario_id: str) -> dict[str, Any]:
    rows = collection.get(
        where={"scenario_id": scenario_id},
        include=["documents", "metadatas", "embeddings"],
    )
    embeddings = rows.get("embeddings")
    records = []
    for index, record_id in enumerate(rows.get("ids") or []):
        raw_embedding = embeddings[index] if embeddings is not None else None
        embedding = raw_embedding.tolist() if hasattr(raw_embedding, "tolist") else raw_embedding
        records.append(
            {
                "id": record_id,
                "document": (rows.get("documents") or [])[index],
                "metadata": (rows.get("metadatas") or [])[index],
                "embedding": embedding,
            }
        )
    return {"records": records}


def _restore_scenario_rows(collection: Any, scenario_id: str, snapshot: dict[str, Any]) -> None:
    current = collection.get(where={"scenario_id": scenario_id}, include=["metadatas"])
    current_ids = current.get("ids") or []
    if current_ids:
        collection.delete(ids=current_ids)
    records = snapshot["records"]
    if records:
        collection.upsert(
            ids=[row["id"] for row in records],
            documents=[row["document"] for row in records],
            metadatas=[row["metadata"] for row in records],
            embeddings=[row["embedding"] for row in records],
        )


def register_scenario(payload: Any) -> dict[str, Any]:
    scenario_payload = dict(payload) if isinstance(payload, Mapping) else payload
    requested_filename = (
        scenario_payload.pop("source_filename", None) if isinstance(scenario_payload, dict) else None
    )
    scenario = validate_scenario(scenario_payload)
    scenario_id = scenario["id"]
    filename = _source_filename(scenario_id, requested_filename)
    chunks = scenario_chunks(scenario, filename)
    vectors = _embed([chunk["text"] for chunk in chunks])

    with LOCK:
        registry = _read_registry()
        previous_entry = registry["scenarios"].get(scenario_id)
        collection = _collection()
        prior_rows = _scenario_rows(collection, scenario_id)
        previous_ids = {row["id"] for row in prior_rows["records"]}
        desired_ids = {chunk["id"] for chunk in chunks}
        try:
            collection.upsert(
                ids=[chunk["id"] for chunk in chunks],
                documents=[chunk["text"] for chunk in chunks],
                metadatas=[chunk["metadata"] for chunk in chunks],
                embeddings=vectors,
            )
            stale_ids = sorted(previous_ids - desired_ids)
            if stale_ids:
                collection.delete(ids=stale_ids)
            new_registry = {
                **registry,
                "scenarios": {
                    **registry["scenarios"],
                    scenario_id: {
                        "scenario": scenario,
                        "source_filename": filename,
                        "registered_at_utc": datetime.now(timezone.utc).isoformat(),
                    },
                },
            }
            _write_registry(new_registry)
        except Exception:
            _restore_scenario_rows(collection, scenario_id, prior_rows)
            raise

    return {
        "status": "updated" if previous_entry is not None else "registered",
        "scenarioId": scenario_id,
        "sourceFilename": filename,
        "chunkCount": len(chunks),
        "chunkIds": [chunk["id"] for chunk in chunks],
    }


def delete_scenario(scenario_id: str) -> dict[str, Any]:
    with LOCK:
        registry = _read_registry()
        if scenario_id not in registry["scenarios"]:
            raise ScenarioNotFoundError(scenario_id)
        collection = _collection()
        prior_rows = _scenario_rows(collection, scenario_id)
        ids = [row["id"] for row in prior_rows["records"]]
        new_registry = {
            **registry,
            "scenarios": {
                key: value for key, value in registry["scenarios"].items() if key != scenario_id
            },
        }
        try:
            if ids:
                collection.delete(ids=ids)
            _write_registry(new_registry)
        except Exception:
            _restore_scenario_rows(collection, scenario_id, prior_rows)
            raise
    return {"status": "deleted", "scenarioId": scenario_id, "deletedChunkCount": len(ids)}


def registered_scenario_ids() -> list[str]:
    with LOCK:
        return sorted(_read_registry()["scenarios"])


def scenario_chunk_records(scenario_id: str | None = None) -> list[dict[str, Any]]:
    collection = _collection()
    where: dict[str, Any] = {"record_type": "scenario_chunk"}
    if scenario_id:
        where = {"$and": [where, {"scenario_id": scenario_id}]}
    result = collection.get(where=where, include=["documents", "metadatas"])
    return [
        {
            "id": record_id,
            "document": (result.get("documents") or [])[index],
            "metadata": (result.get("metadatas") or [])[index],
        }
        for index, record_id in enumerate(result.get("ids") or [])
    ]
