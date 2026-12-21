"""Query the existing collection, including freshly indexed small subsets."""

from __future__ import annotations

import math
from typing import Any, Callable

from chromadb.errors import InternalError

EXACT_LIMIT = 256


def _distance(left: list[float], right: list[float], space: str) -> float:
    if len(left) != len(right):
        raise ValueError("Query and stored embedding dimensions differ.")
    if space == "l2":
        return math.fsum((float(a) - float(b)) ** 2 for a, b in zip(left, right))
    dot = math.fsum(float(a) * float(b) for a, b in zip(left, right))
    if space == "ip":
        return 1.0 - dot
    if space == "cosine":
        norm = math.sqrt(math.fsum(float(a) ** 2 for a in left) * math.fsum(float(b) ** 2 for b in right))
        return 1.0 - dot / norm if norm else 1.0
    raise ValueError(f"Unsupported Chroma distance space: {space}.")


def query_collection(
    collection: Any, vector: list[float], where: dict | None, count: int,
    embed_documents: Callable[[list[str]], list[list[float]]],
) -> dict:
    # Exact ranking of small filtered sets also sees updates made by another
    # local Chroma client immediately, without relying on its cached HNSW index.
    try:
        rows = collection.get(
            where=where, limit=EXACT_LIMIT + 1, include=["documents", "metadatas", "embeddings"],
        )
    except InternalError:
        # A separate local Chroma client can have a stale vector segment just
        # after an update. Read the current documents and recreate their vectors
        # with the same configured model until the segment catches up.
        rows = collection.get(
            where=where, limit=EXACT_LIMIT + 1, include=["documents", "metadatas"],
        )
        if len(rows["ids"]) > EXACT_LIMIT:
            raise
        rows["embeddings"] = embed_documents(rows["documents"])
    if len(rows["ids"]) > EXACT_LIMIT:
        return collection.query(
            query_embeddings=[vector], where=where, n_results=count,
            include=["documents", "metadatas", "distances"],
        )
    space = (collection.configuration.get("hnsw") or {}).get("space", "l2")
    ranked = sorted(
        ((_distance(vector, embedding, space), key, doc, meta)
         for key, doc, meta, embedding in zip(
             rows["ids"], rows["documents"], rows["metadatas"], rows["embeddings"]
         )),
        key=lambda item: (item[0], item[1]),
    )[:count]
    return {
        "ids": [[r[1] for r in ranked]], "documents": [[r[2] for r in ranked]],
        "metadatas": [[r[3] for r in ranked]], "distances": [[r[0] for r in ranked]],
    }
