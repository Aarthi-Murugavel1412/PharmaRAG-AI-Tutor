"""Report registered scenario IDs and their indexed chunk metadata."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from service.scenario_store import registered_scenario_ids, scenario_chunk_records  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect persistent scenario registry and Chroma chunks.")
    parser.add_argument("--scenario-id", help="Optional scenario ID filter.")
    parser.add_argument("--expected-scenarios", type=int)
    parser.add_argument("--expected-chunks", type=int)
    args = parser.parse_args()

    try:
        scenario_ids = registered_scenario_ids()
        records = scenario_chunk_records(args.scenario_id)
    except Exception as exc:
        print(f"Scenario inspection failed: {exc}", file=sys.stderr)
        return 1

    result = {
        "registeredScenarioIds": scenario_ids,
        "registeredScenarioCount": len(scenario_ids),
        "scenarioChunkCount": len(records),
        "chunks": [
            {
                "scenario_id": record["metadata"].get("scenario_id"),
                "machine_code": record["metadata"].get("machine_code"),
                "chunk_type": record["metadata"].get("chunk_type"),
                "is_solution": record["metadata"].get("is_solution"),
                "source_filename": record["metadata"].get("source_filename"),
                "chunk_id": record["metadata"].get("chunk_id"),
            }
            for record in records
        ],
    }
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))

    if args.expected_scenarios is not None and len(scenario_ids) != args.expected_scenarios:
        return 1
    if args.expected_chunks is not None and len(records) != args.expected_chunks:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
