"""Tests for global mode control and learner clarification/setup flows."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from service import mode_store
from service.admin_workspace import AdminWorkspace
from service.knowledge_catalog import LocalCatalog
from service.main import app
from service.tutor import (
    MACHINE_CLARIFICATION, _resolve_scenario, _scenario_mentions, answer_question,
    machine_catalog, route_machine,
)

SCENARIO = {
    "id": "demo-scenario", "machineCode": "VM-DEMO", "title": "Demo Scenario",
    "description": "Synthetic example", "learningObjective": "Review the example",
    "initialState": {"reading": 1}, "faultCondition": "Example condition",
    "targetParameter": "Example target",
    "ragGuidance": {"socraticHints": ["Example hint"], "expectedDecision": "Example decision",
                    "scientificRationale": "Example rationale"},
}


class ModeStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.env = patch.dict(os.environ, {
            "ADMIN_CATALOG_PATH": str(Path(self.temp.name) / "catalog.sqlite3"),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        with mode_store._LOCK:
            mode_store._CACHE["record"] = None
            mode_store._CACHE["loaded_at"] = 0.0
        self.catalog = patch("service.mode_store._configured_catalog", return_value=None)
        self.catalog.start()
        self.addCleanup(self.catalog.stop)

    def test_mode_persists_in_local_mirror_across_cache_reset(self):
        result = mode_store.set_mode("EXAM")
        self.assertEqual(result["mode"], "EXAM")
        self.assertTrue(result["examMode"])
        with mode_store._LOCK:
            mode_store._CACHE["record"] = None
            mode_store._CACHE["loaded_at"] = 0.0
        self.assertEqual(mode_store.get_mode(force=True)["mode"], "EXAM")
        mode_store.set_mode("PRACTICE")
        self.assertFalse(mode_store.mode_status()["examMode"])

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValueError):
            mode_store.set_mode("GUIDED")


class ExamBlockingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_exam_mode_blocks_chat_before_validation_or_generation(self):
        exam = {"mode": "EXAM", "examMode": True, "message": mode_store.EXAM_MESSAGE,
                "updatedAt": None, "modes": ["PRACTICE", "EXAM"]}
        with patch("service.main.mode_status", return_value=exam), \
             patch("service.main.answer_question", side_effect=AssertionError("must not run")):
            response = self.client.post("/api/chat", json={
                "question": "What is the LOD limit?", "activeMachine": "", "mode": "PRACTICE",
            })
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["answer"], mode_store.EXAM_MESSAGE)
        self.assertTrue(body["examMode"])
        self.assertTrue(body["blocked"])
        self.assertEqual(body["sources"], [])


class TutorFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = machine_catalog()

    def test_missing_machine_returns_clarification_without_retrieval(self):
        with patch("service.tutor.embed_query", side_effect=AssertionError("must not embed")), \
             patch("service.tutor._collection", side_effect=AssertionError("must not retrieve")):
            result = answer_question("Why is my Start button locked?", "", None, "PRACTICE")
        self.assertEqual(result["answer"], MACHINE_CLARIFICATION)
        self.assertTrue(result["needsMachineSelection"])
        self.assertEqual(result["sources"], [])

    def test_named_machine_works_without_selection(self):
        machine, multiple = route_machine("What is the LOD limit in the dryer?", "", self.catalog)
        self.assertEqual(machine.code, "VM-DRY")
        self.assertFalse(multiple)
        self.assertEqual(route_machine("Why is my Start button locked?", "", self.catalog), (None, False))

    def test_scenario_title_is_detected_from_question(self):
        scenarios = [
            {"id": "disp-alarm-02", "title": "HEPA Differential Pressure Loss (Deviation)",
             "machineCode": "VM-DISP"},
            {"id": "para-dry-heater-02", "title": "Inlet Heating Coil Safety Relay Trip",
             "machineCode": "VM-DRY"},
        ]
        found = _scenario_mentions(
            "What should I do in the HEPA Differential Pressure Loss scenario?", scenarios
        )
        self.assertEqual([item["id"] for item in found], ["disp-alarm-02"])
        resolved, clarification = _resolve_scenario(
            "What should I do in the HEPA Differential Pressure Loss scenario?", None, scenarios, None
        )
        self.assertEqual(resolved["id"], "disp-alarm-02")
        self.assertIsNone(clarification)

    def test_generic_scenario_question_asks_for_clarification_when_ambiguous(self):
        scenarios = [
            {"id": "one", "title": "First Scenario", "machineCode": "VM-DRY"},
            {"id": "two", "title": "Second Scenario", "machineCode": "VM-DRY"},
        ]
        resolved, clarification = _resolve_scenario("What should I do in this scenario?", None, scenarios, None)
        self.assertIsNone(resolved)
        self.assertIn("Which scenario", clarification)


class ScenarioReplacementTests(unittest.TestCase):
    def test_uploaded_scenario_can_be_replaced(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "machines").mkdir()
            catalog = LocalCatalog(":memory:")
            self.addCleanup(catalog.close)
            index = Mock()
            index.counts.return_value = {}
            index.machine_counts.return_value = {}
            index.total_chunks.return_value = 0
            workspace = AdminWorkspace(catalog, index, root,
                                       scenario_registry=lambda: {"scenarios": {}},
                                       machine_metadata=lambda: {}, health=lambda _: {})
            first = workspace.stage("scenario.json", json.dumps(SCENARIO).encode())
            updated = {**SCENARIO, "description": "Updated synthetic example"}
            second = workspace.stage("scenario.json", json.dumps(updated).encode(), document_id=first["id"])
            self.assertEqual(second["id"], first["id"])
            self.assertEqual(second["version"], 2)
            self.assertEqual(workspace.document(first["id"])["storage_path"] != first["storage_path"], True)


if __name__ == "__main__":
    unittest.main()
