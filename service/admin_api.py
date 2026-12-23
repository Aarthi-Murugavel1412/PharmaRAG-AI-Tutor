"""Authenticated admin routes over the existing workspace, catalog, and index."""

from __future__ import annotations

import hmac
import logging
import mimetypes
import os
import threading
from pathlib import Path

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from service.mode_store import mode_status, set_mode

LOGGER = logging.getLogger(__name__)
router = APIRouter(prefix="/api/admin")
_lock = threading.Lock()
_workspace = None


def fail(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})


def reset_workspace() -> None:
    """Drop the cached workspace and catalog. Tests and credential changes use this."""
    global _workspace
    with _lock:
        _workspace = None
        from service.firebase_runtime import reset_catalog

        reset_catalog()


def current_workspace():
    """Build one workspace strictly backed by Firestore, Cloudinary, and ChromaDB."""
    global _workspace
    with _lock:
        if _workspace is None:
            from service.admin_index import ChromaAdminIndex
            from service.admin_workspace import AdminWorkspace
            from service.firebase_runtime import get_catalog

            _workspace = AdminWorkspace(get_catalog(), ChromaAdminIndex())
        return _workspace


def auth_failure(request: Request) -> JSONResponse | None:
    expected = os.getenv("ADMIN_API_KEY", "").strip()
    provided = request.headers.get("x-admin-key", "").strip()
    if not expected:
        return fail(503, "ADMIN_NOT_CONFIGURED", "Set ADMIN_API_KEY before using admin operations.")
    if not provided or not hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8")):
        return fail(401, "UNAUTHORIZED", "Admin authentication failed.")
    return None


def guard(action):
    try:
        return action()
    except PermissionError as exc:
        return fail(403, "FORBIDDEN", str(exc))
    except KeyError:
        return fail(404, "NOT_FOUND", "Document was not found.")
    except (UnicodeDecodeError, ValueError) as exc:
        return fail(400, "VALIDATION_ERROR", str(exc))
    except (FileNotFoundError, OSError, RuntimeError) as exc:
        return fail(503, "SERVICE_UNAVAILABLE", str(exc))
    except Exception as exc:
        if type(exc).__module__.startswith("cloudinary.exceptions"):
            status_name = type(exc).__name__
            return fail(
                503,
                "CLOUDINARY_ERROR",
                f"Cloudinary request failed ({status_name}). Check CLOUDINARY_URL and network access.",
            )
        if type(exc).__module__.startswith("google.api_core.exceptions"):
            status_name = type(exc).__name__
            if status_name == "NotFound":
                if "bucket" in str(exc).lower():
                    return fail(
                        503,
                        "FIREBASE_STORAGE_UNAVAILABLE",
                        "Firebase Storage bucket does not exist. Enable Cloud Storage in Firebase Console "
                        "and check FIREBASE_STORAGE_BUCKET.",
                    )
                return fail(404, "NOT_FOUND", "Requested Firebase object was not found.")
            if status_name in ("PermissionDenied", "Forbidden", "Unauthenticated"):
                return fail(503, "FIREBASE_AUTH_ERROR", f"Firebase rejected the request ({status_name}).")
            if status_name in ("ServiceUnavailable", "DeadlineExceeded", "TooManyRequests"):
                return fail(503, "FIREBASE_UNAVAILABLE", f"Firebase is temporarily unavailable ({status_name}).")
        LOGGER.exception("Admin request failed")
        return fail(500, "ADMIN_ERROR", "The admin request failed.")


def _upload_only(workspace, document_id: str) -> dict:
    record = workspace.document(document_id)
    if record.get("origin") != "upload":
        raise PermissionError("Original prepacked knowledge cannot be changed from the admin API.")
    return record


