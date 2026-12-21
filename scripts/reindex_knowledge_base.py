"""Back up the current collection, then idempotently upsert machine SOP chunks."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import chromadb
if __package__:
    from .chunk_documents import SOPChunk, create_chunks, load_settings, resolve_project_path
else:
    from chunk_documents import SOPChunk, create_chunks, load_settings, resolve_project_path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
from service.scenario_store import HTTP
COLLECTION_NAME = "pharma_sop"
MANAGED_ID_PREFIX = "sopchunk:"
EMBED_BATCH_SIZE = 8


def embed_texts(texts: list[str], base_url: str, model: str) -> list[list[float]]:
    vectors: list[list[float]] = []
    for offset in range(0, len(texts), EMBED_BATCH_SIZE):
        batch = texts[offset : offset + EMBED_BATCH_SIZE]
        request = Request(
            f"{base_url}/api/embed",
            data=json.dumps({"model": model, "input": batch, "keep_alive": 0}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with HTTP.open(request, timeout=180) as response:
            payload = json.load(response)
        batch_vectors = payload.get("embeddings") if isinstance(payload, dict) else None
        if not isinstance(batch_vectors, list) or len(batch_vectors) != len(batch):
            raise ValueError("Ollama returned an unexpected number of embeddings.")
        for vector in batch_vectors:
            if not isinstance(vector, list) or not vector:
                raise ValueError("Ollama returned an empty embedding.")
            if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in vector):
                raise ValueError("Ollama returned a non-numeric or non-finite embedding value.")
            vectors.append([float(value) for value in vector])
    dimensions = {len(vector) for vector in vectors}
    if len(dimensions) > 1:
        raise ValueError(f"Ollama returned inconsistent embedding dimensions: {sorted(dimensions)}.")
    return vectors


def backup_collection(collection: Any, backup_dir: Path) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    snapshot = collection.get(include=["documents", "metadatas", "embeddings"])
    ids = snapshot.get("ids") or []
    documents = snapshot.get("documents") or []
    metadatas = snapshot.get("metadatas") or []
    embeddings = snapshot.get("embeddings")

    records: list[dict[str, Any]] = []
    for index, record_id in enumerate(ids):
        vector = None
        if embeddings is not None:
            raw_vector = embeddings[index]
            vector = raw_vector.tolist() if hasattr(raw_vector, "tolist") else list(raw_vector)
        records.append(
            {
                "id": record_id,
                "document": documents[index] if index < len(documents) else None,
                "metadata": metadatas[index] if index < len(metadatas) else None,
                "embedding": vector,
            }
        )

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    destination = backup_dir / f"{COLLECTION_NAME}_{timestamp}.json.gz"
    temporary = destination.with_name(destination.name + ".tmp")
    manifest = {
        "collection": COLLECTION_NAME,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "record_count": len(records),
        "records": records,
    }
    with gzip.open(temporary, "wt", encoding="utf-8", newline="\n") as output:
        json.dump(manifest, output, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    os.replace(temporary, destination)
    return destination


def get_collection(chroma_dir: Path) -> Any:
    if not (chroma_dir / "chroma.sqlite3").is_file():
        raise RuntimeError(f"Existing ChromaDB not found at {chroma_dir}.")
    client = chromadb.PersistentClient(path=str(chroma_dir))
    return client.get_collection(name=COLLECTION_NAME)


def reindex(chunks: list[SOPChunk], chroma_dir: Path, backup_dir: Path, base_url: str, model: str) -> Path:
    if not chunks:
        raise ValueError("No SOP chunks were produced; refusing to modify the collection.")
    ids = [chunk.id for chunk in chunks]
    if len(set(ids)) != len(ids):
        raise ValueError("Chunk IDs are not unique; refusing to modify the collection.")

    vectors = embed_texts([chunk.text for chunk in chunks], base_url, model)
    collection = get_collection(chroma_dir)
    backup_path = backup_collection(collection, backup_dir)

    existing = collection.get(include=["metadatas"])
    codes = {chunk.metadata["machine_code"] for chunk in chunks}
    existing_managed_ids = {
        record_id for record_id, meta in zip(existing["ids"], existing["metadatas"])
        if record_id.startswith(MANAGED_ID_PREFIX) and meta.get("record_type") == "sop_chunk"
        and meta.get("machine_code") in codes
    }
    desired_ids = set(ids)

    # Stable IDs plus upsert make reruns repeatable; only records in this
    # script's namespace are eligible for stale cleanup.
    collection.upsert(
        ids=ids,
        documents=[chunk.text for chunk in chunks],
        metadatas=[chunk.metadata for chunk in chunks],
        embeddings=vectors,
    )
    stale_ids = sorted(existing_managed_ids - desired_ids)
    if stale_ids:
        collection.delete(ids=stale_ids)
    return backup_path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Back up pharma_sop, then reindex Markdown machine SOP chunks using existing Ollama models."
    )
    parser.add_argument("--chunk-tokens", type=int, default=400)
    parser.add_argument("--overlap", type=int, default=50)
    parser.add_argument("--backup-dir", type=Path, default=PROJECT_ROOT / "data" / "chroma_backups")
    parser.add_argument("--kb-dir", type=Path, default=None)
    parser.add_argument("--chroma-dir", type=Path, default=None)
    args = parser.parse_args()

    try:
        settings = load_settings()
        kb_dir = args.kb_dir or resolve_project_path(settings["kb_dir"])
        chroma_dir = args.chroma_dir or resolve_project_path(settings["chroma_dir"])
        backup_dir = resolve_project_path(args.backup_dir)
        from service.machine_store import machine_chunks, read_machine_registry
        chunks = machine_chunks(kb_dir, read_machine_registry()["machines"], args.chunk_tokens, args.overlap)
        backup_path = reindex(
            chunks,
            chroma_dir,
            backup_dir,
            settings["ollama_base_url"],
            settings["embed_model"],
        )
        collection = get_collection(chroma_dir)
    except (OSError, HTTPError, URLError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"Reindex failed: {exc}", file=sys.stderr)
        return 1

    print(f"Collection: {COLLECTION_NAME}")
    print(f"SOP chunks upserted: {len(chunks)}")
    print(f"Collection record count: {collection.count()}")
    print(f"Backup created before collection changes: {backup_path.resolve()}")
    print(f"Embedding model: {settings['embed_model']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
