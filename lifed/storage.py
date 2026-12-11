"""Where photos and videos live.

LocalStore keeps files in a folder and streams them (development, tests, a single server).
SupabaseStore keeps them in a private Supabase Storage bucket. Nothing in that bucket is public:
after the app has checked who is asking, it hands out a signed link that works for a few minutes.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import httpx
from fastapi.responses import FileResponse, RedirectResponse, Response

SIGNED_SECONDS = 300  # how long a signed media link works


def key_headers(key: str) -> dict:
    """Legacy Supabase keys are JWTs and also go in Authorization; new sb_ keys go only in apikey."""
    return {"apikey": key} if key.startswith("sb_") else {"apikey": key, "Authorization": f"Bearer {key}"}


class LocalStore:
    def __init__(self, folder: Path):
        self.folder = folder

    def put(self, name: str, src: Path, content_type: str) -> None:
        if src != self.folder / name:
            (self.folder / name).write_bytes(src.read_bytes())
            src.unlink(missing_ok=True)

    def delete(self, name: str) -> None:
        (self.folder / name).unlink(missing_ok=True)

    def response(self, name: str, content_type: str) -> Response:
        return FileResponse(self.folder / name, media_type=content_type, headers={"Cache-Control": "private, no-store"})


class SupabaseStore:
    """Talks to Supabase Storage with the service role key, which never leaves the server."""

    def __init__(self, url: str, service_key: str, bucket: str, folder: Path, client: httpx.Client | None = None):
        self.base = url.rstrip("/") + "/storage/v1"
        self.bucket = bucket
        self.folder = folder  # scratch space for cleaning uploads before they're sent
        self.http = client or httpx.Client(timeout=120)
        self.headers = key_headers(service_key)

    def _obj(self, name: str) -> str:
        return f"{self.bucket}/{quote(name)}"

    def put(self, name: str, src: Path, content_type: str) -> None:
        try:
            with src.open("rb") as f:
                r = self.http.post(f"{self.base}/object/{self._obj(name)}", content=f.read(),
                                   headers={**self.headers, "Content-Type": content_type, "x-upsert": "false"})
            r.raise_for_status()
        finally:
            src.unlink(missing_ok=True)

    def delete(self, name: str) -> None:
        self.http.request("DELETE", f"{self.base}/object/{self.bucket}", json={"prefixes": [name]}, headers=self.headers)

    def response(self, name: str, content_type: str) -> Response:
        r = self.http.post(f"{self.base}/object/sign/{self._obj(name)}", json={"expiresIn": SIGNED_SECONDS}, headers=self.headers)
        r.raise_for_status()
        signed = r.json().get("signedURL") or r.json().get("signedUrl")
        return RedirectResponse(self.base + "/" + signed.lstrip("/"), status_code=302,
                                headers={"Cache-Control": "private, no-store"})
