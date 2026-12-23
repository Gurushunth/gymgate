"""Alert creation with de-duplication. Alerts are suggestions for the coach, never automatic blocks."""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Alert, Gym
from .timeutil import day_bounds, local_date


async def raise_alert(
    session: AsyncSession,
    gym: Gym,
    type_: str,
    *,
    now: datetime,
    member_id: uuid.UUID | None = None,
    event_id: uuid.UUID | None = None,
    camera_id: uuid.UUID | None = None,
    snapshot_path: str | None = None,
    detail: dict | None = None,
    dedupe: str = "member_day",
) -> tuple[Alert, bool]:
    """Create an alert, or return the existing unresolved one it duplicates. Returns (alert, created)."""
    q = select(Alert).where(Alert.gym_id == gym.id, Alert.type == type_, Alert.status != "resolved")
    if dedupe == "member_day" and member_id is not None:
        start, end = day_bounds(gym, local_date(gym, now))
        q = q.where(Alert.member_id == member_id, Alert.created_at >= start, Alert.created_at < end)
    elif dedupe == "track" and detail and detail.get("track_id"):
        q = q.where(Alert.camera_id == camera_id, Alert.created_at >= now - timedelta(hours=1))
    elif dedupe == "camera":
        q = q.where(Alert.camera_id == camera_id)
    else:
        q = None

    if q is not None:
        for existing in await session.scalars(q.order_by(Alert.created_at.desc())):
            if dedupe == "track" and (existing.detail or {}).get("track_id") != detail.get("track_id"):
                continue
            if snapshot_path and not existing.snapshot_path:
                existing.snapshot_path = snapshot_path
            if event_id:
                existing.event_id = event_id
            return existing, False

    alert = Alert(
        gym_id=gym.id,
        type=type_,
        member_id=member_id,
        event_id=event_id,
        camera_id=camera_id,
        snapshot_path=snapshot_path,
        detail=detail or {},
        created_at=now,
    )
    session.add(alert)
    await session.flush()
    return alert, True
