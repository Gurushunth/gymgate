"""Unguessable links sent to members over WhatsApp (they never log in)."""

import secrets
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import AccessToken, Gym, Member

TTL_DAYS = {"pay": 10, "plan": 120, "report": 45}
WEB_PATHS = {"pay": "pay", "plan": "plan", "report": "report"}


async def create_token(
    session: AsyncSession,
    gym: Gym,
    member: Member,
    purpose: str,
    *,
    now: datetime,
    amount: float | None = None,
    data: dict | None = None,
) -> AccessToken:
    tok = AccessToken(
        gym_id=gym.id,
        token=secrets.token_urlsafe(24),
        purpose=purpose,
        member_id=member.id,
        amount=amount,
        data=data or {},
        expires_at=now + timedelta(days=TTL_DAYS[purpose]),
    )
    session.add(tok)
    await session.flush()
    return tok


def link_for(tok: AccessToken) -> str:
    return f"{get_settings().public_web_url.rstrip('/')}/{WEB_PATHS[tok.purpose]}/{tok.token}"


async def resolve_token(session: AsyncSession, token: str, purpose: str, now: datetime) -> AccessToken | None:
    tok = await session.scalar(select(AccessToken).where(AccessToken.token == token, AccessToken.purpose == purpose))
    if tok is None or tok.expires_at < now:
        return None
    return tok
