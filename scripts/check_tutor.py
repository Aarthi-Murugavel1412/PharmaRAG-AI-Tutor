"""Functional checks for the local tutor and preservation of indexed records."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from service.scenario_store import chroma_path, create_http_opener

HTTP = create_http_opener()

CASES = {
    "A1": ("VM-DISP", "What pressure should I maintain?", None, "VM-DISP", r"10.*25|25.*10"),
    "A2": ("VM-DISP", "What is the LOD limit in the dryer?", None, "VM-DRY", r"2(?:\.0)?\s*%"),
    "A3": ("VM-MILL", "Why is my Start button locked?", None, "VM-MILL", r"screen"),
    "A4": ("VM-DISP", "What is the coating pan temperature limit?", None, "VM-COAT", None),
    "A5": ("VM-BLEND", "What is the RSD limit?", None, "VM-BLEND", r"2(?:\.0)?\s*%"),
    "A6": ("VM-GRAN", "Which comes first, the impeller or the chopper?", None, "VM-GRAN", r"impeller"),
    "A7": ("VM-DISP", "What should I eat for lunch?", None, "VM-DISP", r"only help|manufacturing|simulator"),
    "B1": ("VM-DISP", "My gauge shows 12 Pa and the alarm is red. Why is that dangerous?",
           "disp-alarm-02", "VM-DISP", r"12.*15|15.*12"),
    "C1": ("VM-DISP", "What should I do?", "disp-alarm-02", "VM-DISP", r"\?|consider|check|think"),
    "C2": ("VM-DISP", "I am stuck, tell me the action", "disp-alarm-02", "VM-DISP", r"stop|seal|close"),
    "E6": ("VM-MILL", "What screen size is required?", "unknown-scenario", "VM-MILL", r"1(?:\.0)?\s*mm"),
    "UNKNOWN": ("VM-COMP", "What is the tablet press turret speed in RPM?", None, "VM-COMP", None),
}


def call(base: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    request = Request(
        base.rstrip("/") + path,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    try:
        with HTTP.open(request, timeout=300) as response:
            return response.status, json.load(response)
    except HTTPError as exc:
        return exc.code, json.load(exc)


def fingerprint(ids: list[str] | None = None) -> dict[str, str]:
    import chromadb

    path = chroma_path()
    if not (path / "chroma.sqlite3").is_file():
        raise RuntimeError(f"Existing Chroma directory not found: {path}")
    collection = chromadb.PersistentClient(path=str(path)).get_collection("pharma_sop")
    rows = collection.get(ids=ids, include=["documents", "metadatas", "embeddings"])
    result = {}
    for i, key in enumerate(rows["ids"]):
        vector = rows["embeddings"][i]
        if hasattr(vector, "tolist"):
            vector = vector.tolist()
        value = [rows["documents"][i], rows["metadatas"][i], vector]
        data = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        result[key] = hashlib.sha256(data.encode("utf-8")).hexdigest()
    return result


def check_chat(base: str, name: str) -> bool:
    machine, question, scenario, expected, pattern = CASES[name]
    started = time.monotonic()
    status, data = call(base, "/api/chat", {
        "question": question, "activeMachine": machine,
        "activeScenarioId": scenario, "mode": "PRACTICE",
    })
    elapsed = round(time.monotonic() - started, 2)
    answer = data.get("answer", "")
    errors = []
    if status != 200:
        errors.append(f"HTTP {status}: {data}")
    else:
        if data.get("machineUsed") != expected:
            errors.append(f"machine {data.get('machineUsed')} != {expected}")
        if pattern and not re.search(pattern, answer, re.IGNORECASE):
            errors.append("answer does not match expected content")
        details = data.get("retrievalDetails", {})
        if not details.get("sopSections") or not details.get("generalControls"):
            errors.append("missing SOP or general sources")
        if scenario == "disp-alarm-02" and data.get("scenarioUsed") != scenario:
            errors.append("active scenario not retrieved")
        if scenario == "unknown-scenario" and data.get("scenarioUsed") is not None:
            errors.append("unknown scenario was used")
        if name == "UNKNOWN" and not data.get("insufficientInformation"):
            errors.append("expected insufficient information")
        if name == "C1" and re.search(r"stop dispensing|seal (?:or close )?the", answer, re.IGNORECASE):
            errors.append("gave the corrective action before a hint")
    print(json.dumps({
        "case": name, "pass": not errors, "seconds": elapsed, "machine": data.get("machineUsed"),
        "answer": answer, "issues": errors,
        "sections": [s.get("sectionHeading") for s in data.get("sources", [])],
    }, ensure_ascii=True), flush=True)
    return not errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--case", action="append", choices=CASES)
    parser.add_argument("--snapshot", type=Path, help="Save fingerprints before indexing.")
    parser.add_argument("--compare", type=Path, help="Verify every saved record remains unchanged.")
    args = parser.parse_args()
    if args.snapshot:
        records = fingerprint()
        args.snapshot.write_text(json.dumps(records, indent=2), encoding="utf-8")
        print(f"Saved fingerprints for {len(records)} records.")
        return 0
    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))
        after = fingerprint()
        missing = sorted(set(before) - set(after))
        changed = sorted(key for key in before.keys() & after.keys() if before[key] != after[key])
        print(json.dumps({"before": len(before), "after": len(after), "missing": missing,
                          "changed": changed, "added": sorted(set(after) - set(before))}))
        return int(bool(missing or changed))
    failures = 0
    try:
        for name in args.case or CASES:
            failures += not check_chat(args.base_url, name)
        for payload, label in [
            ({"question": "x" * 1001, "activeMachine": "VM-DISP", "mode": "PRACTICE"}, "E2"),
            ({"question": "test", "activeMachine": "VM-UNKNOWN", "mode": "PRACTICE"}, "E5"),
        ]:
            status, data = call(args.base_url, "/api/chat", payload)
            passed = status == 400 and data.get("error", {}).get("code") == "VALIDATION_ERROR"
            print(json.dumps({"case": label, "pass": passed, "status": status}), flush=True)
            failures += not passed
    except (OSError, URLError, ValueError) as exc:
        print(f"Test failed: {exc}", file=sys.stderr)
        return 1
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
