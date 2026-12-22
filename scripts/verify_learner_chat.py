"""Ask the live Learner Chatbot questions grounded in the uploaded verification documents."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests

DEFAULT_CASES = [
    {
        "name": "uploaded_markdown_limit",
        "machine": "VM-ADM-01",
        "question": "What is the mixing speed limit?",
        "expect": ["1450"],
        "sourceHint": "admin_verification_mixer.md",
    },
    {
        "name": "uploaded_markdown_range",
        "machine": "VM-ADM-01",
        "question": "What is the mixing temperature range?",
        "expect": ["18", "26"],
        "sourceHint": "admin_verification_mixer.md",
    },
    {
        "name": "uploaded_pdf_limit",
        "machine": "VM-ADM-02",
        "question": "For the Admin Verification Tablet Press, what is the compression force limit?",
        "expect": ["32"],
        "sourceHint": "admin_verification_tablet_press.pdf",
    },
    {
        "name": "existing_preloaded_sop",
        "machine": "VM-DRY",
        "question": "What is the inlet air temperature limit?",
        "expect": ["60", "70"],
        "sourceHint": "machine_VM-DRY.md",
    },
]


def ask(session: requests.Session, base_url: str, machine: str, question: str) -> dict:
    response = session.post(
        base_url + "/api/chat",
        json={"question": question, "activeMachine": machine, "mode": "PRACTICE"},
        timeout=300,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Chat request failed with HTTP {response.status_code}: {response.text[:300]}")
    return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--machine", help="Custom machine code (use with --question).")
    parser.add_argument("--question", help="Custom question to ask the learner tutor.")
    parser.add_argument("--expect", action="append", default=[], help="Expected substring in the answer (repeatable).")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    cases = list(DEFAULT_CASES)
    if args.question:
        if not args.machine:
            parser.error("--question requires --machine.")
        cases = [{"name": "custom", "machine": args.machine, "question": args.question,
                  "expect": args.expect, "sourceHint": None}]

    session = requests.Session()
    session.trust_env = False
    sys.stdout.reconfigure(encoding="utf-8")
    results = []
    all_passed = True
    for case in cases:
        try:
            reply = ask(session, base_url, case["machine"], case["question"])
        except Exception as exc:
            print(f"[FAIL] {case['name']}: {exc}", file=sys.stderr)
            results.append({"case": case["name"], "passed": False, "error": str(exc)})
            all_passed = False
            continue
        answer = reply.get("answer") or ""
        lowered = answer.casefold()
        missing = [token for token in case["expect"] if token.casefold() not in lowered]
        sources = [source.get("sourceFilename") or "" for source in reply.get("sources", [])]
        source_ok = case["sourceHint"] is None or any(
            source.endswith(case["sourceHint"]) for source in sources
        )
        passed = not reply.get("insufficientInformation") and not missing and source_ok
        if not passed:
            all_passed = False
        entry = {
            "case": case["name"],
            "passed": passed,
            "machineUsed": reply.get("machineUsed"),
            "question": case["question"],
            "answer": answer,
            "answerStyle": reply.get("answerStyle"),
            "expected": case["expect"],
            "missingExpected": missing,
            "sources": sources,
            "elapsedSeconds": reply.get("elapsedSeconds"),
            "insufficientInformation": reply.get("insufficientInformation"),
        }
        results.append(entry)
        tag = "PASS" if passed else "FAIL"
        print(f"[{tag}] {case['name']}: {answer}")
        print(f"       machine={entry['machineUsed']} style={entry['answerStyle']} sources={sources}")
    print(json.dumps({"passed": all_passed, "results": results}, ensure_ascii=False, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
