"""Unit tests for Cloudinary raw-file storage and FirestoreCloudinaryCatalog."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from service.admin_workspace import AdminWorkspace
from service.cloudinary_storage import (
    CloudinaryBlobStore,
    _parse_cloudinary_url,
    _validate_download_url,
)
from service.knowledge_catalog import FirestoreCloudinaryCatalog, LocalCatalog

SAMPLE_MD = b"""---
doc_type: machine
scope: machine_specific
machine_code: VM-DEMO
machine_name: Demo Machine
aliases: [demo]
---
# Demo Machine

## Operating Limits
Synthetic operating limit is 25 units.
"""


class CloudinaryConfigTests(unittest.TestCase):
    def test_parse_valid_cloudinary_url(self):
        parsed = _parse_cloudinary_url("cloudinary://123456:topsecret@qdpfhlbk")
        self.assertEqual(parsed, {
            "cloud_name": "qdpfhlbk",
            "api_key": "123456",
            "api_secret": "topsecret",
        })

    def test_parse_invalid_cloudinary_url_does_not_leak_secret(self):
        with self.assertRaises(RuntimeError) as ctx:
            _parse_cloudinary_url("https://key:mysecretvalue@qdpfhlbk")
        self.assertNotIn("mysecretvalue", str(ctx.exception))

    def test_validate_download_url_requires_https_cloudinary_host(self):
        _validate_download_url("https://res.cloudinary.com/qdpfhlbk/raw/upload/v1/a.pdf")
        for bad in (
            "http://res.cloudinary.com/qdpfhlbk/raw/upload/v1/a.pdf",
            "https://evil.example.com/file.pdf",
            "https://127.0.0.1/internal",
        ):
            with self.assertRaises(ValueError):
                _validate_download_url(bad)


class CloudinaryBlobStoreTests(unittest.TestCase):
    def setUp(self):
        with patch("cloudinary.config"):
            self.store = CloudinaryBlobStore("qdpfhlbk", "key123", "secret456")

    def test_upload_uses_raw_resource_type_and_returns_secure_url(self):
        fake_result = {
            "public_id": "knowledge-base/machines/VM-DEMO/doc1/v1.pdf",
            "secure_url": "https://res.cloudinary.com/qdpfhlbk/raw/upload/v1/knowledge-base/machines/VM-DEMO/doc1/v1.pdf",
            "bytes": 11,
            "resource_type": "raw",
        }
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CLOUDINARY_UPLOAD_PRESET", None)
            with patch("cloudinary.uploader.upload", return_value=fake_result) as upload_mock:
                result = self.store.upload(fake_result["public_id"], b"hello world", "application/pdf")
        self.assertEqual(result["secure_url"], fake_result["secure_url"])
        self.assertEqual(result["public_id"], fake_result["public_id"])
        kwargs = upload_mock.call_args.kwargs
        self.assertEqual(kwargs["resource_type"], "raw")
        self.assertEqual(kwargs["public_id"], fake_result["public_id"])
        self.assertNotIn("upload_preset", kwargs)

    def test_upload_passes_optional_preset_when_configured(self):
        fake_result = {
            "public_id": "knowledge-base/test.md",
            "secure_url": "https://res.cloudinary.com/qdpfhlbk/raw/upload/v1/knowledge-base/test.md",
        }
        with patch.dict(os.environ, {"CLOUDINARY_UPLOAD_PRESET": "ezxw3puo"}, clear=False):
            with patch("cloudinary.uploader.upload", return_value=fake_result) as upload_mock:
                self.store.upload("knowledge-base/test.md", b"abc", "text/markdown")
        self.assertEqual(upload_mock.call_args.kwargs["upload_preset"], "ezxw3puo")

    def test_download_reads_bytes_from_secure_url(self):
        fake_resp = io.BytesIO(b"pdf-bytes")
        fake_resp.__enter__ = lambda s: s
        fake_resp.__exit__ = lambda s, *a: None
        with patch("urllib.request.urlopen", return_value=fake_resp) as open_mock:
            data = self.store.download("https://res.cloudinary.com/qdpfhlbk/raw/upload/v1/test.pdf")
        self.assertEqual(data, b"pdf-bytes")
        self.assertTrue(open_mock.called)

    def test_delete_uses_raw_resource_type(self):
        with patch("cloudinary.uploader.destroy", return_value={"result": "ok"}) as destroy_mock:
            self.store.delete("knowledge-base/test.pdf")
        self.assertEqual(destroy_mock.call_args.kwargs["resource_type"], "raw")
        with patch("cloudinary.uploader.destroy", return_value={"result": "not found"}):
            self.store.delete("knowledge-base/missing.pdf")

    def test_list_paginates_raw_resources(self):
        page1 = {
            "resources": [{"public_id": "knowledge-base/a.md", "bytes": 10, "secure_url": "https://res.cloudinary.com/a"}],
            "next_cursor": "cur2",
        }
        page2 = {
            "resources": [{"public_id": "knowledge-base/b.pdf", "bytes": 20, "secure_url": "https://res.cloudinary.com/b"}],
        }
        with patch("cloudinary.api.resources", side_effect=[page1, page2]) as api_mock:
            items = self.store.list("knowledge-base/")
        self.assertEqual([i["name"] for i in items], ["knowledge-base/a.md", "knowledge-base/b.pdf"])
        self.assertEqual(api_mock.call_count, 2)


class FirestoreCloudinaryWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "machines").mkdir()
        self.local = LocalCatalog(":memory:")
        self.store = {}

        firestore = Mock()

        def collection(name):
            col = Mock()

            def document(doc_id):
                doc = Mock()
                key = (name, doc_id)

                def get():
                    snap = Mock()
                    snap.exists = key in self.store
                    snap.to_dict.return_value = self.store.get(key)
                    return snap

                doc.get.side_effect = get
                doc.set.side_effect = lambda val: self.store.__setitem__(key, dict(val))
                doc.delete.side_effect = lambda: self.store.pop(key, None)
                return doc

            col.document.side_effect = document
            col.stream.side_effect = lambda: [
                Mock(to_dict=lambda v=v: dict(v))
                for (n, _), v in self.store.items() if n == name
            ]
            return col

        firestore.collection.side_effect = collection

        self.blobs = Mock()
        self.uploaded = {}

        def upload(key, data, content_type):
            url = f"https://res.cloudinary.com/qdpfhlbk/raw/upload/v1/{key}"
            self.uploaded[url] = data
            self.uploaded[key] = data
            return {"public_id": key, "secure_url": url, "bytes": len(data)}

        self.blobs.upload.side_effect = upload
        self.blobs.download.side_effect = lambda target: self.uploaded[target]
        self.blobs.delete.side_effect = lambda key: self.uploaded.pop(key, None)
        self.blobs.ping.return_value = True

        self.catalog = FirestoreCloudinaryCatalog(self.local, firestore, self.blobs)
        self.index = Mock()
        self.index.counts.return_value = {}
        self.index.machine_counts.return_value = {}
        self.index.total_chunks.return_value = 0
        self.index.index.return_value = 1

        self.workspace = AdminWorkspace(
            self.catalog,
            self.index,
            self.root,
            scenario_registry=lambda: {"scenarios": {}},
            machine_metadata=lambda: {},
        )

    def tearDown(self):
        self.local.close()
        self.temp.cleanup()

    def test_upload_saves_secure_url_and_delete_cleans_all(self):
        staged = self.workspace.stage("machine_VM-DEMO.md", SAMPLE_MD, "VM-DEMO")
        doc_id = staged["id"]
        self.assertTrue(staged["secure_url"].startswith("https://res.cloudinary.com/qdpfhlbk/raw/upload/"))
        saved = self.catalog.get("documents", doc_id)
        self.assertEqual(saved["filename"], "machine_VM-DEMO.md")
        self.assertEqual(saved["secure_url"], staged["secure_url"])

        # Reading uses secure_url from Firestore -> Cloudinary
        self.assertEqual(self.workspace.read_document(doc_id), SAMPLE_MD)

        # Processing indexes into Chroma
        indexed = self.workspace.process(doc_id)
        self.assertEqual(indexed["index_status"], "indexed")
        self.assertEqual(self.index.index.call_count, 1)

        # Replacing creates v2 and keeps previous storage path
        updated_md = SAMPLE_MD.replace(b"25 units", b"30 units")
        v2 = self.workspace.stage("machine_VM-DEMO.md", updated_md, "VM-DEMO", doc_id)
        self.assertEqual(v2["version"], 2)
        self.assertEqual(len(v2["previous_storage_paths"]), 1)
        self.assertNotEqual(v2["secure_url"], staged["secure_url"])

        # Deletion removes Chroma chunks, both Cloudinary versions, and Firestore metadata
        self.workspace.delete_document(doc_id)
        self.index.remove.assert_called_once()
        self.assertEqual(self.blobs.delete.call_count, 2)
        self.assertIsNone(self.catalog.get("documents", doc_id))

    def test_overview_reports_cloudinary_storage_mode(self):
        with patch("service.ollama_client.installed_models", side_effect=OSError("stopped")):
            overview = self.workspace.overview()
        self.assertEqual(overview["storage_mode"], "cloudinary")
        self.assertEqual(overview["services"]["Cloudinary"], "Connected")
        self.assertEqual(overview["services"]["Firestore"], "Connected")


if __name__ == "__main__":
    unittest.main()
