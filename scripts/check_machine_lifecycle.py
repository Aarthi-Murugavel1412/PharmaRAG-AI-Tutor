"""Exercise Task 8 with a temporary VM-TEST registration across an API restart."""

from __future__ import annotations

import argparse
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.check_tutor import call, fingerprint
from scripts.chunk_documents import load_settings
from scripts.search_knowledge_base import search
from service.machine_store import (
    _apply, _machine_ids, machine_registry_path, read_machine_registry,
    registered_machine_metadata, write_machine_registry,
)
from service.scenario_store import chroma_path, existing_collection

CODE = "VM-TEST"


def fixture(marker: str, limit: int, section: str) -> str:
    return f"""---
doc_type: machine
scope: machine_specific
machine_code: {CODE}
machine_name: Test Widget
aliases: [widget]
---
# Test Widget {marker}

## Operating Limits
The widget target limit is {limit} units.

## {section}
This is a temporary simulator training section.
"""


def assert_preserved(before: dict[str, str]) -> None:
    after = fingerprint(list(before))
    changed = [key for key, value in before.items() if after.get(key) != value]
    if changed:
        raise AssertionError(f"{len(changed)} original records changed or disappeared: {changed[:5]}")
    print(f"Preserved {len(before)} original records.", flush=True)


def exercise(base: str, state_path: Path) -> None:
    if state_path.exists():
        raise RuntimeError(f"Test state already exists at {state_path}; finish its cleanup first.")
    collection = existing_collection()
    if CODE in read_machine_registry()["machines"] or collection.get(
        where={"machine_code": CODE}, include=["metadatas"]
    )["ids"]:
        raise RuntimeError(f"{CODE} already exists. No test data was changed.")
    from service.tutor import machine_catalog
    if CODE in machine_catalog():
        raise RuntimeError(f"{CODE} is already in the source catalog.")
    state = {
        "marker": "task8-fixture-" + uuid.uuid4().hex,
        "before": fingerprint(), "hadRegistry": machine_registry_path().exists(),
    }
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    marker = state["marker"]

    for invalid in ("# no YAML", fixture(marker, 17, "Old Section").replace("scope: machine_specific", "scope: [")):
        status, result = call(base, "/api/rag/register-machine", {"machineCode": CODE, "markdown": invalid})
        if status != 400 or result.get("error", {}).get("code") != "VALIDATION_ERROR":
            raise AssertionError("Invalid Markdown was not rejected.")
    print("Invalid metadata and Markdown rejected.", flush=True)

    first = fixture(marker, 17, "Old Section")
    status, result = call(base, "/api/rag/register-machine", {"machineCode": CODE, "markdown": first})
    if status != 200 or result["chunks"] != 2:
        raise AssertionError(f"Registration failed: {status} {result}")
    old_ids = _machine_ids(collection, CODE)
    status, duplicate = call(base, "/api/rag/register-machine", {"machineCode": CODE, "markdown": first})
    if status != 200 or _machine_ids(collection, CODE) != old_ids or not duplicate["replaced"]:
        raise AssertionError("Duplicate registration changed the chunk IDs.")
    print("New machine and repeat registration passed.", flush=True)

    updated = fixture(marker, 42, "New Section")
    status, result = call(base, "/api/rag/register-machine", {"machineCode": CODE, "markdown": updated})
    if status != 200 or result["removedChunks"] < 1:
        raise AssertionError(f"Update failed: {status} {result}")
    new_ids = _machine_ids(collection, CODE)
    if len(new_ids) != 2 or old_ids == new_ids:
        raise AssertionError("Obsolete chunks were not replaced.")
    settings = load_settings()
    matches = search(
        "widget target operating limit", CODE, 2, str(chroma_path()),
        settings["ollama_base_url"], settings["embed_model"],
    )
    if not any("42 units" in row["text"] for row in matches) or any("17 units" in row["text"] for row in matches):
        raise AssertionError("Search did not return only the updated target.")
    status, rebuilt = call(base, "/api/rag/reindex", {})
    if status != 200 or rebuilt["status"] != "ok" or _machine_ids(collection, CODE) != new_ids:
        raise AssertionError(f"Reindex failed: {status} {rebuilt}")
    print(f"Update, search and reindex passed. {rebuilt['chunks']} managed chunks.", flush=True)
    assert_preserved(state["before"])


def verify(base: str, state_path: Path, check_chat: bool = False) -> None:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    status, options = call(base, "/api/tutor/options")
    if status != 200 or not any(m["code"] == CODE for m in options["machines"]):
        raise AssertionError("The registered machine is missing from the restarted service.")
    from service.tutor import machine_catalog, route_machine
    machine, _ = route_machine("What is the widget target limit?", "VM-DISP", machine_catalog())
    if machine.code != CODE:
        raise AssertionError("The registered alias did not route after restart.")
    settings = load_settings()
    matches = search(
        "widget target operating limit", CODE, 2, str(chroma_path()),
        settings["ollama_base_url"], settings["embed_model"],
    )
    if not any("42 units" in row["text"] for row in matches) or any("17 units" in row["text"] for row in matches):
        raise AssertionError("The restarted index did not return the updated SOP.")
    print("Restart, alias routing and updated search passed.", flush=True)
    if check_chat:
        status, answer = call(base, "/api/chat", {
            "question": "What is the widget target limit?", "activeMachine": "VM-DISP", "mode": "PRACTICE",
        })
        if status != 200 or answer.get("machineUsed") != CODE or "42" not in answer.get("answer", ""):
            raise AssertionError(f"Restarted tutor did not answer from the updated machine: {status} {answer}")
        print("Restarted tutor chat passed.", flush=True)
    assert_preserved(state["before"])


def cleanup(state_path: Path) -> None:
    if not state_path.exists():
        return
    state = json.loads(state_path.read_text(encoding="utf-8"))
    registry = read_machine_registry()
    entry = registry["machines"].get(CODE)
    if entry:
        if state["marker"] not in entry["markdown"]:
            raise RuntimeError("The current VM-TEST registration is not this test fixture.")
        collection = existing_collection()
        updated = {**registry, "machines": {k: v for k, v in registry["machines"].items() if k != CODE}}
        def save():
            if not state["hadRegistry"] and not updated["machines"]:
                machine_registry_path().unlink(missing_ok=True)
            else:
                write_machine_registry(updated)
        _apply(collection, [], [], _machine_ids(collection, CODE), save)
    assert_preserved(state["before"])
    state_path.unlink()
    print("Temporary VM-TEST removed.", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("exercise", "verify", "cleanup"))
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--state", type=Path, default=ROOT / "data" / "task8_test_state.json")
    parser.add_argument("--chat", action="store_true", help="Also generate a model answer during verification.")
    args = parser.parse_args()
    if args.phase == "exercise":
        exercise(args.base_url, args.state)
    elif args.phase == "verify":
        verify(args.base_url, args.state, args.chat)
    else:
        cleanup(args.state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
