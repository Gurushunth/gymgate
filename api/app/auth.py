"""Coach auth (Supabase JWT, or a dev token) and edge device auth (per-camera API key)."""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import jwt
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import get_settings
from .db import get_session, utcnow
from .models import Camera, Gym, Staff


@dataclass
class Principal:
    staff: Staff
    gym: Gym

    @property
    def actor(self) -> str:
        return f"staff:{self.staff.id}"


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{url.rstrip('/')}/auth/v1/.well-known/jwks.json", cache_keys=True)


def verify_token(token: str) -> dict:
    s = get_settings()
    try:
        alg = jwt.get_unverified_header(token).get("alg")
        if alg == "HS256":
            return jwt.decode(token, s.jwt_secret, algorithms=["HS256"], audience=s.jwt_audience)
        if s.supabase_url and alg in ("ES256", "RS256"):
            key = _jwks_client(s.supabase_url).get_signing_key_from_jwt(token).key
            return jwt.decode(token, key, algorithms=[alg], audience=s.jwt_audience)
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, f"invalid token: {e}") from e
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unsupported token")


def issue_dev_token(staff: Staff, hours: int = 12) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(staff.user_id),
            "email": staff.email,
            "aud": s.jwt_audience,
            "role": "authenticated",
            "iat": now,
            "exp": now + timedelta(hours=hours),
        },
        s.jwt_secret,
        algorithm="HS256",
    )


async def current_principal(
    authorization: str | None = Header(default=None), session: AsyncSession = Depends(get_session)
) -> Principal:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing bearer token")
    claims = verify_token(authorization.split(" ", 1)[1].strip())
    try:
        user_id = uuid.UUID(str(claims.get("sub")))
    except ValueError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "bad subject") from e
    staff = await session.scalar(select(Staff).where(Staff.user_id == user_id))
    if staff is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is not linked to a gym yet.")
    gym = await session.get(Gym, staff.gym_id)
    return Principal(staff=staff, gym=gym)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_device_key() -> str:
    return "gg_" + secrets.token_urlsafe(32)


async def current_device(
    x_device_key: str | None = Header(default=None), session: AsyncSession = Depends(get_session)
) -> tuple[Camera, Gym]:
    if not x_device_key:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing X-Device-Key")
    camera = await session.scalar(select(Camera).where(Camera.device_api_key_hash == hash_key(x_device_key)))
    if camera is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown device key")
    gym = await session.get(Gym, camera.gym_id)
    return camera, gym


__all__ = ["Principal", "current_device", "current_principal", "hash_key", "issue_dev_token", "new_device_key", "utcnow"]
