"""Document catalog storage. Cloud clients are supplied by the application."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")


def local_catalog_path() -> Path:
    path = Path(os.getenv("ADMIN_CATALOG_PATH", str(ROOT / "data" / "admin_catalog.sqlite3")))
    return path if path.is_absolute() else ROOT / path


def local_records(kind: str) -> list[dict]:
    """Read the local mirror without creating a database or contacting Firebase."""
    path = local_catalog_path()
    if not path.is_file():
        return []
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        rows = db.execute("SELECT value FROM catalog WHERE kind=? ORDER BY id", (kind,)).fetchall()
        return [json.loads(row[0]) for row in rows]
    finally:
        db.close()


class Catalog(Protocol):
    def get(self, kind: str, key: str) -> dict | None: ...
    def list(self, kind: str) -> list[dict]: ...
    def put(self, kind: str, key: str, value: dict) -> None: ...
    def put_blob(self, key: str, data: bytes, content_type: str) -> None: ...
    def get_blob(self, key: str) -> bytes: ...


class LocalCatalog:
    """Local metadata and versioned file bytes, independent of Chroma."""

    def __init__(self, path: str | Path):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.lock = threading.RLock()
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS catalog "
                            "(kind TEXT, id TEXT, value TEXT, PRIMARY KEY(kind,id))")
            self.db.execute("CREATE TABLE IF NOT EXISTS blobs "
                            "(id TEXT PRIMARY KEY, contents BLOB, content_type TEXT)")

    def get(self, kind: str, key: str) -> dict | None:
        with self.lock:
            row = self.db.execute("SELECT value FROM catalog WHERE kind=? AND id=?", (kind, key)).fetchone()
        return json.loads(row[0]) if row else None

    def list(self, kind: str) -> list[dict]:
        with self.lock:
            rows = self.db.execute("SELECT value FROM catalog WHERE kind=? ORDER BY id", (kind,)).fetchall()
        return [json.loads(row[0]) for row in rows]

    def put(self, kind: str, key: str, value: dict) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO catalog VALUES (?,?,?)", (kind, key, json.dumps(value)))

    def put_blob(self, key: str, data: bytes, content_type: str) -> None:
        with self.lock, self.db:
            self.db.execute("INSERT INTO blobs VALUES (?,?,?)", (key, data, content_type))

    def get_blob(self, key: str) -> bytes:
        with self.lock:
            row = self.db.execute("SELECT contents FROM blobs WHERE id=?", (key,)).fetchone()
        if not row:
            raise KeyError(key)
        return bytes(row[0])

    def close(self) -> None:
        with self.lock:
            self.db.close()


class FirebaseCatalog:
    """Firestore metadata and Storage objects using supplied, initialized clients."""

    def __init__(self, firestore_client, storage_bucket):
        self.firestore = firestore_client
        self.bucket = storage_bucket

    @classmethod
    def from_app(cls, app, bucket_name: str | None = None):
        """Build data clients from an application initialized by the host."""
        bucket_name = bucket_name or os.getenv("FIREBASE_STORAGE_BUCKET")
        if not bucket_name:
            raise ValueError("FIREBASE_STORAGE_BUCKET or bucket_name is required.")
        from firebase_admin import firestore, storage
        return cls(firestore.client(app=app), storage.bucket(name=bucket_name, app=app))

    def get(self, kind: str, key: str) -> dict | None:
        snapshot = self.firestore.collection("rag_" + kind).document(key).get()
        return snapshot.to_dict() if snapshot.exists else None

    def list(self, kind: str) -> list[dict]:
        return [doc.to_dict() for doc in self.firestore.collection("rag_" + kind).stream()]

    def put(self, kind: str, key: str, value: dict) -> None:
        self.firestore.collection("rag_" + kind).document(key).set(value)

    def put_blob(self, key: str, data: bytes, content_type: str) -> None:
        self.bucket.blob(key).upload_from_string(data, content_type=content_type)

    def get_blob(self, key: str) -> bytes:
        return self.bucket.blob(key).download_as_bytes()


class MirroredCatalog:
    """Read locally and retain a durable queue when a cloud write fails."""

    def __init__(self, local: LocalCatalog, remote: FirebaseCatalog):
        self.local = local
        self.remote = remote
        self.lock = threading.RLock()

    def get(self, kind: str, key: str) -> dict | None:
        return self.local.get(kind, key)

    def list(self, kind: str) -> list[dict]:
        return self.local.list(kind)

    def get_blob(self, key: str) -> bytes:
        return self.local.get_blob(key)

    def _queue(self, operation: dict) -> None:
        key = uuid.uuid4().hex
        self.local.put("sync_queue", key, {**operation, "id": key, "state": "pending",
                                          "queued_at": datetime.now(timezone.utc).isoformat()})

    def put(self, kind: str, key: str, value: dict) -> None:
        with self.lock:
            self.local.put(kind, key, value)
            try:
                self.remote.put(kind, key, value)
            except Exception:
                self._queue({"operation": "metadata", "kind": kind, "key": key, "value": value})
                raise

    def put_blob(self, key: str, data: bytes, content_type: str) -> None:
        with self.lock:
            self.local.put_blob(key, data, content_type)
            try:
                self.remote.put_blob(key, data, content_type)
            except Exception:
                self._queue({"operation": "blob", "key": key, "content_type": content_type})
                raise

    def retry_sync(self) -> int:
        """Replay queued writes in order. A failed write remains pending."""
        with self.lock:
            entries = sorted(self.local.list("sync_queue"), key=lambda r: r["queued_at"])
            completed = 0
            for entry in entries:
                if entry["state"] != "pending":
                    continue
                if entry["operation"] == "blob":
                    self.remote.put_blob(entry["key"], self.local.get_blob(entry["key"]), entry["content_type"])
                else:
                    # A later local update may already have reached the cloud.
                    # Replay the current value so an older retry cannot replace it.
                    value = self.local.get(entry["kind"], entry["key"])
                    if value is None:
                        raise KeyError(entry["key"])
                    self.remote.put(entry["kind"], entry["key"], value)
                self.local.put("sync_queue", entry["id"], {**entry, "state": "complete"})
                completed += 1
            return completed

    def hydrate(self) -> int:
        """Explicitly refresh the local mirror from cloud metadata and files."""
        with self.lock:
            if any(r["state"] == "pending" for r in self.local.list("sync_queue")):
                raise RuntimeError("Complete pending catalog writes before refreshing the mirror.")
            total = 0
            for kind in ("machines", "documents"):
                for record in self.remote.list(kind):
                    paths = list(record.get("previous_storage_paths", []))
                    if record.get("storage_path"):
                        paths.append(record["storage_path"])
                    for path in paths:
                        try:
                            self.local.get_blob(path)
                        except KeyError:
                            self.local.put_blob(path, self.remote.get_blob(path), "application/octet-stream")
                    self.local.put(kind, record["id"], record)
                    total += 1
            return total
