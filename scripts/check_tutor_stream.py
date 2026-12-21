"""Run read-only Practice and Guided checks against a running tutor."""

import argparse
import json
import time
from urllib.request import Request, urlopen

CASES = {
    "practice": {"question": "What pressure should I maintain?", "activeMachine": "VM-DISP", "mode": "PRACTICE"},
    "guided": {"question": "What should I do?", "activeMachine": "VM-DISP",
               "activeScenarioId": "disp-alarm-02", "mode": "GUIDED"},
}


def check(base_url, name):
    payload = CASES[name]
    request = Request(base_url.rstrip("/") + "/api/chat/stream", data=json.dumps(payload).encode(),
                      headers={"Content-Type": "application/json"}, method="POST")
    started = time.perf_counter()
    stages, result, error = [], None, None
    with urlopen(request, timeout=240) as response:
        for line in response:
            if not line.strip():
                continue
            event = json.loads(line)
            if event["type"] == "progress" and event["stage"] not in stages:
                stages.append(event["stage"])
            elif event["type"] == "result":
                result = event["data"]
            elif event["type"] == "error":
                error = event["data"]
    passed = bool(result and result.get("answer") and result.get("mode") == payload["mode"])
    return {"case": name, "passed": passed, "stages": stages, "error": error,
            "elapsedMs": round((time.perf_counter() - started) * 1000, 2),
            "answer": result.get("answer") if result else None,
            "timingsMs": result.get("timingsMs") if result else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--case", action="append", choices=CASES)
    args = parser.parse_args()
    passed = True
    for name in args.case or CASES:
        try:
            result = check(args.base_url, name)
        except Exception as exc:
            result = {"case": name, "passed": False, "error": str(exc)}
        print(json.dumps(result, ensure_ascii=True), flush=True)
        passed = passed and result["passed"]
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
