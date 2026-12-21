"""Validate and register every JSON scenario in knowledge_base/scenarios."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from service.scenario_store import ScenarioValidationError, create_http_opener, validate_scenario  # noqa: E402

HTTP = create_http_opener()


def read_scenarios(directory: Path) -> list[tuple[Path, dict[str, object]]]:
    paths = sorted(path for path in directory.glob("*.json") if path.is_file())
    if not paths:
        raise FileNotFoundError(f"No scenario JSON files found in {directory}.")
    scenarios: list[tuple[Path, dict[str, object]]] = []
    seen_ids: set[str] = set()
    for path in paths:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not parse {path.name}: {exc}") from exc
        try:
            scenario = validate_scenario(payload)
        except ScenarioValidationError as exc:
            raise ValueError(f"Invalid scenario in {path.name}: {exc}") from exc
        scenario_id = str(scenario["id"])
        if scenario_id in seen_ids:
            raise ValueError(f"Duplicate scenario id {scenario_id!r} in {path.name}.")
        seen_ids.add(scenario_id)
        scenarios.append((path, scenario))
    return scenarios


def post_scenario(base_url: str, path: Path, scenario: dict[str, object]) -> dict[str, object]:
    payload = {**scenario, "source_filename": path.name}
    request = Request(
        f"{base_url.rstrip('/')}/api/rag/register-scenario",
        data=json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with HTTP.open(request, timeout=240) as response:
            result = json.load(response)
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"API rejected {path.name} ({exc.code}): {detail}") from exc
    except (OSError, URLError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not register {path.name}: {exc}") from exc
    if not isinstance(result, dict):
        raise ValueError(f"Unexpected API response for {path.name}.")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Register all scenario JSON files through the Task 4 API.")
    parser.add_argument(
        "--directory",
        type=Path,
        default=PROJECT_ROOT / "knowledge_base" / "scenarios",
    )
    parser.add_argument("--base-url", default=os.getenv("API_BASE_URL", "http://127.0.0.1:8000"))
    args = parser.parse_args()

    directory = args.directory if args.directory.is_absolute() else (PROJECT_ROOT / args.directory).resolve()
    try:
        scenarios = read_scenarios(directory)
        # Validate the full batch before making the first API call.
        results = [post_scenario(args.base_url, path, scenario) for path, scenario in scenarios]
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Scenario registration failed: {exc}", file=sys.stderr)
        return 1

    print(f"Scenario files validated: {len(scenarios)}")
    for result in results:
        print(
            f"{result.get('status')}: {result.get('scenarioId')} "
            f"({result.get('chunkCount')} chunks; {result.get('sourceFilename')})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
