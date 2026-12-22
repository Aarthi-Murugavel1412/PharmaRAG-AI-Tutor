"""Live verification of the Admin Dashboard APIs and Learner Chatbot.

Requires FastAPI running at --base-url and real credentials in .env. Uploads
temporary Markdown, PDF, and scenario files through the admin HTTP API, checks
Cloudinary, Firestore, and ChromaDB, queries the learner tutor, tests admin
machine/document operations, then removes only its temporary records and
asserts that every pre-existing ChromaDB record is unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

from service.firebase_runtime import get_catalog  # noqa: E402
from service.scenario_store import existing_collection  # noqa: E402

EMBED_DIMENSIONS = 768


def step(ok: bool, message: str) -> None:
    if not ok:
        raise AssertionError(message)
    print(f"[PASS] {message}")


def snapshot_collection() -> dict[str, dict]:
    collection = existing_collection()
    result = collection.get(include=["metadatas", "documents", "embeddings"])
    snapshot: dict[str, dict] = {}
    for index, chunk_id in enumerate(result["ids"]):
        embedding = result["embeddings"][index]
        if hasattr(embedding, "tobytes"):
            vector_hash = hashlib.sha256(embedding.tobytes()).hexdigest()
        else:
            vector_hash = hashlib.sha256(json.dumps([float(x) for x in embedding]).encode()).hexdigest()
        snapshot[chunk_id] = {
            "metadata": result["metadatas"][index] or {},
            "text_sha256": hashlib.sha256((result["documents"][index] or "").encode("utf-8")).hexdigest(),
            "vector_sha256": vector_hash,
        }
    return snapshot


def snapshot_subprocess() -> dict[str, dict]:
    completed = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--snapshot"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        timeout=180,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            "ChromaDB snapshot subprocess failed: " + (completed.stderr or completed.stdout).strip()[-800:]
        )
    for line in reversed(completed.stdout.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            return json.loads(line)
    raise RuntimeError("ChromaDB snapshot subprocess returned no JSON")


def make_pdf_bytes(lines: list[str]) -> bytes:
    backslash = chr(92)

    def escape(text: str) -> str:
        return text.replace(backslash, backslash + backslash).replace("(", backslash + "(").replace(")", backslash + ")")

    content_lines = ["BT", "/F1 12 Tf", "50 760 Td"]
    for index, line in enumerate(lines):
        if index:
            content_lines.append("0 -20 Td")
        content_lines.append(f"({escape(line)}) Tj")
    content_lines.append("ET")
    stream = "\n".join(content_lines).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def md_document(code: str, value: int) -> bytes:
    return f"""---
doc_type: machine
scope: machine_specific
machine_code: {code}
machine_name: Live Verification Mixer
aliases: [live verification mixer, {code.lower()}]
---
# Live Verification Mixer

## Critical Process Parameters & Operating Limits
- Mixing speed limit: {value} RPM

## Pre-Start Checks
Verify the impeller guard is locked before pressing Start.

