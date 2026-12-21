"""Exercise catalog workflows with synthetic files and in-memory adapters."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from service.admin_workspace import AdminWorkspace, source_id
from service.knowledge_catalog import FirebaseCatalog, LocalCatalog, MirroredCatalog

MARKDOWN = b"""---
doc_type: machine
scope: machine_specific
machine_code: VM-DEMO
machine_name: Demo Machine
aliases: [demo]
---
# Demo Machine

## Overview
Synthetic training text.
"""
SCENARIO = {
    "id": "demo-scenario", "machineCode": "VM-DEMO", "title": "Demo",
    "description": "Synthetic example", "learningObjective": "Review the example",
    "initialState": {"reading": 1}, "faultCondition": "Example condition",
    "targetParameter": "Example target",
    "ragGuidance": {"socraticHints": ["Example hint"], "expectedDecision": "Example decision",
                    "scientificRationale": "Example rationale"},
}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "machines").mkdir()
        (self.root / "machines" / "demo.md").write_bytes(MARKDOWN)
        self.catalog = LocalCatalog(":memory:")
        self.index = Mock()
        self.index.counts.return_value = {("sop", "machines/demo.md"): 1}
        self.index.machine_counts.return_value = {"VM-DEMO": 1}
        self.index.total_chunks.return_value = 1
        self.index.index.return_value = 2
        self.workspace = AdminWorkspace(self.catalog, self.index, self.root,
                                       scenario_registry=lambda: {"scenarios": {}},
                                       machine_metadata=lambda: {}, health=lambda _: {})

    def tearDown(self):
        self.catalog.close()
        self.temp.cleanup()

    def test_source_is_read_only_and_replacement_is_versioned(self):
        key = source_id("machines/demo.md")
        self.assertEqual(self.workspace.read_document(key), MARKDOWN)
        staged = self.workspace.stage("updated.md", MARKDOWN.replace(b"Synthetic", b"Updated"),
                                      "VM-DEMO", key)
        self.assertEqual(staged["version"], 2)
        self.assertEqual(staged["index_status"], "pending")
        self.assertEqual(self.workspace.process(key)["chunk_count"], 2)
        self.assertEqual((self.root / "machines" / "demo.md").read_bytes(), MARKDOWN)
        next_version = self.workspace.stage("updated.md", MARKDOWN, "VM-DEMO", key)
        self.assertEqual(next_version["version"], 3)
        self.assertEqual(len(next_version["previous_storage_paths"]), 1)

    def test_failed_index_can_be_retried_and_archived(self):
        staged = self.workspace.stage("new.md", MARKDOWN, "VM-DEMO")
        self.index.index.side_effect = RuntimeError("Example failure")
        with self.assertRaises(RuntimeError):
            self.workspace.process(staged["id"])
        self.assertEqual(self.workspace.document(staged["id"])["index_status"], "failed")
        self.index.index.side_effect = None
        self.assertEqual(self.workspace.retry(staged["id"])["index_status"], "indexed")
        with self.assertRaises(ValueError):
            self.workspace.archive(staged["id"])
        self.index.remove.side_effect = RuntimeError("Example removal failure")
        with self.assertRaises(RuntimeError):
            self.workspace.archive(staged["id"], confirmed=True)
        self.index.remove.side_effect = None
        self.assertEqual(self.workspace.retry(staged["id"])["index_status"], "archived")
        self.assertEqual(self.workspace.read_document(staged["id"]), MARKDOWN)

    def test_machine_and_scenario_metadata(self):
        self.workspace.save_machine("VM-NEW", "New machine", "Example", ["new"])
        self.assertEqual(len(self.workspace.machines()), 2)
        self.workspace.deactivate_machine("VM-NEW", confirmed=True)
        self.assertEqual(next(m for m in self.workspace.machines() if m["code"] == "VM-NEW")["status"], "inactive")
        staged = self.workspace.stage("scenario.json", json.dumps(SCENARIO).encode())
        self.assertEqual(staged["scenario_id"], "demo-scenario")
        with self.assertRaises(ValueError):
            self.workspace.stage("other.json", json.dumps(SCENARIO).encode())
        self.assertEqual(self.workspace.overview()["pending_files"], 1)


class CatalogTests(unittest.TestCase):
    def test_local_catalog_reopens_uploaded_bytes_and_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "catalog.sqlite3"
            first = LocalCatalog(path)
            first.put_blob("knowledge-base/demo/v1.md", b"Synthetic file", "text/markdown")
            first.put("documents", "demo", {"id": "demo", "version": 1})
            first.close()
            second = LocalCatalog(path)
            try:
                self.assertEqual(second.get("documents", "demo")["version"], 1)
                self.assertEqual(second.get_blob("knowledge-base/demo/v1.md"), b"Synthetic file")
            finally:
                second.close()

    def test_firebase_data_adapter(self):
        firestore, bucket = Mock(), Mock()
        snapshot = firestore.collection.return_value.document.return_value.get.return_value
        snapshot.exists = True
        snapshot.to_dict.return_value = {"id": "one"}
        bucket.blob.return_value.download_as_bytes.return_value = b"example"
        catalog = FirebaseCatalog(firestore, bucket)
        self.assertEqual(catalog.get("documents", "one"), {"id": "one"})
        catalog.put("documents", "one", {"id": "one"})
        firestore.collection.assert_called_with("rag_documents")
        catalog.put_blob("knowledge-base/example", b"example", "text/plain")
        bucket.blob.return_value.upload_from_string.assert_called_once_with(b"example", content_type="text/plain")
        self.assertEqual(catalog.get_blob("knowledge-base/example"), b"example")

    def test_mirror_retains_failed_writes_for_retry(self):
        local, remote = LocalCatalog(":memory:"), Mock()
        self.addCleanup(local.close)
        mirror = MirroredCatalog(local, remote)
        remote.put.side_effect = RuntimeError("Unavailable")
        with self.assertRaises(RuntimeError):
            mirror.put("machines", "VM-DEMO", {"id": "VM-DEMO"})
        self.assertEqual(mirror.get("machines", "VM-DEMO"), {"id": "VM-DEMO"})
        self.assertEqual(local.list("sync_queue")[0]["state"], "pending")
        remote.put.side_effect = None
        self.assertEqual(mirror.retry_sync(), 1)
        self.assertEqual(mirror.retry_sync(), 0)

    def test_retry_uses_latest_local_metadata(self):
        local, remote = LocalCatalog(":memory:"), Mock()
        self.addCleanup(local.close)
        mirror = MirroredCatalog(local, remote)
        remote.put.side_effect = RuntimeError("Unavailable")
        with self.assertRaises(RuntimeError):
            mirror.put("machines", "VM-DEMO", {"id": "VM-DEMO", "version": 1})
        remote.put.side_effect = None
        mirror.put("machines", "VM-DEMO", {"id": "VM-DEMO", "version": 2})
        self.assertEqual(mirror.retry_sync(), 1)
        remote.put.assert_called_with("machines", "VM-DEMO", {"id": "VM-DEMO", "version": 2})


if __name__ == "__main__":
    unittest.main()
