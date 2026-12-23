"""File storage for alert snapshots, profile photos and PDF reports.

local    - files on disk, served by /api/v1/files with short-lived HMAC-signed URLs (development)
supabase - a private Supabase Storage bucket, accessed with the service-role key (production)
"""

import hashlib
import hmac
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from ..config import Settings, get_settings


def _clean(path: str) -> str:
    path = path.strip("/")
    if ".." in path.split("/") or not path:
        raise ValueError("invalid storage path")
    return path


class LocalStorage:
    def __init__(self, settings: Settings):
        self.root = Path(settings.local_storage_dir)
        self.secret = settings.jwt_secret.encode()
        self.base = settings.public_api_url.rstrip("/")

    def _file(self, path: str) -> Path:
        return self.root / _clean(path)

    async def put(self, path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        f = self._file(path)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)
        return _clean(path)

    async def get(self, path: str) -> bytes:
        return self._file(path).read_bytes()

    async def delete(self, paths: list[str]) -> None:
        for p in paths:
            self._file(p).unlink(missing_ok=True)

    def sign(self, path: str, exp: int) -> str:
        msg = f"{_clean(path)}:{exp}".encode()
        return hmac.new(self.secret, msg, hashlib.sha256).hexdigest()

    def verify(self, path: str, exp: int, sig: str) -> bool:
        return exp >= time.time() and hmac.compare_digest(self.sign(path, exp), sig)

    async def signed_url(self, path: str, expires_in: int = 3600) -> str:
        exp = int(time.time()) + expires_in
        return f"{self.base}/api/v1/files/{quote(_clean(path))}?exp={exp}&sig={self.sign(path, exp)}"


class SupabaseStorage:
    def __init__(self, settings: Settings):
        if not settings.supabase_url or not settings.supabase_service_role_key:
            raise RuntimeError("STORAGE_BACKEND=supabase needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        self.url = settings.supabase_url.rstrip("/") + "/storage/v1"
        self.bucket = settings.storage_bucket
        key = settings.supabase_service_role_key
        self.headers = {"Authorization": f"Bearer {key}", "apikey": key}

    async def put(self, path: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        path = _clean(path)
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(
                f"{self.url}/object/{self.bucket}/{quote(path)}",
                content=data,
                headers={**self.headers, "Content-Type": content_type, "x-upsert": "true"},
            )
            r.raise_for_status()
        return path

    async def get(self, path: str) -> bytes:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"{self.url}/object/{self.bucket}/{quote(_clean(path))}", headers=self.headers)
            r.raise_for_status()
            return r.content

    async def delete(self, paths: list[str]) -> None:
        if not paths:
            return
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.request(
                "DELETE",
                f"{self.url}/object/{self.bucket}",
                json={"prefixes": [_clean(p) for p in paths]},
                headers=self.headers,
            )
            r.raise_for_status()

    async def signed_url(self, path: str, expires_in: int = 3600) -> str:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.post(
                f"{self.url}/object/sign/{self.bucket}/{quote(_clean(path))}",
                json={"expiresIn": expires_in},
                headers=self.headers,
            )
            r.raise_for_status()
            return self.url + r.json()["signedURL"]


_storage = None


def get_storage():
    global _storage
    if _storage is None:
        s = get_settings()
        _storage = SupabaseStorage(s) if s.storage_backend == "supabase" else LocalStorage(s)
    return _storage


def set_storage(storage) -> None:
    global _storage
    _storage = storage


async def maybe_signed_url(path: str | None, expires_in: int = 3600) -> str | None:
    if not path:
        return None
    try:
        return await get_storage().signed_url(path, expires_in)
    except Exception:  # noqa: BLE001 - a missing image should not break the page
        return None
