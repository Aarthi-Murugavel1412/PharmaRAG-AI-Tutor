"""Compare current machine Markdown sources with stored SOP metadata read-only."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from service.machine_store import kb_path
from service.scenario_store import existing_collection


def audit() -> dict:
    root = kb_path()
    files = {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in sorted((root / "machines").rglob("*.md")) if path.is_file()}
    collection = existing_collection()
    result = collection.get(include=["metadatas"])
    sop_sources: dict[str, list[dict]] = {}
    records_by_type: dict[str, int] = {}
    legacy_count = 0
    for record_id, metadata in zip(result.get("ids", []), result.get("metadatas", [])):
        metadata = metadata or {}
        kind = metadata.get("record_type")
        if not kind:
            legacy_count += 1
        count_key = kind or "unclassified"
        records_by_type[count_key] = records_by_type.get(count_key, 0) + 1
        if kind == "sop_chunk" and isinstance(metadata.get("source_filename"), str):
            sop_sources.setdefault(metadata["source_filename"], []).append(metadata)
    changed, missing, stale_pdf, untracked = [], [], [], []
    indexed_markdown = {}
    for filename, chunks in sorted(sop_sources.items()):
        suffix = Path(filename).suffix.casefold()
        if suffix == ".pdf":
            if filename not in files:
                stale_pdf.append({"source_filename": filename, "chunks": len(chunks)})
            continue
        if suffix != ".md":
            continue
        source_path = root / Path(filename)
        if filename not in files:
            untracked.append({"source_filename": filename, "chunks": len(chunks), "file_exists": source_path.is_file()})
            continue
        digests = {meta.get("source_sha256") for meta in chunks}
        indexed_markdown[filename] = {"chunks": len(chunks), "digest_count": len(digests)}
        if digests != {files[filename]}:
            changed.append({"source_filename": filename, "chunks": len(chunks),
                            "indexed_digest_count": len(digests), "matches_current_file": False})
    for filename in sorted(set(files) - set(indexed_markdown)):
        missing.append(filename)
    return {
        "source_markdown_files": len(files),
        "indexed_markdown_files": len(indexed_markdown),
        "source_markdown_chunks": sum(row["chunks"] for row in indexed_markdown.values()),
        "changed_markdown": changed,
        "missing_markdown": missing,
        "stale_pdf_sources": stale_pdf,
        "untracked_markdown_sources": untracked,
        "record_counts": records_by_type,
        "unclassified_records": legacy_count,
        "collection_total": len(result.get("ids", [])),
        "requires_reindex": bool(changed or missing or stale_pdf or untracked),
    }


def main() -> int:
    try:
        report = audit()
    except Exception as exc:
        print(json.dumps({"status": "unavailable", "error": f"{type(exc).__name__}: {exc}"}, indent=2))
        return 1
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
