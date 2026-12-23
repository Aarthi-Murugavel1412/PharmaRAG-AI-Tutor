"""Persistent global Practice/Exam mode using the existing Firestore catalog."""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone

from service.knowledge_catalog import LocalCatalog, local_catalog_path, local_records

MODES = ("PRACTICE", "EXAM")
DEFAULT_MODE = "PRACTICE"
EXAM_MESSAGE = (
    "The system is currently in Exam Mode. Chatbot assistance is temporarily unavailable."
)
SETTING_KIND = "settings"
SETTING_KEY = "mode"
CACHE_TTL_SECONDS = 1.0

_LOCK = threading.RLock()
_CACHE: dict[str, object] = {"loaded_at": 0.0, "record": None}
LOGGER = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_record(record: object) -> dict[str, object] | None:
    if not isinstance(record, dict) or record.get("mode") not in MODES:
        return None
    return {
        "id": SETTING_KEY,
        "mode": record["mode"],
        "updated_at": record.get("updated_at"),
    }


def _default_record() -> dict[str, object]:
    return {"id": SETTING_KEY, "mode": DEFAULT_MODE, "updated_at": None}


def _read_local() -> dict[str, object] | None:
    try:
        for record in local_records(SETTING_KIND):
            cleaned = _clean_record(record)
            if cleaned:
                return cleaned
    except Exception:
        return None
    return None


def _configured_catalog():
    try:
        from service.firebase_runtime import get_catalog

        return get_catalog()
    except Exception:
        return None


def _read_remote(catalog) -> dict[str, object] | None:
    if catalog is None:
        return None
    try:
        return _clean_record(catalog.get(SETTING_KIND, SETTING_KEY))
    except Exception:
        return None


def get_mode(*, force: bool = False) -> dict[str, object]:
    """Return the current persisted global mode without failing on cloud outages."""
    now = time.monotonic()
    with _LOCK:
        cached = _CACHE.get("record")
        if not force and cached and now - float(_CACHE["loaded_at"]) < CACHE_TTL_SECONDS:
            return dict(cached)  # type: ignore[arg-type]
        record = _read_local()
        if record is None:
            record = _read_remote(_configured_catalog()) or _default_record()
        _CACHE["record"] = record
        _CACHE["loaded_at"] = now
        return dict(record)


def mode_status(record: dict[str, object] | None = None) -> dict[str, object]:
    current = record or get_mode()
    return {
        "mode": current["mode"],
        "examMode": current["mode"] == "EXAM",
        "message": EXAM_MESSAGE if current["mode"] == "EXAM" else None,
        "updatedAt": current.get("updated_at"),
        "modes": list(MODES),
    }


def set_mode(value: object) -> dict[str, object]:
    """Persist the global mode to Firestore (with the local mirror as fallback)."""
    mode = str(value or "").strip().upper()
    if mode not in MODES:
        raise ValueError("Mode must be PRACTICE or EXAM.")
    record = {"id": SETTING_KEY, "mode": mode, "updated_at": _now()}
    storage = "local"
    catalog = _configured_catalog()
    if catalog is not None:
        try:
            catalog.put(SETTING_KIND, SETTING_KEY, record)
            storage = "firestore"
        except Exception as exc:
            LOGGER.warning("Firestore mode write failed; using local mirror (%s).", type(exc).__name__)
    if storage != "firestore":
        local = LocalCatalog(local_catalog_path())
        try:
            local.put(SETTING_KIND, SETTING_KEY, record)
        finally:
            local.close()
    with _LOCK:
        _CACHE["record"] = dict(record)
        _CACHE["loaded_at"] = time.monotonic()
    return {**mode_status(record), "storage": storage}


def exam_blocked() -> bool:
    return bool(mode_status().get("examMode"))