@router.get("/health")
def admin_health(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied

    def read():
        overview = current_workspace().overview()
        services = overview.get("services") or {}
        if overview.get("storage_mode") == "cloudinary":
            storage_ready = (
                services.get("Firestore") == "Connected"
                and services.get("Cloudinary") == "Connected"
            )
        else:
            storage_ready = services.get("Firebase") == "Connected"
        ready = services.get("ChromaDB") == "Available" and storage_ready
        return {"status": "ok" if ready else "degraded", **overview}

    return guard(read)


@router.get("/documents")
def list_documents(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    return guard(lambda: current_workspace().documents())


@router.get("/scenarios")
def list_scenarios(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    return guard(lambda: [row for row in current_workspace().documents() if row.get("type") == "scenario"])


@router.get("/machines")
def list_machines(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    return guard(lambda: current_workspace().machines())


@router.get("/overview")
def overview(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    return guard(lambda: current_workspace().overview())


@router.get("/mode")
def read_mode(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    return guard(mode_status)


@router.post("/mode")
async def update_mode(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    try:
        payload = await request.json()
    except ValueError:
        return fail(400, "VALIDATION_ERROR", "Request body must be valid JSON.")
    if not isinstance(payload, dict):
        return fail(400, "VALIDATION_ERROR", "Mode details must be a JSON object.")
    return guard(lambda: set_mode(payload.get("mode")))


@router.get("/about")
def about(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied

    def read():
        workspace = current_workspace()
        catalog = workspace.catalog
        try:
            services = workspace.service_health(workspace.index.total_chunks())
        except Exception:
            services = workspace.service_health(None)
        from service.firebase_runtime import storage_mode

        mode = storage_mode(catalog)
        cloud_name = getattr(getattr(catalog, "storage", None), "cloud_name", None)
        firestore_client = getattr(catalog, "firestore", None)
        project_id = getattr(firestore_client, "project", None)
        if not project_id:
            project_id = os.getenv("FIREBASE_PROJECT_ID", "").strip() or None
        firestore_status = services.get("Firestore") or services.get("Firebase") or "Not configured"
        cloudinary_status = services.get("Cloudinary")
        if mode != "cloudinary":
            cloudinary_status = cloudinary_status or "Not configured"
        console_link = (
            f"https://console.firebase.google.com/project/{project_id}/firestore/data"
            if project_id else None
        )
        return {
            "storageMode": mode,
            "firestore": {
                "status": firestore_status,
                "connected": firestore_status == "Connected",
                "projectId": project_id,
                "collections": [
                    {
                        "name": "rag_documents",
                        "description": "Metadata for uploaded SOP and scenario files: filename, machine code, version, Cloudinary public_id and secure_url, storage path, and indexing status.",
                    },
                    {
                        "name": "rag_machines",
                        "description": "Custom machine registry entries: machine code, name, description, aliases, and active/inactive status.",
                    },
                    {
                        "name": "rag_settings",
                        "description": "Global tutor settings. Document 'mode' stores the Admin-selected Practice or Exam mode.",
                    },
                ],
                "consolePath": (
                    f"Firebase Console -> project {project_id} -> Firestore Database -> Data"
                    if project_id else "Firebase Console -> Firestore Database -> Data"
                ),
                "consoleLink": console_link,
            },
            "storage": {
                "status": cloudinary_status or "Not configured",
                "connected": cloudinary_status == "Connected",
                "provider": "Cloudinary",
                "cloudName": cloud_name,
                "resourceType": "raw",
                "prefix": "knowledge-base/",
                "folderStructure": [
                    "knowledge-base/machines/<machine-code>/<document-id>/v<version>-<unique-id>.<ext>",
                    "knowledge-base/scenarios/<document-id>/v<version>-<unique-id>.json",
                ],
                "explanation": "Original uploaded SOP, machine, and scenario files are stored as Cloudinary raw assets. Firestore stores their metadata, and prepacked knowledge_base files remain unchanged in the repository.",
                "consolePath": "Cloudinary Console -> Assets -> Raw -> knowledge-base/",
                "consoleLink": "https://console.cloudinary.com/",
            },
            "mode": mode_status(),
        }

    return guard(read)


@router.get("/storage/objects")
def list_storage_objects(request: Request, prefix: str = "knowledge-base/"):
    denied = auth_failure(request)
    if denied:
        return denied
    if ".." in prefix or prefix.startswith("/"):
        return fail(400, "VALIDATION_ERROR", "Invalid storage prefix.")
    return guard(lambda: {"prefix": prefix, "objects": current_workspace().catalog.list_blobs(prefix)})


@router.get("/index")
def inspect_index(
    request: Request,
    document_id: str = "",
    machine_code: str = "",
    limit: int = 200,
    include_text: bool = True,
    preview_chars: int = 240,
):
    denied = auth_failure(request)
    if denied:
        return denied

    def read():
        return current_workspace().index.inspect(
            document_id.strip() or None,
            machine_code.strip() or None,
            limit,
            include_text,
            preview_chars,
        )

    return guard(read)


@router.get("/documents/{document_id}/file")
def download_document(document_id: str, request: Request):
    denied = auth_failure(request)
    if denied:
        return denied

    def read():
        workspace = current_workspace()
        record = workspace.document(document_id)
        payload = workspace.read_document(document_id)
        filename = Path(str(record.get("filename") or "document")).name.replace('"', "")
        media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        return Response(
            content=payload,
            media_type=media_type,
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )

    return guard(read)


@router.post("/documents")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    machine_code: str | None = Form(None),
    document_id: str | None = Form(None),
):
    denied = auth_failure(request)
    if denied:
        return denied
    filename = Path(file.filename or "").name
    data = await file.read()
    replacement = (document_id or "").strip() or None

    def store():
        workspace = current_workspace()
        if replacement:
            _upload_only(workspace, replacement)
        record = workspace.stage(filename, data, (machine_code or "").strip() or None, replacement)
        return workspace.process(record["id"])

    result = guard(store)
    if isinstance(result, JSONResponse):
        return result
    return JSONResponse(status_code=201, content=result)


@router.post("/documents/{document_id}/reindex")
def reindex_document(document_id: str, request: Request):
    denied = auth_failure(request)
    if denied:
        return denied

    def reindex():
        workspace = current_workspace()
        _upload_only(workspace, document_id)
        return workspace.process(document_id)

    return guard(reindex)


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    return guard(lambda: current_workspace().delete_document(document_id))


@router.post("/machines")
async def save_machine(request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    try:
        payload = await request.json()
    except ValueError:
        return fail(400, "VALIDATION_ERROR", "Request body must be valid JSON.")
    if not isinstance(payload, dict):
        return fail(400, "VALIDATION_ERROR", "Machine details must be a JSON object.")

    def save():
        aliases = payload.get("aliases") or []
        if not isinstance(aliases, list):
            raise ValueError("aliases must be a list.")
        return current_workspace().save_machine(
            str(payload.get("code") or ""),
            str(payload.get("name") or ""),
            str(payload.get("description") or ""),
            [str(alias) for alias in aliases],
        )

    return guard(save)


@router.post("/machines/{machine_code}/deactivate")
def deactivate_machine(machine_code: str, request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    return guard(lambda: current_workspace().deactivate_machine(machine_code, confirmed=True))


@router.post("/machines/{machine_code}/activate")
def activate_machine(machine_code: str, request: Request):
    denied = auth_failure(request)
    if denied:
        return denied
    return guard(lambda: current_workspace().activate_machine(machine_code, confirmed=True))
