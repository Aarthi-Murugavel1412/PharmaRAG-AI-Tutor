"""Cloudinary raw-file storage adapter using signed CLOUDINARY_URL credentials."""

from __future__ import annotations

import io
import os
import urllib.error
import urllib.request
from urllib.parse import urlparse

from service.tls_trust import configure_tls_trust

configure_tls_trust()


def _parse_cloudinary_url(raw_url: str) -> dict[str, str]:
    parsed = urlparse(raw_url.strip())
    if (
        parsed.scheme != "cloudinary"
        or not parsed.hostname
        or not parsed.username
        or not parsed.password
    ):
        raise RuntimeError(
            "CLOUDINARY_URL is invalid. Set it in .env as "
            "cloudinary://<api_key>:<api_secret>@<cloud_name>."
        )
    return {
        "cloud_name": parsed.hostname,
        "api_key": parsed.username,
        "api_secret": parsed.password,
    }


def _validate_download_url(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or not (host == "res.cloudinary.com" or host.endswith(".cloudinary.com")):
        raise ValueError("Refusing to download from a non-Cloudinary or non-HTTPS URL.")


class CloudinaryBlobStore:
    """Store, download, list, and delete raw RAG files in Cloudinary."""

    def __init__(self, cloud_name: str, api_key: str, api_secret: str, timeout: int = 30):
        import cloudinary

        self.cloud_name = cloud_name
        self.timeout = timeout
        self._credentials = {
            "cloud_name": cloud_name,
            "api_key": api_key,
            "api_secret": api_secret,
            "secure": True,
        }
        cloudinary.config(**self._credentials)

    @classmethod
    def from_env(cls, timeout: int = 30) -> "CloudinaryBlobStore":
        raw_url = os.getenv("CLOUDINARY_URL", "").strip()
        if not raw_url:
            raise RuntimeError(
                "Cloudinary is not configured. Set CLOUDINARY_URL in .env "
                "(cloudinary://<api_key>:<api_secret>@<cloud_name>)."
            )
        creds = _parse_cloudinary_url(raw_url)
        return cls(creds["cloud_name"], creds["api_key"], creds["api_secret"], timeout=timeout)

    def upload(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> dict:
        """Upload raw file bytes and return public_id, secure_url, and size metadata."""
        import cloudinary.uploader

        options: dict = {
            "public_id": key,
            "resource_type": "raw",
            "type": "upload",
            "overwrite": True,
            "use_filename": False,
            "unique_filename": False,
            **self._credentials,
        }
        preset = os.getenv("CLOUDINARY_UPLOAD_PRESET", "").strip()
        if preset:
            options["upload_preset"] = preset
        result = cloudinary.uploader.upload(io.BytesIO(data), **options)
        secure_url = result.get("secure_url")
        if not secure_url:
            raise RuntimeError("Cloudinary upload did not return a secure_url.")
        return {
            "public_id": result.get("public_id") or key,
            "secure_url": secure_url,
            "bytes": result.get("bytes", len(data)),
            "resource_type": result.get("resource_type", "raw"),
            "content_type": content_type,
        }

    def download(self, url_or_key: str) -> bytes:
        """Download raw file bytes by Cloudinary secure_url or public_id."""
        import cloudinary.utils

        if url_or_key.startswith("https://") or url_or_key.startswith("http://"):
            url = url_or_key
        else:
            url, _ = cloudinary.utils.cloudinary_url(
                url_or_key,
                resource_type="raw",
                type="upload",
                secure=True,
                sign_url=False,
                cloud_name=self.cloud_name,
            )
        _validate_download_url(url)
        request = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise KeyError(url_or_key) from exc
            raise RuntimeError(f"Cloudinary download failed with HTTP {exc.code}.") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError("Could not reach Cloudinary to download the file.") from exc

    def delete(self, key: str) -> dict:
        """Permanently delete a raw asset from Cloudinary."""
        import cloudinary.uploader

        result = cloudinary.uploader.destroy(
            key,
            resource_type="raw",
            type="upload",
            invalidate=True,
            **self._credentials,
        )
        outcome = result.get("result")
        if outcome not in ("ok", "not found"):
            raise RuntimeError(f"Cloudinary delete returned unexpected result: {outcome!r}.")
        return result

    def list(self, prefix: str = "knowledge-base/") -> list[dict]:
        """List raw assets stored under prefix in Cloudinary."""
        import cloudinary.api

        items: list[dict] = []
        cursor: str | None = None
        while True:
            kwargs: dict = {
                "type": "upload",
                "resource_type": "raw",
                "prefix": prefix,
                "max_results": 500,
                **self._credentials,
            }
            if cursor:
                kwargs["next_cursor"] = cursor
            response = cloudinary.api.resources(**kwargs)
            for resource in response.get("resources", []):
                items.append({
                    "name": resource.get("public_id"),
                    "size": resource.get("bytes"),
                    "content_type": None,
                    "secure_url": resource.get("secure_url"),
                    "updated": resource.get("created_at"),
                })
            cursor = response.get("next_cursor")
            if not cursor or len(items) >= 2000:
                break
        return items

    def ping(self) -> bool:
        """Verify signed Cloudinary Admin API connectivity."""
        import cloudinary.api

        response = cloudinary.api.ping(**self._credentials)
        return response.get("status") == "ok"
