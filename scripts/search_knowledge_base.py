"""Search SOP or registered scenario chunks in the existing pharma_sop collection."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import chromadb

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

if __package__:
    from .chunk_documents import load_settings, resolve_project_path
else:
    from chunk_documents import load_settings, resolve_project_path
from service.scenario_store import create_http_opener
from service.vector_search import query_collection
from scripts.reindex_knowledge_base import embed_texts

COLLECTION_NAME = "pharma_sop"
HTTP = create_http_opener()


def embed_query(query: str, base_url: str, model: str) -> list[float]:
    request = Request(
        f"{base_url}/api/embed",
        data=json.dumps({"model": model, "input": query, "keep_alive": 0}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with HTTP.open(request, timeout=120) as response:
            payload = json.load(response)
    except HTTPError as exc:
        raise RuntimeError(f"Ollama at {base_url} returned HTTP {exc.code} for model {model}.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(
            f"Cannot reach or complete the embedding request at {base_url}. "
            "Start Ollama and check OLLAMA_BASE_URL in .env."
        ) from exc
    vectors = payload.get("embeddings") if isinstance(payload, dict) else None
    if not isinstance(vectors, list) or len(vectors) != 1 or not isinstance(vectors[0], list):
        raise ValueError("Ollama returned an unexpected query embedding response.")
    vector = vectors[0]
    if not vector or not all(isinstance(value, (int, float)) and math.isfinite(value) for value in vector):
        raise ValueError("Ollama returned an empty, invalid, or non-finite query embedding.")
    return [float(value) for value in vector]


def search(
    query: str,
    machine_code: str | None,
    top_k: int,
    chroma_dir: str,
    base_url: str,
    model: str,
    record_type: str = "sop_chunk",
    scenario_id: str | None = None,
    chunk_type: str | None = None,
):
    if not (Path(chroma_dir) / "chroma.sqlite3").is_file():
        raise RuntimeError(f"Existing ChromaDB directory not found: {chroma_dir}")
    client = chromadb.PersistentClient(path=chroma_dir)
    collection = client.get_collection(COLLECTION_NAME)
    filters: list[dict[str, Any]] = []
    if record_type != "all":
        filters.append({"record_type": record_type})
    if machine_code:
        filters.append({"machine_code": machine_code})
    if scenario_id:
        filters.append({"scenario_id": scenario_id})
    if chunk_type:
        filters.append({"chunk_type": chunk_type})
    where: dict[str, Any] | None = (
        filters[0] if len(filters) == 1 else {"$and": filters} if filters else None
    )
    # Chroma's collection.count API has no `where` argument in the pinned
    # 1.5.x client, so count the filtered IDs through get().
    available = len(collection.get(where=where, include=["metadatas"]).get("ids") or [])
    if available == 0:
        return []

    vector = embed_query(query, base_url, model)
    result = query_collection(
        collection, vector, where, min(top_k, available),
        lambda texts: embed_texts(texts, base_url, model),
    )
    ids = result.get("ids", [[]])[0]
    documents = result.get("documents", [[]])[0]
    metadatas = result.get("metadatas", [[]])[0]
    distances = result.get("distances", [[]])[0]
    matches: list[dict[str, Any]] = []
    for rank, record_id in enumerate(ids, start=1):
        metadata = metadatas[rank - 1] or {}
        aliases_raw = metadata.get("aliases", "[]")
        try:
            aliases = json.loads(aliases_raw) if isinstance(aliases_raw, str) else aliases_raw
        except json.JSONDecodeError:
            aliases = [part.strip() for part in str(aliases_raw).split(",") if part.strip()]
        matches.append(
            {
                "rank": rank,
                "distance": distances[rank - 1] if rank - 1 < len(distances) else None,
                "chunk_id": metadata.get("chunk_id", record_id),
                "machine_code": metadata.get("machine_code"),
                "scope": metadata.get("scope"),
                "aliases": aliases,
                "source_filename": metadata.get("source_filename"),
                "section_heading": metadata.get("section_heading"),
                "token_count": metadata.get("token_count"),
                "scenario_id": metadata.get("scenario_id"),
                "chunk_type": metadata.get("chunk_type"),
                "is_solution": metadata.get("is_solution"),
                "text": documents[rank - 1] if rank - 1 < len(documents) else None,
            }
        )
    return matches


def main() -> int:
    parser = argparse.ArgumentParser(description="Vector search SOP or registered scenario chunks.")
    parser.add_argument("--query", required=True, help="Natural-language search query.")
    parser.add_argument("--machine-code", help="Optional exact metadata filter, such as VM-DRY.")
    parser.add_argument(
        "--record-type",
        choices=("sop_chunk", "scenario_chunk", "all"),
        default="sop_chunk",
        help="Default: SOP chunks only.",
    )
    parser.add_argument("--scenario-id", help="Filter scenario results by exact scenario ID.")
    parser.add_argument(
        "--chunk-type",
        choices=("safe_context", "solution"),
        help="Filter scenario chunks by safe context or solution.",
    )
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--chroma-dir", default=None)
    args = parser.parse_args()
    if args.top_k < 1:
        parser.error("--top-k must be at least 1.")
    if (args.scenario_id or args.chunk_type) and args.record_type == "sop_chunk":
        parser.error("--scenario-id and --chunk-type require --record-type scenario_chunk or all.")

    try:
        settings = load_settings()
        chroma_dir = resolve_project_path(args.chroma_dir or settings["chroma_dir"])
        matches = search(
            args.query,
            args.machine_code,
            args.top_k,
            str(chroma_dir),
            settings["ollama_base_url"],
            settings["embed_model"],
            args.record_type,
            args.scenario_id,
            args.chunk_type,
        )
    except Exception as exc:
        print(f"Search failed: {exc}", file=sys.stderr)
        return 1

    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(matches, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
