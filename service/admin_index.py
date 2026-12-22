"""Index managed document versions into the existing collection."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import yaml
from pypdf import PdfReader

from scripts.chunk_documents import SOPChunk, load_settings
from scripts.reindex_knowledge_base import backup_collection, embed_texts
from service.machine_store import ROOT, _apply, document_chunks
from service.scenario_store import ScenarioNotFoundError, delete_scenario, existing_collection, register_scenario


class ChromaAdminIndex:
    def __init__(self, collection_factory=existing_collection):
        self.collection_factory = collection_factory

    def _metadata(self) -> list[dict]:
        return [m or {} for m in self.collection_factory().get(include=["metadatas"])["metadatas"]]

    def counts(self) -> dict:
        counts = {}
        for meta in self._metadata():
            kind = {"sop_chunk": "sop", "general_chunk": "general",
                    "scenario_chunk": "scenario"}.get(meta.get("record_type"))
            if kind:
                source = meta.get("source_filename", "")
                if kind == "scenario":
                    source = "scenarios/" + Path(source).name
                counts[(kind, source)] = counts.get((kind, source), 0) + 1
        return counts

    def machine_counts(self) -> dict:
        counts = {}
        for meta in self._metadata():
            if meta.get("record_type") == "sop_chunk":
                code = meta.get("machine_code")
                counts[code] = counts.get(code, 0) + 1
        return counts

    def total_chunks(self) -> int:
        return sum(m.get("record_type") in ("sop_chunk", "general_chunk", "scenario_chunk")
                   for m in self._metadata())

    def inspect(self, document_id: str | None = None, machine_code: str | None = None,
                limit: int = 200, include_text: bool = True, preview_chars: int = 240) -> dict:
        """Report collection counts and matching chunk IDs, metadata, and text previews."""
        collection = self.collection_factory()
        all_metadatas = [m or {} for m in collection.get(include=["metadatas"])["metadatas"]]
        record_types: dict[str, int] = {}
        for meta in all_metadatas:
            kind = meta.get("record_type") or "original_preloaded"
            record_types[kind] = record_types.get(kind, 0) + 1
        conditions = []
        if document_id:
            conditions.append({"admin_document_id": document_id})
        if machine_code:
            conditions.append({"machine_code": machine_code})
        kwargs: dict = {
            "include": ["metadatas", "documents", "embeddings"],
            "limit": max(1, min(limit, 1000)),
        }
        if len(conditions) == 1:
            kwargs["where"] = conditions[0]
        elif conditions:
            kwargs["where"] = {"$and": conditions}
        result = collection.get(**kwargs)
        preview_limit = max(0, min(preview_chars, 8000))
        chunks = []
        for index, chunk_id in enumerate(result["ids"]):
            metadata = result["metadatas"][index]
            text = result["documents"][index]
            embedding = result["embeddings"][index] if result["embeddings"] is not None else None
            item: dict = {
                "chunkId": chunk_id,
                "metadata": metadata or {},
                "embeddingDimension": len(embedding) if embedding is not None else 0,
            }
            if include_text:
                item["textPreview"] = (text or "")[:preview_limit]
            chunks.append(item)
        by_source: dict[str, int] = {}
        for meta in all_metadatas:
            if meta.get("record_type") in ("sop_chunk", "general_chunk", "scenario_chunk"):
                source = meta.get("source_filename") or meta.get("admin_document_id") or "unknown"
                by_source[source] = by_source.get(source, 0) + 1
        return {
            "collection": getattr(collection, "name", "pharma_sop"),
            "totalRecords": len(all_metadatas),
            "managedChunks": sum(v for k, v in record_types.items() if k != "original_preloaded"),
            "recordTypes": record_types,
            "chunkCountsByMachine": self.machine_counts(),
            "chunkCountsBySource": by_source,
            "returnedChunks": len(chunks),
            "chunks": chunks,
        }

    def _ids(self, collection, record: dict) -> set[str]:
        ids = set(collection.get(where={"admin_document_id": record["id"]}, include=["metadatas"])["ids"])
        if record.get("origin") == "source":
            where = {"$and": [{"record_type": "sop_chunk"},
                              {"source_filename": record["source_filename"]}]}
            source = collection.get(where=where, include=["metadatas"])["ids"]
            ids.update(key for key in source if key.startswith("sopchunk:"))
        return ids

    def index(self, record: dict, data: bytes) -> int:
        if record["type"] == "scenario":
            result = register_scenario({**json.loads(data.decode("utf-8-sig")),
                                        "source_filename": record["filename"]})
            return result["chunkCount"]
        suffix = Path(record["filename"]).suffix.lower()
        if suffix == ".pdf":
            pages = [(i + 1, page.extract_text() or "") for i, page in enumerate(PdfReader(io.BytesIO(data)).pages)]
            sections = [f"## Page {n}\n\n{text.strip()}" for n, text in pages if text.strip()]
            if not sections:
                raise ValueError("The PDF contains no extractable text.")
            code = record["machine_code"]
            metadata = {"doc_type": "machine", "scope": "machine_specific", "machine_code": code,
                        "machine_name": record.get("machine_name") or code, "aliases": record.get("aliases") or [code]}
            markdown = "---\n" + yaml.safe_dump(metadata) + "---\n# " + metadata["machine_name"] + "\n\n" + "\n\n".join(sections)
        elif suffix == ".txt":
            text = data.decode("utf-8-sig").strip()
            if not text:
                raise ValueError("The text file is empty.")
            code = record["machine_code"]
            metadata = {"doc_type": "machine", "scope": "machine_specific", "machine_code": code,
                        "machine_name": record.get("machine_name") or code,
                        "aliases": record.get("aliases") or [code]}
            markdown = "---\n" + yaml.safe_dump(metadata) + "---\n# " + metadata["machine_name"] + "\n\n## Document\n\n" + text
        else:
            markdown = data.decode("utf-8-sig")
        chunks = document_chunks(markdown, record["source_filename"], record["machine_code"])
        managed = []
        for chunk in chunks:
            key = "adminchunk:" + hashlib.sha256(f"{record['id']}\0{chunk.id}".encode()).hexdigest()[:32]
            managed.append(SOPChunk(key, chunk.text, {**chunk.metadata, "chunk_id": key,
                                    "admin_document_id": record["id"], "document_version": record["version"]}))
        settings = load_settings()
        vectors = embed_texts([c.text for c in managed], settings["ollama_base_url"], settings["embed_model"])
        collection = self.collection_factory()
        old_ids = self._ids(collection, record)
        backup_collection(collection, ROOT / "data" / "chroma_backups")
        _apply(collection, managed, vectors, old_ids - {c.id for c in managed})
        return len(managed)

    def remove(self, record: dict) -> None:
        if record["type"] == "scenario":
            try:
                delete_scenario(record["scenario_id"])
            except ScenarioNotFoundError:
                collection = self.collection_factory()
                where = {"$and": [{"record_type": "scenario_chunk"}, {"scenario_id": record["scenario_id"]}]}
                ids = set(collection.get(where=where, include=["metadatas"])["ids"])
                if ids:
                    backup_collection(collection, ROOT / "data" / "chroma_backups")
                    _apply(collection, [], [], ids)
            return
        collection = self.collection_factory()
        ids = self._ids(collection, record)
        if ids:
            backup_collection(collection, ROOT / "data" / "chroma_backups")
            _apply(collection, [], [], ids)
