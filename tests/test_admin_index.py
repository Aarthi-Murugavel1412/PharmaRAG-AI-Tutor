"""Check managed indexing with synthetic chunks and mocked collections."""

import unittest
import tempfile
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import chromadb
from tokenizers import Tokenizer, models, pre_tokenizers

from scripts.chunk_documents import SOPChunk
from scripts.reindex_knowledge_base import backup_collection
from service.admin_index import ChromaAdminIndex
from service.admin_workspace import AdminWorkspace, source_id
from service.knowledge_catalog import LocalCatalog


class AdminIndexTests(unittest.TestCase):
    def test_replacement_only_removes_matching_source_chunks(self):
        collection = Mock()
        collection.get.side_effect = [
            {"ids": ["adminchunk:old"]},
            {"ids": ["sopchunk:original", "legacy:other"]},
        ]
        chunk = SOPChunk("sopchunk:new", "Synthetic text", {"machine_code": "VM-DEMO"})
        record = {"id": "doc", "origin": "source", "type": "sop", "version": 2,
                  "filename": "demo.md", "source_filename": "machines/demo.md", "machine_code": "VM-DEMO"}
        with patch("service.admin_index.document_chunks", return_value=[chunk]), \
             patch("service.admin_index.load_settings", return_value={"ollama_base_url": "local", "embed_model": "demo"}), \
             patch("service.admin_index.embed_texts", return_value=[[1.0]]), \
             patch("service.admin_index.backup_collection") as backup, \
             patch("service.admin_index._apply") as apply:
            self.assertEqual(ChromaAdminIndex(lambda: collection).index(record, b"example"), 1)
        backup.assert_called_once()
        applied = apply.call_args.args
        self.assertIs(applied[0], collection)
        self.assertEqual(applied[1][0].metadata["admin_document_id"], "doc")
        self.assertEqual(applied[1][0].metadata["document_version"], 2)
        self.assertEqual(applied[3], {"adminchunk:old", "sopchunk:original"})

    def test_pdf_pages_use_existing_chunker(self):
        reader = SimpleNamespace(pages=[SimpleNamespace(extract_text=lambda: "Synthetic page")])
        record = {"id": "doc", "origin": "upload", "type": "sop", "version": 1,
                  "filename": "demo.pdf", "source_filename": "managed/doc/demo.pdf", "machine_code": "VM-DEMO"}
        collection = Mock()
        collection.get.return_value = {"ids": []}
        chunk = SOPChunk("sopchunk:new", "Synthetic page", {})
        with patch("service.admin_index.PdfReader", return_value=reader), \
             patch("service.admin_index.document_chunks", return_value=[chunk]) as chunker, \
             patch("service.admin_index.load_settings", return_value={"ollama_base_url": "local", "embed_model": "demo"}), \
             patch("service.admin_index.embed_texts", return_value=[[1.0]]), \
             patch("service.admin_index.backup_collection"), patch("service.admin_index._apply"):
            ChromaAdminIndex(lambda: collection).index(record, b"synthetic PDF")
        self.assertIn("## Page 1", chunker.call_args.args[0])
        self.assertIn("machine_code: VM-DEMO", chunker.call_args.args[0])

    def test_local_replacement_and_archive_in_disposable_collection(self):
        markdown = b"""---
doc_type: machine
scope: machine_specific
machine_code: VM-DEMO
machine_name: Demo
aliases: [demo]
---
# Demo

## Operating Limits
The synthetic limit is 17 units.
"""
        client = chromadb.EphemeralClient()
        name = "test_" + uuid.uuid4().hex
        collection = client.create_collection(name, embedding_function=None)
        self.addCleanup(client.delete_collection, name)
        collection.add(ids=["sopchunk:original", "legacy:other"],
                       documents=["Original", "Unrelated"], embeddings=[[1., 0.], [0., 1.]],
                       metadatas=[{"record_type": "sop_chunk", "source_filename": "machines/demo.md"},
                                  {"record_type": "legacy"}])
        tokenizer = Tokenizer(models.WordLevel({"[UNK]": 0}, unk_token="[UNK]"))
        tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "machines").mkdir()
            (root / "machines" / "demo.md").write_bytes(markdown)
            catalog = LocalCatalog(":memory:")
            try:
                workspace = AdminWorkspace(catalog, ChromaAdminIndex(lambda: collection), root,
                                           scenario_registry=lambda: {"scenarios": {}},
                                           machine_metadata=lambda: {}, health=lambda _: {})
                with patch("service.machine_store.tokenizer", return_value=tokenizer), \
                     patch("service.admin_index.embed_texts", side_effect=lambda texts, *_: [[1., 0.] for _ in texts]), \
                     patch("service.admin_index.backup_collection", side_effect=lambda c, _: backup_collection(c, root / "backups")):
                    key = source_id("machines/demo.md")
                    workspace.stage("demo.md", markdown.replace(b"17", b"18"), "VM-DEMO", key)
                    workspace.process(key)
                    first = collection.get(where={"admin_document_id": key}, include=["documents"])
                    self.assertEqual(len(first["ids"]), 1)
                    workspace.stage("demo.md", markdown.replace(b"17", b"19"), "VM-DEMO", key)
                    workspace.process(key)
                    updated = collection.get(where={"admin_document_id": key}, include=["documents"])
                    self.assertEqual(first["ids"], updated["ids"])
                    self.assertIn("19", updated["documents"][0])
                    workspace.archive(key, confirmed=True)
                    self.assertEqual(collection.get(where={"admin_document_id": key})["ids"], [])
                    self.assertEqual(collection.get(ids=["legacy:other"])["ids"], ["legacy:other"])
                    self.assertEqual((root / "machines" / "demo.md").read_bytes(), markdown)
            finally:
                catalog.close()


if __name__ == "__main__":
    unittest.main()
