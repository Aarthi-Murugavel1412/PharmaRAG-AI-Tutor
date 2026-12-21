"""Unit checks for machine Markdown and chunk generation."""

import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from scripts.chunk_documents import chunk_sop_sections
from service.machine_store import MachineValidationError, _machine_ids, parse_machine
from service.main import app


def markdown(code="VM-TEST", heading="Operating Limits"):
    return f"""---
doc_type: machine
scope: machine_specific
machine_code: {code}
machine_name: Test Widget
aliases: [widget]
---
# Test Widget

## {heading}
The training target is 17 units.
"""


class WordTokenizer:
    def encode(self, text, add_special_tokens=False):
        offsets = [m.span() for m in re.finditer(r"\S+", text)]
        return SimpleNamespace(ids=list(range(len(offsets))), offsets=offsets)


class MachineTests(unittest.TestCase):
    def test_only_managed_ids_are_replaced(self):
        collection = SimpleNamespace(get=lambda **kwargs: {"ids": ["sopchunk:managed", "legacy-record"]})
        self.assertEqual(_machine_ids(collection, "VM-TEST"), {"sopchunk:managed"})

    def test_parse(self):
        parsed = parse_machine(markdown(), "VM-TEST")
        self.assertEqual(parsed["name"], "Test Widget")
        self.assertEqual(parsed["aliases"], ["widget"])
        self.assertEqual(parsed["sections"][0][0], "Operating Limits")

    def test_invalid_documents(self):
        for content in (
            "# No front matter",
            markdown().replace("aliases: [widget]", "aliases: widget"),
            markdown().replace("machine_name: Test Widget", "machine_name:"),
            markdown().replace("doc_type: machine", "doc_type: general"),
            markdown().replace("## Operating Limits", "### Operating Limits"),
            markdown() + "\n## Operating Limits\nDuplicate.",
            markdown().replace("The training target is 17 units.", ""),
            markdown().replace("scope: machine_specific", "scope: ["),
        ):
            with self.subTest(content=content), self.assertRaises(MachineValidationError):
                parse_machine(content)
        with self.assertRaises(MachineValidationError):
            parse_machine(markdown(), "VM-OTHER")

    def test_chunk_overlap_and_stable_ids(self):
        body = " ".join(f"word{i}" for i in range(850))
        args = ("VM-TEST", "machine_specific", ["widget"], "machines/machine_VM-TEST.md", "Test Widget")
        chunks = chunk_sop_sections(*args, [("Limits", body)], "digest1", WordTokenizer())
        updated = chunk_sop_sections(*args, [("Limits", body + " extra")], "digest2", WordTokenizer())
        self.assertGreater(len(chunks), 1)
        self.assertEqual(chunks[0].id, updated[0].id)
        self.assertTrue(all(c.metadata["token_count"] <= 450 for c in chunks))
        self.assertEqual(chunks[0].text.split()[-50:], chunks[1].text.split()[:50])

    def test_endpoint_validation(self):
        client = TestClient(app)
        for payload in (
            {"machineCode": "VM-OTHER", "markdown": markdown()},
            {"machineCode": "VM-TEST", "markdown": "not Markdown"},
            {"machineCode": "VM-TEST"},
        ):
            response = client.post("/api/rag/register-machine", json=payload)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")
        response = client.post("/api/rag/register-machine", content="invalid", headers={"Content-Type": "text/markdown"})
        self.assertEqual(response.status_code, 400)

    def test_markdown_request_body(self):
        content = markdown()
        with patch("service.main.register_machine", return_value={"status": "indexed"}) as register:
            response = TestClient(app).post(
                "/api/rag/register-machine", content=content,
                headers={"Content-Type": "text/markdown; charset=utf-8"},
            )
        self.assertEqual(response.status_code, 200)
        register.assert_called_once_with(content, None)


if __name__ == "__main__":
    unittest.main()
