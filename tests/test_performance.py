"""Check caches, streamed progress and timing without calling a model."""

import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from service import ollama_client
from service.embedding_cache import DocumentEmbeddingCache
from service.main import app
from service.progress import notify, progress_callback
from service.scenario_store import _persistent_collection, existing_collection
from scripts.benchmark_tutor import PeakRamSampler


class PerformanceTests(unittest.TestCase):
    def test_query_cache_returns_independent_vectors(self):
        ollama_client._embed_query_cached.cache_clear()
        self.addCleanup(ollama_client._embed_query_cached.cache_clear)
        with patch.object(ollama_client, "request_json", return_value={"embeddings": [[1, 2]]}) as request:
            vector = ollama_client.embed_query("example")
            vector[0] = 99
            self.assertEqual(ollama_client.embed_query("example"), [1.0, 2.0])
            self.assertEqual(request.call_count, 1)

    def test_default_connection_timeout_is_configurable(self):
        response = io.BytesIO(b'{"status":"ok"}')
        with patch.object(ollama_client, "CONNECTION_TIMEOUT", 7), \
             patch.object(ollama_client.HTTP, "open", return_value=response) as open_request:
            self.assertEqual(ollama_client.request_json("/api/status"), {"status": "ok"})
        self.assertEqual(open_request.call_args.kwargs["timeout"], 7)

    def test_generation_context_window_is_configurable(self):
        with patch.object(ollama_client, "NUM_CTX", 4096), patch.object(ollama_client, "NUM_PREDICT", 80):
            self.assertEqual(ollama_client.generation_options()["num_ctx"], 4096)
            self.assertEqual(ollama_client.generation_options()["num_predict"], 80)

    def test_persistent_collection_is_reused_by_resolved_path(self):
        _persistent_collection.cache_clear()
        self.addCleanup(_persistent_collection.cache_clear)
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "chroma.sqlite3").touch()
            client = patch("service.scenario_store.chromadb.PersistentClient")
            fake_client = client.start()
            self.addCleanup(client.stop)
            fake_client.return_value.get_collection.return_value = object()
            with patch("service.scenario_store.chroma_path", return_value=Path(directory)):
                first = existing_collection()
                second = existing_collection()
            self.assertIs(first, second)
            self.assertEqual(fake_client.call_count, 1)

    @unittest.skipUnless(sys.platform == "win32", "Windows memory API is used by the benchmark sampler.")
    def test_ram_sampler_reports_available_and_peak_memory(self):
        sampler = PeakRamSampler()
        sampler.start()
        time.sleep(0.12)
        result = sampler.stop()
        self.assertGreater(result["systemRamTotalMb"], 0)
        self.assertGreaterEqual(result["availableAtStartMb"], result["minimumAvailableMb"])
        self.assertGreaterEqual(result["peakSystemUsedMb"], 0)

    def test_document_cache_keys_include_text_and_model(self):
        cache = DocumentEmbeddingCache(2)
        with patch("service.embedding_cache.embed_texts", side_effect=lambda texts, *_: [[len(t)] for t in texts]) as embed:
            self.assertEqual(cache.embed(["one", "two"], "local", "model"), [[3], [3]])
            self.assertEqual(cache.embed(["one"], "local", "model"), [[3]])
            cache.embed(["one"], "local", "other")
            cache.embed(["changed"], "local", "model")
            self.assertEqual(embed.call_count, 3)

    def test_ollama_stream_buffers_json_and_reports_progress(self):
        events = [
            {"message": {"content": '{"answer":'}, "done": False},
            {"message": {"content": '"example","sufficient":true,"inScope":true}'}, "done": True},
        ]
        response = io.BytesIO(("\n".join(json.dumps(e) for e in events) + "\n").encode())
        notices = []
        token = progress_callback.set(notices.append)
        try:
            with patch.object(ollama_client, "THINK_MODE", False), \
                 patch.object(ollama_client, "NUM_CTX", 4096), \
                 patch.object(ollama_client.HTTP, "open", return_value=response) as open_request:
                result = ollama_client.generate_answer("context", "question")
        finally:
            progress_callback.reset(token)
        self.assertEqual(result["answer"], "example")
        self.assertEqual(notices[0]["stage"], "generating")
        self.assertEqual(open_request.call_args.kwargs["timeout"], ollama_client.CHAT_TIMEOUT)
        body = json.loads(open_request.call_args.args[0].data.decode("utf-8"))
        self.assertIs(body["think"], False)
        self.assertEqual(body["options"]["num_ctx"], 4096)

    def test_chat_stream_emits_progress_and_result(self):
        def answer(*args):
            notify("retrieving")
            return {"answer": "Example"}
        with patch("service.main.answer_question", side_effect=answer):
            response = TestClient(app).post("/api/chat/stream", json={
                "question": "Example", "activeMachine": "VM-DEMO", "mode": "PRACTICE",
            })
        events = [json.loads(line) for line in response.text.splitlines()]
        self.assertEqual(events[0]["type"], "progress")
        self.assertEqual(events[-1]["data"]["answer"], "Example")

    def test_stream_returns_validation_error(self):
        response = TestClient(app).post("/api/chat/stream", json={"question": ""})
        event = json.loads(response.text.splitlines()[-1])
        self.assertEqual(event["status"], 400)


if __name__ == "__main__":
    unittest.main()
