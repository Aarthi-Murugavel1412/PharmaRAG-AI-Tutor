"""Trust the host HTTPS-inspection root for Cloudinary, requests, urllib3, and gRPC.

This Windows host's antivirus scanner signs outbound HTTPS traffic with a local
root stored in certs/host-proxy-ca.crt. certifi and gRPC do not read that file,
so build a combined bundle and point the libraries that need it at the bundle.
When the host certificate is absent (normal environments), do nothing.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST_CA = ROOT / "certs" / "host-proxy-ca.crt"
BUNDLE = ROOT / "data" / "ca-bundle.pem"
_lock = threading.Lock()
_configured = False


def _build_bundle() -> Path:
    host_pem = HOST_CA.read_text(encoding="utf-8")
    try:
        import certifi

        base_pem = Path(certifi.where()).read_text(encoding="utf-8")
    except Exception:
        base_pem = ""
    content = base_pem.rstrip() + "\n" + host_pem.strip() + "\n"
    BUNDLE.parent.mkdir(parents=True, exist_ok=True)
    if not BUNDLE.is_file() or BUNDLE.read_text(encoding="utf-8") != content:
        temporary = BUNDLE.with_suffix(".tmp")
        temporary.write_text(content, encoding="utf-8")
        os.replace(temporary, BUNDLE)
    return BUNDLE


def _patch_cloudinary(ca_path: str) -> None:
    try:
        import cloudinary
    except Exception:
        return
    kwargs = getattr(cloudinary, "CERT_KWARGS", None)
    if isinstance(kwargs, dict):
        kwargs["ca_certs"] = ca_path
    import importlib

    for module_name in ("cloudinary.api_client.call_api", "cloudinary.uploader", "cloudinary.api"):
        try:
            module = importlib.import_module(module_name)
        except Exception:
            continue
        pool = getattr(module, "_http", None)
        pool_kwargs = getattr(pool, "connection_pool_kw", None)
        if isinstance(pool_kwargs, dict):
            pool_kwargs["ca_certs"] = ca_path


def configure_tls_trust() -> str | None:
    """Build and activate the combined CA bundle when the host CA exists."""
    global _configured
    with _lock:
        if _configured:
            return str(BUNDLE.resolve()) if BUNDLE.is_file() else None
        _configured = True
        if not HOST_CA.is_file():
            return None
        bundle = _build_bundle()
        path = str(bundle.resolve())
        for name in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "GRPC_DEFAULT_SSL_ROOTS_FILE_PATH"):
            os.environ[name] = path
        _patch_cloudinary(path)
        return path
