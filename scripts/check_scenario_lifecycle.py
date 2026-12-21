"""Exercise scenario updates with a new, temporary test registration."""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from service.scenario_store import create_http_opener, existing_collection

HTTP = create_http_opener()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")

    def request(method: str, path: str, body: dict | None = None) -> dict:
        req = Request(
            base + path, method=method,
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            headers={"Content-Type": "application/json"},
        )
        try:
            with HTTP.open(req, timeout=300) as response:
                return json.load(response)
        except HTTPError as exc:
            raise RuntimeError(f"{method} {path} returned {exc.code}: {exc.read().decode()}") from exc

    source = ROOT / "knowledge_base" / "scenarios" / "scenario_disp-alarm-02.json"
    scenario = json.loads(source.read_text(encoding="utf-8"))
    scenario_id = "tutor-check-" + uuid.uuid4().hex
    scenario["id"] = scenario_id
    scenario["source_filename"] = "temporary-tutor-check.json"
    created = False
    failures = []
    try:
        started = time.monotonic()
        registered = request("POST", "/api/rag/register-scenario", scenario)
        registered_at = time.monotonic()
        created = registered["status"] == "registered"
        elapsed = round(time.monotonic() - started, 2)
        if not created or registered["chunkCount"] != 2:
            raise RuntimeError("The temporary scenario was not registered as expected.")
        question = {
            "question": "What does the gauge reading mean in this scenario?",
            "activeMachine": "VM-DISP", "activeScenarioId": scenario_id, "mode": "PRACTICE",
        }
        asked_after = round(time.monotonic() - registered_at, 2)
        first = request("POST", "/api/chat", question)
        if first["scenarioUsed"] != scenario_id:
            failures.append("New scenario was not retrieved.")
        print(json.dumps({"case": "B4", "registrationSeconds": elapsed,
                          "secondsBeforeChat": asked_after, "scenarioUsed": first["scenarioUsed"]}), flush=True)

        scenario["initialState"]["rlafPressurePa"] = 9
        updated = request("POST", "/api/rag/register-scenario", scenario)
        rows = existing_collection().get(
            where={"$and": [{"record_type": "scenario_chunk"}, {"scenario_id": scenario_id}]},
            include=["documents", "metadatas"],
        )
        safe_text = " ".join(
            doc for doc, meta in zip(rows["documents"], rows["metadatas"])
            if meta["chunk_type"] == "safe_context"
        )
        if set(updated["chunkIds"]) != set(registered["chunkIds"]) or len(rows["ids"]) != 2:
            failures.append("Update changed IDs or left duplicate chunks.")
        if '"rlafPressurePa":9' not in safe_text or '"rlafPressurePa":12' in safe_text:
            failures.append("The indexed reading was not replaced.")
        second = request("POST", "/api/chat", question)
        if "9" not in second["answer"] or "12" in second["answer"]:
            failures.append("The updated answer did not use the new reading.")
        print(json.dumps({"case": "B2", "answer": second["answer"], "chunkCount": len(rows["ids"])}), flush=True)

        deleted = request("DELETE", "/api/rag/scenario/" + scenario_id)
        created = False
        third = request("POST", "/api/chat", question)
        if deleted["deletedChunkCount"] != 2 or third["scenarioUsed"] is not None:
            failures.append("Deleted scenario was still present.")
        print(json.dumps({"case": "B3", "deletedChunks": deleted["deletedChunkCount"],
                          "scenarioUsed": third["scenarioUsed"]}), flush=True)
    except Exception as exc:
        failures.append(str(exc))
    finally:
        if created:
            request("DELETE", "/api/rag/scenario/" + scenario_id)
    print(json.dumps({"pass": not failures, "issues": failures}), flush=True)
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
