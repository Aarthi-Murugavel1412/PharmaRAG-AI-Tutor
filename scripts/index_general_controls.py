"""Add the general controls sections to the existing pharma_sop collection."""

from __future__ import annotations

import hashlib
import math
import sys
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "scripts"))

from scripts.chunk_documents import FRONTMATTER_RE, HEADING_RE, SOPChunk, load_settings, resolve_project_path
from service.ollama_client import EMBED_MODEL, request_json
from service.scenario_store import existing_collection


def general_chunks(root: Path) -> list[SOPChunk]:
    paths = sorted((root / "general").rglob("*.md"))
    if not paths:
        raise ValueError("No general controls Markdown files were found.")
    chunks = []
    for path in paths:
        text = path.read_text(encoding="utf-8-sig")
        front = FRONTMATTER_RE.match(text)
        if not front:
            raise ValueError(f"Missing YAML front matter in {path}.")
        metadata = yaml.safe_load(front.group(1))
        if not isinstance(metadata, dict) or metadata.get("machine_code") != "ALL":
            raise ValueError(f"Expected machine_code ALL in {path}.")
        body = text[front.end():].strip()
        headings = list(HEADING_RE.finditer(body))
        if not headings:
            raise ValueError(f"No sections found in {path}.")
        source = path.relative_to(root).as_posix()
        for index, heading in enumerate(headings):
            end = headings[index + 1].start() if index + 1 < len(headings) else len(body)
            title = heading.group(1).strip()
            section = body[heading.end():end].strip()
            chunk_id = "general:" + hashlib.sha256(f"{source}\0{title}".encode()).hexdigest()[:32]
            chunks.append(SOPChunk(chunk_id, f"## {title}\n\n{section}", {
                "record_type": "general_chunk",
                "doc_type": "general_controls",
                "scope": str(metadata.get("scope", "general_controls")),
                "machine_code": "ALL",
                "source_filename": source,
                "section_heading": title,
                "chunk_id": chunk_id,
            }))
    return chunks


def main() -> int:
    try:
        root = resolve_project_path(load_settings()["kb_dir"])
        chunks = general_chunks(root)
        collection = existing_collection()
        ids = [c.id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [c.metadata for c in chunks]
        payload = request_json("/api/embed", {
            "model": EMBED_MODEL, "input": documents, "keep_alive": 0,
        }, timeout=180)
        vectors = payload.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(ids):
            raise ValueError("Ollama returned an unexpected number of embeddings.")
        if not all(isinstance(v, list) and v and all(
            isinstance(x, (float, int)) and math.isfinite(x) for x in v
        ) for v in vectors):
            raise ValueError("Ollama returned invalid embeddings.")
        collection.upsert(ids=ids, documents=documents, metadatas=metadatas, embeddings=vectors)
    except Exception as exc:
        print(f"General controls indexing failed: {exc}", file=sys.stderr)
        return 1
    print(f"Indexed {len(ids)} general controls sections in pharma_sop.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
