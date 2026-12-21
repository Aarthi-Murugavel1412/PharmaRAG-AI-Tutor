"""Local unit tests for routing and chat error handling."""

import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from service.main import app
from service.ollama_client import ModelTimeout, ModelUnavailable, model_is_installed
from service.tutor import (
    _comparisons_are_consistent, _prestart_check, _scenario_comparison, machine_catalog, route_machine,
)


class RoutingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = machine_catalog()

    def test_named_machine_overrides_selection(self):
        machine, multiple = route_machine("What is the LOD limit in the dryer?", "VM-DISP", self.catalog)
        self.assertEqual(machine.code, "VM-DRY")
        self.assertFalse(multiple)

    def test_selected_machine_is_used_without_a_name(self):
        machine, multiple = route_machine("Why is my Start button locked?", "VM-MILL", self.catalog)
        self.assertEqual(machine.code, "VM-MILL")
        self.assertFalse(multiple)

    def test_first_named_machine_is_used(self):
        machine, multiple = route_machine("Compare the dryer and the tablet press", "VM-DISP", self.catalog)
        self.assertEqual(machine.code, "VM-DRY")
        self.assertTrue(multiple)

    def test_model_names_with_latest_tag(self):
        self.assertTrue(model_is_installed("nomic-embed-text", ["nomic-embed-text:latest"]))
        self.assertFalse(model_is_installed("qwen2.5:3b", ["qwen2.5:1.5b"]))

    def test_scenario_comparison(self):
        pieces = [{"metadata": {"chunk_type": "safe_context"}, "text":
                   'Initial state: {"pressurePa":12}\nTarget parameter: alarm below 15 Pa'}]
        self.assertIn("12 Pa, which is below", _scenario_comparison(pieces))
        self.assertTrue(_comparisons_are_consistent("12 Pa is below the threshold of 15 Pa."))
        self.assertFalse(_comparisons_are_consistent("12 Pa is below the threshold of 10 Pa."))

    def test_prestart_check_uses_machine_and_control_sources(self):
        sections = [{"text": "1. Run SCREEN CHECK first. The rotor is interlocked until the screen is verified."}]
        controls = [{"text": "3. Ready: when all interlocks pass, the Start command unlocks."}]
        name, instruction = _prestart_check("Why is my Start button locked?", sections, controls)
        self.assertEqual(name, "screen")
        self.assertIn("SCREEN CHECK", instruction)
        self.assertIn("Start command unlocks", instruction)


class ChatTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)

    def test_question_length(self):
        response = self.client.post("/api/chat", json={
            "question": "x" * 1001, "activeMachine": "VM-DISP", "mode": "PRACTICE",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")

    def test_unknown_machine(self):
        response = self.client.post("/api/chat", json={
            "question": "What pressure should I maintain?", "activeMachine": "VM-UNKNOWN", "mode": "PRACTICE",
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("Unknown activeMachine", response.json()["error"]["message"])

    def test_model_errors(self):
        payload = {"question": "What is the LOD limit?", "activeMachine": "VM-DRY", "mode": "PRACTICE"}
        for error, status, code in (
            (ModelUnavailable("Ollama unavailable"), 503, "MODEL_UNAVAILABLE"),
            (ModelTimeout("Ollama timed out"), 504, "MODEL_TIMEOUT"),
        ):
            with self.subTest(code=code), patch("service.main.answer_question", side_effect=error):
                response = self.client.post("/api/chat", json=payload)
                self.assertEqual(response.status_code, status)
                self.assertEqual(response.json()["error"]["code"], code)

    def test_scenario_validation(self):
        response = self.client.post("/api/rag/register-scenario", json={"id": "invalid"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["error"]["code"], "VALIDATION_ERROR")


if __name__ == "__main__":
    unittest.main()
