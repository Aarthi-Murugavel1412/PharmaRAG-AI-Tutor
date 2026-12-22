"""Initialize Firestore + Cloudinary storage for admin documents.

Firebase Authentication and Firestore use GOOGLE_APPLICATION_CREDENTIALS.
Raw SOP/scenario file bytes are stored in Cloudinary using CLOUDINARY_URL.
No credentials are embedded in source code, and no silent local fallback is used.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

from service.tls_trust import configure_tls_trust

configure_tls_trust()

from service.cloudinary_storage import CloudinaryBlobStore
from service.knowledge_catalog import (
    ROOT,
    Catalog,
    FirebaseCatalog,
    FirestoreCloudinaryCatalog,
    LocalCatalog,
    local_catalog_path,
)

_lock = threading.RLock()
_catalog: Catalog | None = None


def _credential_path() -> Path | None:
    raw = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "").strip()
    if not raw:
        return None
    path = Path(raw)
    if not path.is_absolute():
        path = ROOT / path
    return path


def _init_firebase_app():
    path = _credential_path()
    if path is None:
        raise RuntimeError(
            "Firebase credentials are not configured. Set GOOGLE_APPLICATION_CREDENTIALS in .env."
        )
    if not path.is_file():
        raise FileNotFoundError(f"Firebase credential file was not found at {path}.")
    import firebase_admin
    from firebase_admin import credentials

    project = os.getenv("FIREBASE_PROJECT_ID", "").strip()
    options = {"projectId": project} if project else {}
    with _lock:
        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(str(path)), options)
        return firebase_admin.get_app()


def build_catalog() -> FirestoreCloudinaryCatalog | None:
    """Return the Firestore + Cloudinary catalog, or None when credentials are unset."""
    if not _credential_path() or not os.getenv("CLOUDINARY_URL", "").strip():
        return None
    from firebase_admin import firestore

    app = _init_firebase_app()
    blob_store = CloudinaryBlobStore.from_env()
    return FirestoreCloudinaryCatalog(
        LocalCatalog(local_catalog_path()),
        firestore.client(app=app),
        blob_store,
    )


def storage_mode(catalog: Catalog | None = None) -> str:
    """Return 'cloudinary', 'firebase', or 'local' for the active catalog."""
    target = catalog if catalog is not None else _catalog
    if isinstance(target, FirestoreCloudinaryCatalog):
        return "cloudinary"
    remote = getattr(target, "remote", target)
    return "firebase" if isinstance(remote, FirebaseCatalog) else "local"


def reset_catalog() -> None:
    """Drop the cached catalog instance (used after configuration changes or in tests)."""
    global _catalog
    with _lock:
        _catalog = None


def get_catalog() -> FirestoreCloudinaryCatalog:
    """Return the strict Firestore + Cloudinary catalog (raises if unconfigured)."""
    global _catalog
    with _lock:
        if isinstance(_catalog, FirestoreCloudinaryCatalog):
            return _catalog
        from firebase_admin import firestore

        app = _init_firebase_app()
        blob_store = CloudinaryBlobStore.from_env()
        catalog = FirestoreCloudinaryCatalog(
            LocalCatalog(local_catalog_path()),
            firestore.client(app=app),
            blob_store,
        )
        _catalog = catalog
        return catalog


def get_default_catalog() -> Catalog:
    """Return the configured catalog (strictly Firestore + Cloudinary; no silent local fallback)."""
    return get_catalog()
