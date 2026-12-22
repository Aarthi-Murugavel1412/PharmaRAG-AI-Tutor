"""Small client for the configured local Ollama models."""

from __future__ import annotations

import json
import math
import os
import socket
import time
from functools import lru_cache
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

from dotenv import load_dotenv

from service.scenario_store import create_http_opener
from service.progress import notify, progress_callback

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
CHAT_MODEL = os.getenv("CHAT_MODEL", "qwen3:1.7b")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")


def duration_setting(value: str) -> str | int:
    return int(value) if value.lstrip("-").isdigit() else value


def integer_setting(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def thinking_setting(value: str) -> bool | str | None:
    normalized = value.strip().casefold()
    if normalized in ("", "auto", "default"):
        return None
    if normalized == "true":
        return True
    if normalized == "false":
        return False
    if normalized in ("low", "medium", "high", "max"):
        return normalized
    return None


CHAT_KEEP_ALIVE = duration_setting(os.getenv("OLLAMA_CHAT_KEEP_ALIVE", "2m"))
EMBED_KEEP_ALIVE = duration_setting(os.getenv("OLLAMA_EMBED_KEEP_ALIVE", "0"))
NUM_PREDICT = integer_setting("OLLAMA_NUM_PREDICT", 120, 32, 256)
NUM_CTX = integer_setting("OLLAMA_NUM_CTX", 2048, 512, 8192)
QUERY_CACHE_SIZE = integer_setting("TUTOR_QUERY_CACHE_SIZE", 128, 0, 1024)
THINK_MODE = thinking_setting(os.getenv("OLLAMA_THINK_MODE", "auto"))


def timeout_setting(name: str, default: int) -> int:
    try:
        return max(1, min(600, int(os.getenv(name, str(default)))))
    except ValueError:
        return default


CONNECTION_TIMEOUT = timeout_setting("OLLAMA_CONNECTION_TIMEOUT_SECONDS", 10)
EMBED_TIMEOUT = timeout_setting("OLLAMA_EMBED_TIMEOUT_SECONDS", 120)
CHAT_TIMEOUT = timeout_setting("OLLAMA_CHAT_TIMEOUT_SECONDS", 120)
TAGS_TIMEOUT = timeout_setting("OLLAMA_TAGS_TIMEOUT_SECONDS", 5)
HTTP = create_http_opener()


class ModelUnavailable(RuntimeError):
    pass


class ModelTimeout(RuntimeError):
    pass


def request_json(path: str, body: dict | None = None, timeout: int | None = None) -> dict:
    timeout = CONNECTION_TIMEOUT if timeout is None else timeout
    request = Request(
        f"{BASE_URL}{path}",
        data=json.dumps(body).encode("utf-8") if body is not None else None,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST" if body is not None else "GET",
    )
    try:
        with HTTP.open(request, timeout=timeout) as response:
            result = json.load(response)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise ModelUnavailable(f"Ollama returned HTTP {exc.code} at {BASE_URL}{path}: {detail}") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise ModelTimeout(f"Ollama did not respond within {timeout} seconds.") from exc
    except URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise ModelTimeout(f"Ollama did not respond within {timeout} seconds.") from exc
        raise ModelUnavailable(
            f"Cannot reach Ollama at {BASE_URL}. Start Ollama and check OLLAMA_BASE_URL."
        ) from exc
    except (OSError, ValueError) as exc:
        raise ModelUnavailable(f"Could not read the Ollama response at {BASE_URL}: {exc}") from exc
    if not isinstance(result, dict):
        raise ModelUnavailable("Ollama returned an unexpected response.")
    return result


def installed_models() -> list[str]:
    return [item["name"] for item in request_json("/api/tags", timeout=TAGS_TIMEOUT).get("models", [])
            if item.get("name")]


def model_is_installed(model: str, names: list[str]) -> bool:
    return model in names or (":" not in model and f"{model}:latest" in names)


@lru_cache(maxsize=QUERY_CACHE_SIZE)
def _embed_query_cached(text: str, model: str, base_url: str) -> tuple[float, ...]:
    result = request_json(
        "/api/embed",
        {"model": model, "input": text, "keep_alive": EMBED_KEEP_ALIVE},
        timeout=EMBED_TIMEOUT,
    )
    vectors = result.get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != 1 or not isinstance(vectors[0], list):
        raise ModelUnavailable("Ollama returned an invalid embedding response.")
    if not vectors[0] or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in vectors[0]):
        raise ModelUnavailable("Ollama returned an invalid embedding vector.")
    return tuple(float(v) for v in vectors[0])


def embed_query(text: str) -> list[float]:
    return list(_embed_query_cached(text, EMBED_MODEL, BASE_URL))


def generation_options() -> dict:
    return {"temperature": 0.1, "num_ctx": NUM_CTX, "num_predict": NUM_PREDICT}


def _stream_chat(body: dict) -> dict:
    request = Request(
        f"{BASE_URL}/api/chat", data=json.dumps({**body, "stream": True}).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    parts, last_notice = [], 0.0
    try:
        with HTTP.open(request, timeout=CHAT_TIMEOUT) as response:
            for line in response:
                if not line.strip():
                    continue
                event = json.loads(line)
                if event.get("error"):
                    raise ModelUnavailable(str(event["error"]))
                content = event.get("message", {}).get("content", "")
                if content:
                    parts.append(content)
                    current = time.monotonic()
                    if current - last_notice >= 0.5:
                        notify("generating", updates=len(parts))
                        last_notice = current
                if event.get("done"):
                    return {"message": {"content": "".join(parts)}, **{
                        key: event[key] for key in ("total_duration", "load_duration", "prompt_eval_count",
                                                    "prompt_eval_duration", "eval_count", "eval_duration")
                        if key in event
                    }}
    except HTTPError as exc:
        raise ModelUnavailable(f"Ollama returned HTTP {exc.code} for chat.") from exc
    except (TimeoutError, socket.timeout) as exc:
        raise ModelTimeout(f"Ollama did not respond within {CHAT_TIMEOUT} seconds.") from exc
    except URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise ModelTimeout(f"Ollama did not respond within {CHAT_TIMEOUT} seconds.") from exc
        raise ModelUnavailable("Cannot reach Ollama for chat.") from exc
    except (OSError, ValueError) as exc:
        raise ModelUnavailable(f"Could not read the Ollama chat response: {exc}") from exc
    raise ModelUnavailable("Ollama ended the chat stream before completion.")


def generate_answer(system: str, question: str) -> dict:
    body = {
        "model": CHAT_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": question}],
        "format": "json", "stream": False, "keep_alive": CHAT_KEEP_ALIVE,
        "options": generation_options(),
    }
    if THINK_MODE is not None:
        body["think"] = THINK_MODE
    result = _stream_chat(body) if progress_callback.get() else request_json("/api/chat", body, timeout=CHAT_TIMEOUT)
    try:
        answer = json.loads(result["message"]["content"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ModelUnavailable("Ollama returned an unreadable answer.") from exc
    if not isinstance(answer, dict) or not isinstance(answer.get("answer"), str):
        raise ModelUnavailable("Ollama returned an incomplete answer.")
    return answer
