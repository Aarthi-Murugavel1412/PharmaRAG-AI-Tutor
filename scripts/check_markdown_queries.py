"""Check representative SOP answers and source headings without changing data."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from service.tutor import answer_question

CASES = [
    ("inlet_air_temperature", "What is the inlet air temperature limit?", "VM-DRY", {"60", "70"}),
    ("lod_range", "What is the LOD limit in the dryer?", "VM-DRY", {"1", "2"}),
    ("booth_pressure", "What pressure should I maintain?", "VM-DISP", {"10", "25"}),
    ("blend_rsd", "What is the RSD limit?", "VM-BLEND", {"2"}),
]
EXPECTED_HEADING = "Critical Process Parameters & Operating Limits"


def check() -> list[dict]:
    from service.tutor import _number_values

    results = []
    for name, question, machine, expected in CASES:
        started = time.perf_counter()
        answer = answer_question(question, machine, None, "PRACTICE")
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        headings = [source.get("sectionHeading") for source in answer.get("sources", [])]
        actual = _number_values(answer.get("answer", ""))
        passed = (not answer.get("insufficientInformation")
                  and answer.get("answerStyle") == "source_fact"
                  and expected.issubset(actual)
                  and EXPECTED_HEADING in headings)
        results.append({"case": name, "passed": passed, "machine": answer.get("machineUsed"),
                        "answer": answer.get("answer"), "section_headings": headings,
                        "expected_numbers": sorted(expected), "timings_ms": answer.get("timingsMs"),
                        "wall_ms": elapsed_ms})
    return results


def main() -> int:
    try:
        results = check()
    except Exception as exc:
        print(json.dumps({"status": "unavailable", "error": f"{type(exc).__name__}: {exc}"}, indent=2))
        return 1
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0 if all(item["passed"] for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
