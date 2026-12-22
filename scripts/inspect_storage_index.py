"""Inspect live Cloudinary assets, Firestore metadata, and ChromaDB indexed chunks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from service.admin_index import ChromaAdminIndex  # noqa: E402
from service.firebase_runtime import get_catalog  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", default="knowledge-base/", help="Cloudinary raw asset prefix.")
    parser.add_argument("--document-id", default="", help="Only show Chroma chunks for this document ID.")
    parser.add_argument("--machine-code", default="", help="Only show Chroma chunks for this machine code.")
    parser.add_argument("--chunk-limit", type=int, default=200, help="Maximum Chroma chunks to include.")
    parser.add_argument("--preview-chars", type=int, default=240, help="Text preview characters per chunk.")
    parser.add_argument("--no-text", action="store_true", help="Omit chunk text previews.")
    args = parser.parse_args()

    try:
        catalog = get_catalog()
        assets = sorted(catalog.list_blobs(args.prefix), key=lambda item: item.get("name") or "")
        documents = sorted(catalog.list("documents"), key=lambda item: (item.get("filename") or "").casefold())
        machines = sorted(catalog.list("machines"), key=lambda item: item.get("code") or "")
        chroma = ChromaAdminIndex().inspect(
            args.document_id.strip() or None,
            args.machine_code.strip() or None,
            args.chunk_limit,
            not args.no_text,
            args.preview_chars,
        )
    except Exception as exc:
        print(f"Live inspection failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    result = {
        "cloudinary": {
            "cloudName": catalog.storage.cloud_name,
            "prefix": args.prefix,
            "assetCount": len(assets),
            "assets": assets,
        },
        "firestore": {
            "documentCount": len(documents),
            "documents": [
                {
                    "id": item.get("id"),
                    "filename": item.get("filename"),
                    "machine_code": item.get("machine_code"),
                    "type": item.get("type"),
                    "origin": item.get("origin"),
                    "version": item.get("version"),
                    "index_status": item.get("index_status"),
                    "chunk_count": item.get("chunk_count"),
                    "indexed_version": item.get("indexed_version"),
                    "public_id": item.get("public_id"),
                    "secure_url": item.get("secure_url"),
                    "previous_storage_paths": item.get("previous_storage_paths", []),
                    "uploaded_at": item.get("uploaded_at"),
                    "updated_at": item.get("updated_at"),
                }
                for item in documents
            ],
            "machineCount": len(machines),
            "machines": machines,
        },
        "chromadb": chroma,
    }
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
