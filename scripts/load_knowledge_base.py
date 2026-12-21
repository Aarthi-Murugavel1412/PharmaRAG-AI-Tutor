"""Read-only knowledge-base inventory and metadata validation.

The full Markdown/JSON document bodies are read unchanged. This Task 2 loader
does not chunk, embed, index, or rewrite any supplied source document.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import sys
from collections import Counter
from collections.abc import Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from pypdf import PdfReader

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FRONTMATTER_RE = re.compile(
    r"\A(?:\ufeff)?---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)",
    re.DOTALL,
)
SCENARIO_REQUIRED_FIELDS = ("id", "machineCode", "title", "initialState", "ragGuidance")
SCREENSHOT_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}


def relative_name(path: Path) -> str:
    try:
        return path.resolve().relative_to(PROJECT_ROOT.resolve()).as_posix()
    except ValueError:
        return path.resolve().as_posix()


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_utf8(path: Path) -> tuple[str | None, bytes | None, str | None]:
    try:
        raw = path.read_bytes()
        return raw.decode("utf-8"), raw, None
    except (OSError, UnicodeDecodeError) as exc:
        return None, None, str(exc)


def parse_machine(path: Path) -> tuple[dict[str, Any], list[str]]:
    text, raw, read_error = read_utf8(path)
    record: dict[str, Any] = {
        "filename": relative_name(path),
        "loading_status": "failed",
        "machine_code": None,
        "scope": None,
        "aliases": [],
    }
    problems: list[str] = []
    if read_error or text is None or raw is None:
        problems.append(f"Could not read UTF-8 document: {read_error}")
        record["metadata_issues"] = problems
        return record, problems

    record.update(
        {
            "loading_status": "loaded",
            "content_sha256": digest(raw),
            "character_count": len(text),
            "content_preserved": True,
        }
    )
    match = FRONTMATTER_RE.match(text)
    if not match:
        problems.append("Missing or malformed YAML front matter delimiters.")
        metadata: Any = {}
    else:
        try:
            metadata = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            metadata = {}
            problems.append(f"Invalid YAML front matter: {exc}")

    if not isinstance(metadata, Mapping):
        if not problems:
            problems.append("YAML front matter must be a mapping.")
        metadata = {}

    for field in ("machine_code", "scope"):
        value = metadata.get(field)
        if not isinstance(value, str) or not value.strip():
            problems.append(f"Missing or invalid '{field}' metadata (expected non-empty text).")
        else:
            record[field] = value.strip()

    aliases = metadata.get("aliases")
    if not isinstance(aliases, list) or any(not isinstance(value, str) or not value.strip() for value in aliases):
        problems.append("Missing or invalid 'aliases' metadata (expected a list of non-empty text values).")
    else:
        record["aliases"] = [value.strip() for value in aliases]

    if problems:
        record["loading_status"] = "loaded_with_metadata_issues"
    record["metadata_issues"] = problems
    return record, problems


def load_general_documents(directory: Path, errors: list[dict[str, str]]) -> list[dict[str, Any]]:
    paths = sorted(directory.rglob("*.md")) if directory.is_dir() else []
    if not paths:
        errors.append({"filename": relative_name(directory), "issue": "No general Markdown document found."})
    documents: list[dict[str, Any]] = []
    for path in paths:
        text, raw, read_error = read_utf8(path)
        documents.append(
            {
                "filename": relative_name(path),
                "loading_status": "loaded" if text and raw is not None else "failed",
                "character_count": len(text) if text is not None else 0,
                "content_sha256": digest(raw) if raw is not None else None,
                "content_preserved": text is not None,
            }
        )
        if read_error:
            errors.append({"filename": relative_name(path), "issue": f"Could not read document: {read_error}"})
    return documents


def load_scenarios(directory: Path, errors: list[dict[str, str]]) -> list[dict[str, Any]]:
    paths = sorted(directory.rglob("*.json")) if directory.is_dir() else []
    if not paths:
        errors.append({"filename": relative_name(directory), "issue": "No scenario JSON file found."})
    records: list[dict[str, Any]] = []
    seen_ids: dict[str, str] = {}
    for path in paths:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            records.append(
                {
                    "filename": relative_name(path),
                    "loading_status": "failed",
                    "validation_issue": f"Could not read scenario JSON: {exc}",
                }
            )
            errors.append({"filename": relative_name(path), "issue": f"Could not read scenario JSON: {exc}"})
            continue
        record: dict[str, Any] = {
            "filename": relative_name(path),
            "loading_status": "parsed",
            "content_sha256": digest(raw),
            "character_count": len(raw.decode("utf-8", errors="replace")),
            "content_preserved": True,
        }
        try:
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("JSON root must be an object.")
            missing = [
                key
                for key in SCENARIO_REQUIRED_FIELDS
                if key not in payload
                or (key in {"id", "machineCode", "title"} and not isinstance(payload[key], str))
                or (key in {"initialState", "ragGuidance"} and not isinstance(payload[key], dict))
            ]
            if missing:
                raise ValueError(f"Missing or invalid scenario fields: {', '.join(missing)}")
            scenario_id = payload["id"].strip()
            machine_code = payload["machineCode"].strip()
            if not scenario_id or not machine_code or not payload["title"].strip():
                raise ValueError("Scenario id, machineCode, and title must be non-empty.")
            record.update(
                {
                    "scenario_id": scenario_id,
                    "machine_code": machine_code,
                    "title": payload["title"].strip(),
                }
            )
            prior = seen_ids.get(scenario_id.casefold())
            if prior:
                raise ValueError(f"Duplicate scenario id also found in {prior}.")
            seen_ids[scenario_id.casefold()] = relative_name(path)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            record["loading_status"] = "invalid"
            record["validation_issue"] = str(exc)
            errors.append({"filename": relative_name(path), "issue": str(exc)})
        records.append(record)
    return records


def inspect_pdfs(directory: Path, errors: list[dict[str, str]]) -> tuple[list[dict[str, Any]], int, int]:
    paths = sorted(directory.rglob("*.pdf")) if directory.is_dir() else []
    pdfs: list[dict[str, Any]] = []
    total_pages = 0
    total_text_pages = 0
    for path in paths:
        record: dict[str, Any] = {"filename": relative_name(path), "loading_status": "inspected"}
        try:
            reader = PdfReader(str(path), strict=False)
            text_pages = 0
            pages_without_text: list[int] = []
            image_only_pages: list[int] = []
            for page_number, page in enumerate(reader.pages, start=1):
                page_text = page.extract_text() or ""
                if page_text.strip():
                    text_pages += 1
                else:
                    pages_without_text.append(page_number)
                    try:
                        if len(page.images):
                            image_only_pages.append(page_number)
                    except Exception:
                        pass
            page_count = len(reader.pages)
            total_pages += page_count
            total_text_pages += text_pages
            record.update(
                {
                    "page_count": page_count,
                    "pages_with_extractable_text": text_pages,
                    "pages_without_extractable_text": pages_without_text,
                    "image_only_pages_without_text": image_only_pages,
                    "text_extraction_assessment": (
                        "text available on every page"
                        if text_pages == page_count
                        else "partial text; visually review image-only pages and OCR if their content is needed"
                    ),
                    "content_sha256": digest(path.read_bytes()),
                }
            )
        except Exception as exc:
            record["loading_status"] = "inspection_failed"
            record["inspection_issue"] = str(exc)
            errors.append({"filename": relative_name(path), "issue": f"PDF inspection failed: {exc}"})
        pdfs.append(record)
    return pdfs, total_pages, total_text_pages


def inspect_guide(directory: Path, errors: list[dict[str, str]]) -> tuple[list[dict[str, Any]], list[str]]:
    guides: list[dict[str, Any]] = []
    screenshots: list[str] = []
    if not directory.is_dir():
        return guides, screenshots
    for path in sorted(directory.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() in SCREENSHOT_EXTENSIONS:
            screenshots.append(relative_name(path))
        elif path.suffix.lower() == ".md":
            text, raw, read_error = read_utf8(path)
            guides.append(
                {
                    "filename": relative_name(path),
                    "loading_status": "inspected" if text is not None else "inspection_failed",
                    "character_count": len(text) if text is not None else 0,
                    "content_sha256": digest(raw) if raw is not None else None,
                }
            )
            if read_error:
                errors.append({"filename": relative_name(path), "issue": f"Guide could not be read: {read_error}"})
    return guides, screenshots


def build_inventory(kb_root: Path, guide_root: Path) -> tuple[dict[str, Any], list[str]]:
    errors: list[dict[str, str]] = []
    machine_dir = kb_root / "machines"
    machine_paths = sorted(machine_dir.rglob("*.md")) if machine_dir.is_dir() else []
    if not machine_paths:
        errors.append({"filename": relative_name(machine_dir), "issue": "No machine Markdown document found."})

    machines: list[dict[str, Any]] = []
    all_metadata_errors: list[dict[str, str]] = []
    for path in machine_paths:
        record, problems = parse_machine(path)
        machines.append(record)
        all_metadata_errors.extend(
            {"filename": relative_name(path), "issue": problem} for problem in problems
        )

    codes: dict[str, list[dict[str, Any]]] = {}
    for record in machines:
        code = record.get("machine_code")
        if code:
            codes.setdefault(code.casefold(), []).append(record)
    duplicate_codes = {key: records for key, records in codes.items() if len(records) > 1}
    for records in duplicate_codes.values():
        filenames = [record["filename"] for record in records]
        all_metadata_errors.append(
            {"filename": ", ".join(filenames), "issue": f"Duplicate machine code: {records[0]['machine_code']}"}
        )
        for record in records:
            record["loading_status"] = "loaded_with_duplicate_machine_code"

    general_documents = load_general_documents(kb_root / "general", errors)
    scenarios = load_scenarios(kb_root / "scenarios", errors)
    valid_codes = {record["machine_code"].casefold() for record in machines if record.get("machine_code")}
    for scenario in scenarios:
        code = scenario.get("machine_code")
        if scenario.get("loading_status") == "parsed" and code and code.casefold() not in valid_codes:
            issue = f"Scenario machineCode '{code}' has no matching machine document."
            scenario["loading_status"] = "invalid"
            scenario["validation_issue"] = issue
            errors.append({"filename": scenario["filename"], "issue": issue})

    pdfs, pdf_page_count, pdf_text_pages = inspect_pdfs(kb_root / "sample_SOPs", errors)
    guides, screenshots = inspect_guide(guide_root, errors)
    all_errors = errors + all_metadata_errors
    inventory = {
        "schema_version": 1,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "knowledge_base_root": relative_name(kb_root),
        "machine_documents": machines,
        "general_documents": general_documents,
        "scenario_files": scenarios,
        "supplemental_documents": {
            "pdf_sample_sops": pdfs,
            "guides": guides,
            "screenshots": {
                "count": len(screenshots),
                "filenames": screenshots,
                "text_extraction_assessment": "image content requires visual inspection or OCR; Markdown guide text does not extract screenshot labels",
            },
        },
        "metadata_issues": all_metadata_errors,
        "load_issues": errors,
        "summary_counts": {
            "machine_files_discovered": len(machines),
            "machine_files_loaded": sum(record["loading_status"].startswith("loaded") for record in machines),
            "machine_files_with_valid_metadata": sum(
                record["loading_status"] == "loaded" and not record.get("metadata_issues")
                for record in machines
            ),
            "duplicate_machine_codes": len(duplicate_codes),
            "general_documents_discovered": len(general_documents),
            "general_documents_loaded": sum(record["loading_status"] == "loaded" for record in general_documents),
            "scenario_files_discovered": len(scenarios),
            "scenario_files_parsed": sum(record["loading_status"] == "parsed" for record in scenarios),
            "sample_pdfs_discovered": len(pdfs),
            "sample_pdf_pages": pdf_page_count,
            "sample_pdf_pages_with_extractable_text": pdf_text_pages,
            "machine_qms_guides_discovered": len(guides),
            "guide_screenshots_discovered": len(screenshots),
            "load_or_metadata_issues": len(all_errors),
        },
    }
    return inventory, [f"{item['filename']}: {item['issue']}" for item in all_errors]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kb-dir", type=Path, default=PROJECT_ROOT / "knowledge_base")
    parser.add_argument("--guide-dir", type=Path, default=PROJECT_ROOT / "machine and qms guide")
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "data" / "knowledge_base_inventory.json",
    )
    args = parser.parse_args()

    logging.disable(logging.WARNING)
    kb_root = args.kb_dir.resolve()
    guide_root = args.guide_dir.resolve()
    output = args.output.resolve()
    inventory, issues = build_inventory(kb_root, guide_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(inventory, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    counts = inventory["summary_counts"]
    print(f"Inventory written: {relative_name(output)}")
    print(
        "Loaded: "
        f"{counts['machine_files_loaded']} machine Markdown files; "
        f"{counts['general_documents_loaded']} general documents; "
        f"{counts['scenario_files_parsed']} scenario JSON files."
    )
    print(
        "Supplemental inspection: "
        f"{counts['sample_pdfs_discovered']} PDFs / {counts['sample_pdf_pages_with_extractable_text']} of "
        f"{counts['sample_pdf_pages']} pages with extractable text; "
        f"{counts['guide_screenshots_discovered']} screenshots."
    )
    if issues:
        print("Issues:", file=sys.stderr)
        for issue in issues:
            print(f"- {issue}", file=sys.stderr)
        return 1
    print("Metadata and scenario validation: passed; source documents were not modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