## Cleaning
Clean the bowl with purified water.
""".encode("utf-8")


def scenario_document(scenario_id: str, code: str) -> bytes:
    payload = {
        "id": scenario_id,
        "machineCode": code,
        "title": "Live Verification Scenario",
        "description": "Temporary scenario used by the live admin verification.",
        "learningObjective": "Recognize a low airflow fault.",
        "initialState": {"temperature": 30},
        "faultCondition": "Heater airflow is below target.",
        "targetParameter": "Temperature should be below 50 degrees Celsius.",
        "ragGuidance": {
            "socraticHints": ["What does the heater airflow reading show?"],
            "expectedDecision": "Pause the batch and inspect airflow.",
            "scientificRationale": "Low airflow can cause uneven heating.",
        },
    }
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def main() -> int:
    if "--snapshot" in sys.argv:
        print(json.dumps(snapshot_collection()))
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")
    admin_key = os.getenv("ADMIN_API_KEY", "").strip()
    step(bool(admin_key), "ADMIN_API_KEY loaded from .env")

    session = requests.Session()
    session.trust_env = False
    sys.stdout.reconfigure(encoding="utf-8")
    session.headers.update({"X-Admin-Key": admin_key})
    clean_session = requests.Session()
    clean_session.trust_env = False

    catalog = get_catalog()
    created_document_ids: list[str] = []
    created_machine_codes: list[str] = []
    before_snapshot = snapshot_subprocess()
    before_total = len(before_snapshot)
    print(f"Existing ChromaDB records before verification: {before_total}")

    created_scenario_doc_id = None

    def admin_get(path: str, **kwargs):
        response = session.get(base_url + path, timeout=kwargs.pop("timeout", 120), **kwargs)
        return response

    def admin_post(path: str, **kwargs):
        response = session.post(base_url + path, timeout=kwargs.pop("timeout", 240), **kwargs)
        return response

    def index_view(query: str = "") -> dict:
        response = admin_get("/api/admin/index?limit=1000" + query)
        step(response.status_code == 200, f"GET /api/admin/index{query} (HTTP {response.status_code})")
        return response.json()

    def save_machine(code: str, name: str, aliases: list[str]) -> dict:
        response = admin_post(
            "/api/admin/machines",
            json={"code": code, "name": name, "description": "Temporary live verification machine",
                  "aliases": aliases},
        )
        step(response.status_code == 200, f"Create/update admin machine {code} (HTTP {response.status_code})")
        created_machine_codes.append(code)
        return response.json()

    def upload(filename: str, data: bytes, content_type: str, machine_code: str | None = None,
               document_id: str | None = None):
        form: dict[str, str] = {}
        if machine_code:
            form["machine_code"] = machine_code
        if document_id:
            form["document_id"] = document_id
        return admin_post(
            "/api/admin/documents",
            files={"file": (filename, data, content_type)},
            data=form,
        )

    def verify_chroma_document(doc_id: str, expected_chunks: int, code: str, filename: str,
                               version: int, expected_text: str) -> list[str]:
        view = index_view(f"&document_id={doc_id}&preview_chars=4000")
        chunks = view["chunks"]
        step(len(chunks) == expected_chunks,
             f"ChromaDB has {expected_chunks} chunk(s) for {filename} (found {len(chunks)})")
        ids = [item["chunkId"] for item in chunks]
        step(bool(ids), f"ChromaDB chunk IDs returned for {filename}")
        for item in chunks:
            chunk_id = item["chunkId"]
            metadata = item["metadata"]
            step(metadata.get("machine_code") == code, f"Chunk {chunk_id[:28]}… machine_code metadata is {code}")
            step(metadata.get("admin_document_id") == doc_id, f"Chunk {chunk_id[:28]}… links to document ID")
            step(metadata.get("document_version") == version,
                 f"Chunk {chunk_id[:28]}… has document_version {version}")
            step(item.get("embeddingDimension") == EMBED_DIMENSIONS,
                 f"Chunk {chunk_id[:28]}… has {item.get('embeddingDimension')}-dimension embedding")
        combined = "\n".join(item.get("textPreview", "") for item in chunks)
        step(expected_text in combined, f"Extracted text contains {expected_text!r} for {filename}")
        return ids

    def scenario_chunks(code: str, scenario_id: str) -> list[dict]:
        view = index_view(f"&machine_code={code}&include_text=false")
        return [
            item for item in view["chunks"]
            if item["metadata"].get("record_type") == "scenario_chunk"
            and item["metadata"].get("scenario_id") == scenario_id
        ]

    def ask(machine: str, question: str) -> dict:
        response = clean_session.post(
            base_url + "/api/chat",
            json={"question": question, "activeMachine": machine, "mode": "PRACTICE"},
            timeout=300,
        )
        step(response.status_code == 200, f"POST /api/chat HTTP {response.status_code} for {machine}")
        return response.json()

    try:
        health = clean_session.get(base_url + "/health", timeout=30)
        step(health.status_code == 200 and health.json() == {"status": "ok"}, "GET /health returns ok")
        ollama_health = clean_session.get(base_url + "/health/ollama", timeout=30)
        step(ollama_health.status_code == 200 and ollama_health.json().get("status") == "ok",
             "GET /health/ollama reports configured models ready")

        denied = clean_session.get(base_url + "/api/admin/overview", timeout=30)
        step(denied.status_code == 401 and denied.json().get("error", {}).get("code") == "UNAUTHORIZED",
             "Admin API rejects a missing key with 401")
        wrong = requests.get(base_url + "/api/admin/overview", headers={"X-Admin-Key": "wrong-key"},
                             timeout=30)
        step(wrong.status_code == 401, "Admin API rejects a wrong key with 401")

        admin_health = admin_get("/api/admin/health")
        step(admin_health.status_code == 200, f"GET /api/admin/health HTTP {admin_health.status_code}")
        health_body = admin_health.json()
        step(health_body.get("storage_mode") == "cloudinary", "Admin health reports Cloudinary storage mode")
        step(health_body.get("services", {}).get("Firestore") == "Connected",
             "Admin health reports Firestore Connected")
        step(health_body.get("services", {}).get("Cloudinary") == "Connected",
             "Admin health reports Cloudinary Connected")
        step(health_body.get("services", {}).get("ChromaDB") == "Available",
             "Admin health reports ChromaDB Available")
        step(health_body.get("status") == "ok", "Admin health status is ok")

        overview = admin_get("/api/admin/overview")
        step(overview.status_code == 200, "GET /api/admin/overview")
        overview_body = overview.json()
        step(overview_body.get("storage_mode") == "cloudinary", "Overview storage mode is cloudinary")
        step(overview_body.get("indexed_chunks", 0) >= 56, "Overview reports indexed chunks")

        documents_response = admin_get("/api/admin/documents")
        step(documents_response.status_code == 200, "GET /api/admin/documents")
        documents_body = documents_response.json()
        step(any(row.get("origin") == "source" for row in documents_body),
             "Prepacked source documents are listed and preserved")
        source_record = next(row for row in documents_body if row.get("origin") == "source")
        forbidden = session.delete(base_url + f"/api/admin/documents/{source_record['id']}", timeout=60)
        step(forbidden.status_code == 403, "Prepacked knowledge cannot be deleted (HTTP 403)")
        missing = admin_get("/api/admin/documents/does-not-exist/file")
        step(missing.status_code == 404, "Unknown document file returns 404")

        machines_response = admin_get("/api/admin/machines")
        step(machines_response.status_code == 200 and len(machines_response.json()) >= 9,
             "GET /api/admin/machines lists machines")
        scenarios_response = admin_get("/api/admin/scenarios")
        step(scenarios_response.status_code == 200, "GET /api/admin/scenarios")

        storage_response = admin_get("/api/admin/storage/objects")
        step(storage_response.status_code == 200 and "objects" in storage_response.json(),
             "GET /api/admin/storage/objects")
        index_body = index_view("&include_text=false")
        step(index_body.get("totalRecords", 0) >= before_total,
             "GET /api/admin/index reports ChromaDB collection metadata")
        step(index_body.get("collection") == "pharma_sop", "ChromaDB collection is pharma_sop")

        token = uuid.uuid4().hex[:6].upper()
        md_code = f"VM-VRF{token}"
        pdf_code = f"VM-VRFP{token}"

        save_machine(md_code, "Live Verification Mixer", ["live verification mixer", md_code.lower()])
        save_machine(pdf_code, "Live Verification Tablet Press", ["live verification press", pdf_code.lower()])
        listed_machines = {row["code"]: row for row in admin_get("/api/admin/machines").json()}
        step(listed_machines.get(md_code, {}).get("status") == "active", "New admin machine is active")
        deactivated = admin_post(f"/api/admin/machines/{md_code}/deactivate")
        step(deactivated.status_code == 200 and deactivated.json().get("status") == "inactive",
             "Admin deactivate machine")
        options = clean_session.get(base_url + "/api/tutor/options", timeout=30).json()
        step(md_code not in {m["code"] for m in options["machines"]},
             "Deactivated machine is hidden from tutor options")
        activated = admin_post(f"/api/admin/machines/{md_code}/activate")
        step(activated.status_code == 200 and activated.json().get("status") == "active",
             "Admin reactivate machine")
        options = clean_session.get(base_url + "/api/tutor/options", timeout=30).json()
        step(md_code in {m["code"] for m in options["machines"]},
             "Reactivated machine appears in tutor options")

        md_bytes = md_document(md_code, 1480)
        md_name = f"live_verify_{md_code}.md"
        response = upload(md_name, md_bytes, "text/markdown", machine_code=md_code)
        step(response.status_code == 201, f"Upload Markdown via admin API (HTTP {response.status_code})")
        md_record = response.json()
        md_id = md_record["id"]
        created_document_ids.append(md_id)
        step(md_record.get("filename") == md_name, "Markdown upload response has filename")
        step(str(md_record.get("secure_url", "")).startswith("https://res.cloudinary.com/"),
             "Markdown upload response has Cloudinary secure_url")
        step(md_record.get("index_status") == "indexed" and md_record.get("chunk_count", 0) >= 1,
             f"Markdown indexed with {md_record.get('chunk_count')} chunk(s)")
        step(md_record.get("version") == 1, "Markdown upload is version 1")
        md_public_id = md_record["public_id"]
        md_secure_url = md_record["secure_url"]

        download = admin_get(f"/api/admin/documents/{md_id}/file")
        step(download.status_code == 200 and download.content == md_bytes,
             "Admin document download returns original Markdown bytes")

        step(catalog.storage.ping(), "Cloudinary Admin API ping succeeds")
        cloud_bytes = catalog.storage.download(md_secure_url)
        step(cloud_bytes == md_bytes, "Cloudinary secure_url downloads the original Markdown bytes")
        cloud_assets = catalog.storage.list("knowledge-base/")
        step(any(item.get("name") == md_public_id for item in cloud_assets),
             "Cloudinary raw asset list contains the uploaded Markdown")

        firestore_doc = catalog.get("documents", md_id)
        step(firestore_doc is not None, "Firestore rag_documents contains uploaded Markdown record")
        step(firestore_doc.get("filename") == md_name, "Firestore record stores the file name")
        step(firestore_doc.get("secure_url") == md_secure_url, "Firestore record stores the secure_url")
        step(firestore_doc.get("public_id") == md_public_id, "Firestore record stores the Cloudinary public_id")
        raw_snapshot = catalog.firestore.collection("rag_documents").document(md_id).get()
        step(raw_snapshot.exists and raw_snapshot.to_dict().get("secure_url") == md_secure_url,
             "Raw Firestore document read confirms filename/secure_url persistence")

        verify_chroma_document(md_id, md_record["chunk_count"], md_code, md_name, 1, "1480 RPM")
        managed_counts = index_view("&include_text=false")["chunkCountsBySource"]
        step(any(key.endswith(md_name) and count == md_record["chunk_count"]
                 for key, count in managed_counts.items()),
             "Admin index counts include the uploaded Markdown chunks")

        reply = ask(md_code, "What is the mixing speed limit?")
        answer = reply.get("answer", "")
        step("1480" in answer and not reply.get("insufficientInformation"),
             f"Learner chatbot answers from uploaded Markdown: {answer!r}")
        step(any((source.get("sourceFilename") or "").endswith(md_name) for source in reply.get("sources", [])),
             "Learner chatbot cites the uploaded Markdown source")

        updated_md = md_document(md_code, 1520)
        response = upload(md_name, updated_md, "text/markdown", machine_code=md_code, document_id=md_id)
        step(response.status_code == 201, f"Replace Markdown with v2 (HTTP {response.status_code})")
        md_v2 = response.json()
        step(md_v2.get("version") == 2 and md_v2.get("indexed_version") == 2,
             "Replacement creates version 2 and indexes it")
        step(md_v2.get("secure_url") != md_secure_url, "Replacement gets a new Cloudinary secure_url")
        firestore_v2 = catalog.get("documents", md_id)
        step(firestore_v2.get("version") == 2 and len(firestore_v2.get("previous_storage_paths", [])) >= 1,
             "Firestore keeps v2 metadata and previous storage path")
        step(catalog.storage.download(md_v2["secure_url"]) == updated_md,
             "Cloudinary v2 secure_url downloads updated bytes")
        verify_chroma_document(md_id, md_v2["chunk_count"], md_code, md_name, 2, "1520 RPM")

        reindex = admin_post(f"/api/admin/documents/{md_id}/reindex")
        step(reindex.status_code == 200 and reindex.json().get("index_status") == "indexed",
             "Admin reindex endpoint succeeds")
        step(reindex.json().get("indexed_version") == 2, "Reindex preserves indexed version 2")
        reply_v2 = ask(md_code, "What is the mixing speed limit?")
        step("1520" in reply_v2.get("answer", "") and "1480" not in reply_v2.get("answer", ""),
             f"Learner chatbot uses updated document: {reply_v2.get('answer')!r}")

        pdf_lines = [
            "Live Verification Tablet Press",
            "Critical Process Parameters and Operating Limits",
            "Compression force limit is 36 kilonewtons.",
            "Turret speed range is 21 to 54 RPM.",
            "Pre-Start Checks",
            "Verify the punch guard is locked and the hopper is clean.",
        ]
        pdf_bytes = make_pdf_bytes(pdf_lines)
        pdf_name = f"live_verify_{pdf_code}.pdf"
        response = upload(pdf_name, pdf_bytes, "application/pdf", machine_code=pdf_code)
        step(response.status_code == 201, f"Upload PDF via admin API (HTTP {response.status_code})")
        pdf_record = response.json()
        pdf_id = pdf_record["id"]
        created_document_ids.append(pdf_id)
        step(pdf_record.get("filename") == pdf_name, "PDF upload response has filename")
        step(str(pdf_record.get("secure_url", "")).startswith("https://res.cloudinary.com/"),
             "PDF upload response has Cloudinary secure_url")
        step(pdf_record.get("index_status") == "indexed" and pdf_record.get("chunk_count", 0) >= 1,
             f"PDF indexed with {pdf_record.get('chunk_count')} chunk(s)")
        step(catalog.storage.download(pdf_record["secure_url"]) == pdf_bytes,
             "Cloudinary secure_url downloads the original PDF bytes")
        firestore_pdf = catalog.get("documents", pdf_id)
        step(firestore_pdf.get("filename") == pdf_name and firestore_pdf.get("secure_url") == pdf_record["secure_url"],
             "Firestore stores PDF file name and secure_url")
        verify_chroma_document(pdf_id, pdf_record["chunk_count"], pdf_code, pdf_name, 1, "36 kilonewtons")
        pdf_reply = ask(pdf_code, "For the Live Verification Tablet Press, what is the compression force limit?")
        pdf_answer = pdf_reply.get("answer", "")
        step("36" in pdf_answer and not pdf_reply.get("insufficientInformation"),
             f"Learner chatbot answers from extracted PDF text: {pdf_answer!r}")
        step(any((source.get("sourceFilename") or "").endswith(pdf_name)
                 for source in pdf_reply.get("sources", [])),
             "Learner chatbot cites the uploaded PDF source")

        scenario_id = f"live-verify-{uuid.uuid4().hex[:8]}"
        scenario_name = f"scenario_{scenario_id}.json"
        response = upload(scenario_name, scenario_document(scenario_id, md_code), "application/json")
        step(response.status_code == 201, f"Upload scenario JSON via admin API (HTTP {response.status_code})")
        scenario_record = response.json()
        created_scenario_doc_id = scenario_record["id"]
        created_document_ids.append(created_scenario_doc_id)
        step(scenario_record.get("type") == "scenario" and scenario_record.get("chunk_count") == 2,
             "Scenario upload indexes two chunks")
        step(any(row.get("scenario_id") == scenario_id for row in admin_get("/api/admin/scenarios").json()),
             "Uploaded scenario appears in admin scenarios")
        options = clean_session.get(base_url + "/api/tutor/options", timeout=30).json()
        step(scenario_id in {item["id"] for item in options.get("scenarios", [])},
             "Uploaded scenario appears in tutor options")
        chunks = scenario_chunks(md_code, scenario_id)
        step(len(chunks) == 2, "ChromaDB contains two scenario chunks")
        step(all(item.get("embeddingDimension") == EMBED_DIMENSIONS for item in chunks),
             "Scenario chunks have 768-dimension embeddings")
        deleted_scenario = session.delete(
            base_url + f"/api/admin/documents/{created_scenario_doc_id}", timeout=120
        )
        step(deleted_scenario.status_code == 200, "Delete uploaded scenario through admin API")
        step(catalog.get("documents", created_scenario_doc_id) is None,
             "Deleted scenario metadata removed from Firestore")
        step(not scenario_chunks(md_code, scenario_id), "Deleted scenario chunks removed from ChromaDB")
        step(not any(item.get("name", "").find(created_scenario_doc_id) >= 0
                     for item in catalog.storage.list("knowledge-base/")),
             "Deleted scenario file removed from Cloudinary")
        created_document_ids.remove(created_scenario_doc_id)
        created_scenario_doc_id = None

        for doc_id, filename, code in ((md_id, md_name, md_code), (pdf_id, pdf_name, pdf_code)):
            deleted = session.delete(base_url + f"/api/admin/documents/{doc_id}", timeout=120)
            step(deleted.status_code == 200 and deleted.json().get("status") == "deleted",
                 f"Delete uploaded document {filename} through admin API")
            created_document_ids.remove(doc_id)
            step(catalog.get("documents", doc_id) is None, f"Firestore record removed for {filename}")
            step(index_view(f"&document_id={doc_id}&include_text=false")["returnedChunks"] == 0,
                 f"ChromaDB chunks removed for {filename}")
            step(not any(doc_id in (item.get("name") or "")
                         for item in catalog.storage.list("knowledge-base/")),
                 f"Cloudinary raw asset(s) removed for {filename}")

        for code in (md_code, pdf_code):
            catalog.delete("machines", code)
        remaining_machines = {row["code"] for row in admin_get("/api/admin/machines").json()}
        step(md_code not in remaining_machines and pdf_code not in remaining_machines,
             "Temporary verification machines cleaned up")

        after_snapshot = snapshot_subprocess()
        missing = sorted(set(before_snapshot) - set(after_snapshot))
        changed = sorted(key for key in before_snapshot
                         if key in after_snapshot and before_snapshot[key] != after_snapshot[key])
        extra = sorted(set(after_snapshot) - set(before_snapshot))
        step(not missing, f"No pre-existing ChromaDB records were removed (missing={missing})")
        step(not changed, f"No pre-existing ChromaDB records were modified (changed={changed})")
        step(not extra, f"No temporary ChromaDB records were left behind (extra={extra})")
        step(len(after_snapshot) == before_total,
             f"ChromaDB record count restored to {before_total}")

        print(json.dumps({
            "status": "passed",
            "existingChromaRecordsPreserved": before_total,
            "verified": [
                "admin auth and health",
                "admin machine create/deactivate/activate",
                "Markdown upload through admin API",
                "PDF upload through admin API",
                "scenario upload and delete through admin API",
                "Cloudinary raw upload/download/list/delete",
                "Firestore filename and secure_url persistence",
                "ChromaDB extraction, chunking, embeddings, metadata, and cleanup",
                "Learner chatbot answers from uploaded Markdown and PDF",
                "ChromaDB pre-existing records unchanged",
            ],
        }, indent=2))
        return 0
    except Exception as exc:
        print(f"[FAIL] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        for doc_id in list(created_document_ids):
            try:
                session.delete(base_url + f"/api/admin/documents/{doc_id}", timeout=120)
            except Exception:
                pass
        for code in list(created_machine_codes):
            try:
                catalog.delete("machines", code)
            except Exception:
                pass


if __name__ == "__main__":
    raise SystemExit(main())
