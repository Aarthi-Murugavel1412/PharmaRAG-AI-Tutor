"""Measure the existing tutor without changing knowledge-base records."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import sys
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from service import ollama_client, tutor

CASES = {
    "pressure": ("What pressure should I maintain?", "VM-DISP", r"(?s)10.*25|25.*10"),
    "dryer": ("What is the LOD limit in the dryer?", "VM-DISP", r"1(?:\.0)?\s*(?:to|[-–])\s*2(?:\.0)?\s*%"),
    "long": (
        "I am reviewing the fluid bed dryer training material. What is the LOD limit "
        "for the dryer, and how should I interpret the stated operating limit?",
        "VM-DISP", r"1(?:\.0)?\s*(?:to|[-–])\s*2(?:\.0)?\s*%",
    ),
    "blend": ("What is the RSD limit?", "VM-BLEND", r"2(?:\.0)?\s*%"),
    "scenario": ("My gauge shows 12 Pa and the alarm is red. Why is that dangerous?",
                 "VM-DISP", r"12.*15|15.*12"),
    "guided": ("What should I do?", "VM-DISP", r"\?|consider|check|think"),
}
SCENARIO_CASES = {"scenario": ("disp-alarm-02", "PRACTICE"), "guided": ("disp-alarm-02", "GUIDED")}
MACHINE_SOURCE_CASES = {"pressure": "VM-DISP", "dryer": "VM-DRY", "long": "VM-DRY", "blend": "VM-BLEND"}
EXPECTED_SECTION = "Critical Process Parameters & Operating Limits"


class PeakRamSampler:
    """Sample Windows system RAM through the OS API without extra packages."""

    def __init__(self):
        self.enabled = sys.platform == "win32"
        self.total_mb = None
        self.start_available_mb = None
        self.min_available_mb = None
        self.stop_event = threading.Event()
        self.thread = None
        self.lock = threading.Lock()
        if self.enabled:
            class MemoryStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            self.status_type = MemoryStatus

    def sample(self):
        if not self.enabled:
            return
        status = self.status_type()
        status.dwLength = ctypes.sizeof(status)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return
        total = status.ullTotalPhys / 1024 / 1024
        available = status.ullAvailPhys / 1024 / 1024
        with self.lock:
            self.total_mb = total
            if self.start_available_mb is None:
                self.start_available_mb = available
            self.min_available_mb = available if self.min_available_mb is None else min(self.min_available_mb, available)

    def _run(self):
        while not self.stop_event.is_set():
            self.sample()
            self.stop_event.wait(0.1)

    def start(self):
        self.sample()
        if self.enabled:
            self.thread = threading.Thread(target=self._run, name="ram-sampler", daemon=True)
            self.thread.start()

    def stop(self) -> dict | None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1)
        self.sample()
        if self.total_mb is None:
            return None
        minimum = self.min_available_mb or self.total_mb
        return {"systemRamTotalMb": round(self.total_mb, 1),
                "availableAtStartMb": round(self.start_available_mb, 1),
                "minimumAvailableMb": round(minimum, 1),
                "peakSystemUsedMb": round(self.total_mb - minimum, 1)}


def run_case(name: str, model: str, sop_k: int, general_k: int, stream: bool,
             prompt_style: str, think: str = "auto", force_generation: bool = False) -> dict:
    think_value = None if think == "auto" else think == "true" if think in ("true", "false") else think
    question, machine, pattern = CASES[name]
    timings = {"embeddingMs": 0.0, "retrievalMs": 0.0, "generationMs": 0.0}
    model_metrics = []
    retrieved = []
    marks = {}
    streamed_info = {}
    original_embed = tutor.embed_query
    original_matches = tutor._matches
    original_scenario = tutor._scenario_pieces
    original_generate = tutor.generate_answer
    original_request = ollama_client.request_json

    def elapsed(start):
        return round((time.perf_counter() - start) * 1000, 2)

    def embed(*args, **kwargs):
        start = time.perf_counter()
        try:
            return original_embed(*args, **kwargs)
        finally:
            timings["embeddingMs"] += elapsed(start)

    def matches(collection, vector, where, count):
        start = time.perf_counter()
        try:
            limit = general_k if "general_chunk" in json.dumps(where) else sop_k
            result = original_matches(collection, vector, where, limit)
            retrieved.extend(row["text"] for row in result if row.get("text"))
            return result
        finally:
            timings["retrievalMs"] += elapsed(start)
            marks["retrievalEnd"] = time.perf_counter()

    def scenario(*args, **kwargs):
        start = time.perf_counter()
        try:
            result = original_scenario(*args, **kwargs)
            retrieved.extend(row["text"] for row in result if row.get("text"))
            return result
        finally:
            timings["retrievalMs"] += elapsed(start)

    def metrics(result):
        fields = ("total_duration", "load_duration", "prompt_eval_count",
                  "prompt_eval_duration", "eval_count", "eval_duration")
        model_metrics.append({key: result[key] for key in fields if key in result})

    def request(path, *args, **kwargs):
        result = original_request(path, *args, **kwargs)
        if path in ("/api/embed", "/api/chat"):
            metrics(result)
        return result

    def streamed_answer(system, question):
        body = {
            "model": model, "messages": [{"role": "system", "content": system},
                                         {"role": "user", "content": question}],
            "format": "json", "stream": True, "keep_alive": ollama_client.CHAT_KEEP_ALIVE,
            "options": ollama_client.generation_options(),
        }
        if think_value is not None:
            body["think"] = think_value
        req = Request(
            ollama_client.BASE_URL + "/api/chat", data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"}, method="POST",
        )
        started = time.perf_counter()
        parts = []
        thinking_chars = 0
        with ollama_client.HTTP.open(req, timeout=120) as response:
            for line in response:
                if not line.strip():
                    continue
                event = json.loads(line)
                message = event.get("message", {})
                thinking_chars += len(message.get("thinking", "") or "")
                content = message.get("content", "")
                if content and not parts:
                    timings["timeToFirstTokenMs"] = elapsed(started)
                if content:
                    parts.append(content)
                if event.get("done"):
                    metrics(event)
        answer = json.loads("".join(parts))
        if not isinstance(answer, dict) or not isinstance(answer.get("answer"), str):
            raise ValueError("Ollama returned an incomplete answer.")
        streamed_info.update(thinkRequested=body.get("think", "auto"), thinkingChars=thinking_chars,
                             thinkingDisabledOutput=(think == "false" and thinking_chars == 0))
        return answer

    def generate(*args, **kwargs):
        start = time.perf_counter()
        timings["contextMs"] = round((start - marks.get("retrievalEnd", start)) * 1000, 2)
        marks["promptSha256"] = hashlib.sha256(args[0].encode("utf-8")).hexdigest()
        try:
            return (streamed_answer if stream else original_generate)(*args, **kwargs)
        finally:
            timings["generationMs"] += elapsed(start)

    started = time.perf_counter()
    ram = PeakRamSampler()
    ram.start()
    result = {"case": name, "model": model, "sopK": sop_k, "generalK": general_k, "promptStyle": prompt_style,
              "streamedBenchmark": stream, "thinkMode": think, "forceGeneration": force_generation}
    try:
        with ExitStack() as stack:
            for obj, attribute, replacement in (
                (ollama_client, "CHAT_MODEL", model),
                (ollama_client, "THINK_MODE", think_value),
                (ollama_client, "request_json", request),
                (tutor, "PROMPT_STYLE", prompt_style),
                (tutor, "embed_query", embed), (tutor, "_matches", matches),
                (tutor, "_scenario_pieces", scenario), (tutor, "generate_answer", generate),
                (tutor, "find_limit_answer", (lambda *_: None) if force_generation else tutor.find_limit_answer),
            ):
                stack.enter_context(patch.object(obj, attribute, replacement))
            scenario_id, mode = SCENARIO_CASES.get(name, (None, "PRACTICE"))
            answer = tutor.answer_question(question, machine, scenario_id, mode)
        unsupported = sorted(tutor._number_values(answer["answer"]) - tutor._number_values(" ".join(retrieved)))
        sources = answer.get("sources", [])
        machine_code = MACHINE_SOURCE_CASES.get(name)
        machine_citation = any(source.get("type") == "machine"
                               and source.get("sectionHeading") == EXPECTED_SECTION
                               and f"machine_{machine_code}.md" in (source.get("sourceFilename") or "")
                               for source in sources) if machine_code else True
        scenario_id = SCENARIO_CASES.get(name, (None, None))[0]
        scenario_citation = (not scenario_id or any(
            source.get("type") == "scenario" and scenario_id in (source.get("sourceFilename") or "")
            for source in sources
        ))
        generation_metric = next((item for item in reversed(model_metrics) if item.get("eval_duration")), {})
        tokens_per_second = (generation_metric.get("eval_count", 0) * 1_000_000_000 /
                             generation_metric["eval_duration"] if generation_metric.get("eval_duration") else None)
        result.update(answer=answer["answer"], patternMatched=bool(re.search(pattern, answer["answer"], re.I)),
                      machine=answer["machineUsed"], insufficient=answer["insufficientInformation"],
                      unsupportedNumbers=unsupported, scenario=answer.get("scenarioUsed"),
                      sourceCitations=sources, citationCheck=machine_citation and scenario_citation,
                      retrievedChunkIds=[source.get("chunkId") for source in sources],
                      promptSha256=marks.get("promptSha256"),
                      tokensPerSecond=round(tokens_per_second, 2) if tokens_per_second else None)
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    memory = ram.stop()
    timings["totalMs"] = elapsed(started)
    timings["otherProcessingMs"] = round(max(0, timings["totalMs"] - sum(
        timings.get(key, 0) for key in ("embeddingMs", "retrievalMs", "contextMs", "generationMs")
    )), 2)
    result.update(timings=timings, ollamaMetrics=model_metrics, memory=memory, streamedInfo=streamed_info)
    try:
        loaded = original_request("/api/ps", timeout=5).get("models", [])
        result["loadedModels"] = [{k: m.get(k) for k in ("name", "size", "size_vram")} for m in loaded]
    except Exception:
        result["loadedModels"] = None
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--model", default=ollama_client.CHAT_MODEL)
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--sop-k", type=int, default=3)
    parser.add_argument("--general-k", type=int, default=2)
    parser.add_argument("--prompt-style", choices=("full", "compact"), default=tutor.PROMPT_STYLE)
    parser.add_argument("--measure-ttft", action="store_true", help="Use Ollama streaming for benchmark TTFT.")
    parser.add_argument("--think", choices=("auto", "false", "true", "low", "medium", "high", "max"),
                        default="auto", help="Send the model-specific top-level Ollama think setting.")
    parser.add_argument("--force-generation", action="store_true",
                        help="Compare chat models without the source-grounded limit shortcut.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeat < 1 or not 1 <= args.sop_k <= 8 or not 1 <= args.general_k <= 4:
        parser.error("Use a positive repeat count and valid retrieval sizes.")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    failures = 0
    with args.output.open("w", encoding="utf-8", newline="\n") as output:
        for name in args.case or CASES:
            for iteration in range(1, args.repeat + 1):
                row = run_case(name, args.model, args.sop_k, args.general_k, args.measure_ttft,
                               args.prompt_style, args.think, args.force_generation)
                row["iteration"] = iteration
                line = json.dumps(row, ensure_ascii=True)
                output.write(line + "\n")
                output.flush()
                print(line, flush=True)
                failures += "error" in row
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
