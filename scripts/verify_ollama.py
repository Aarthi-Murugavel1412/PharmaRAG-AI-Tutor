"""Verify the configured Ollama chat and embedding models without downloading."""

from __future__ import annotations

import json
import math
import os
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen2.5:3b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
HTTP = build_opener(ProxyHandler({}))


def post(path: str, payload: dict[str, object]) -> dict[str, object]:
    request = Request(
        f"{BASE_URL}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with HTTP.open(request, timeout=120) as response:
        result = json.load(response)
    if not isinstance(result, dict):
        raise ValueError(f"Unexpected response from {path}.")
    return result


def main() -> int:
    try:
        with HTTP.open(f"{BASE_URL}/api/tags", timeout=5) as response:
            tags = json.load(response)
        available = {item.get("name") for item in tags.get("models", [])}
        if CHAT_MODEL not in available:
            raise ValueError(f"Chat model {CHAT_MODEL!r} is not installed. No pull was attempted.")
        if not any(name == EMBED_MODEL or name.startswith(f"{EMBED_MODEL}:") for name in available if name):
            raise ValueError(f"Embedding model {EMBED_MODEL!r} is not installed. No pull was attempted.")

        chat = post(
            "/api/chat",
            {
                "model": CHAT_MODEL,
                "messages": [{"role": "user", "content": "Reply with one word: READY"}],
                "options": {"temperature": 0, "num_ctx": 2048},
                "stream": False,
            },
        )
        response_text = str(chat.get("message", {}).get("content", "")).strip()
        if not response_text:
            raise ValueError("The chat model returned an empty response.")

        embedding = post(
            "/api/embed",
            {
                "model": EMBED_MODEL,
                "input": "A sample sentence for testing pharmaceutical knowledge base embeddings.",
            },
        )
        vectors = embedding.get("embeddings")
        if not isinstance(vectors, list) or not vectors or not isinstance(vectors[0], list) or not vectors[0]:
            raise ValueError("The embedding model returned no vector.")
        vector = vectors[0]
        if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in vector):
            raise ValueError("The embedding contains a non-finite or non-numeric value.")

        print(f"Ollama: {BASE_URL}")
        print(f"Chat model: {CHAT_MODEL}; response: {response_text}")
        print(f"Embedding model: {EMBED_MODEL}; dimensions: {len(vector)}; finite values: yes")
        return 0
    except (OSError, URLError, ValueError, json.JSONDecodeError) as exc:
        print(f"Ollama verification failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

