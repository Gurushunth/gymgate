"""Endpoints the gym PC calls. Authenticated with a per-camera key in the X-Device-Key header."""

import base64
import binascii
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import current_device
from ..db import get_session, utcnow
from ..models import Alert, AttendanceEvent, Camera, EmbeddingTombstone, FaceEmbedding, Gym, Member
from ..services import attendance
from ..services.membership import status_for
from ..services.storage import get_storage
from ..services.timeutil import local_date

router = APIRouter(prefix="/edge", tags=["edge"])

MAX_SNAPSHOT_BYTES = 300_000


class EdgeEvent(BaseModel):
    client_event_id: str = Field(min_length=8, max_length=64)
    event_type: str = Field(pattern="^(entry|exit|unknown_entry|line_in|line_out)$")
    occurred_at: datetime
    member_id: uuid.UUID | None = None
    confidence: float | None = None
    track_id: str | None = Field(default=None, max_length=40)
    snapshot_jpeg_b64: str | None = None
    source: str = Field(default="edge", pattern="^(edge|simulator)$")


class EventBatch(BaseModel):
    events: list[EdgeEvent] = Field(max_length=200)


def _edge_settings(gym: Gym) -> dict:
    return {
        "match_threshold": gym.match_threshold,
        "cooldown_minutes": gym.cooldown_minutes,
        "timezone": gym.timezone,
    }


async def _store_snapshot(gym: Gym, ev: EdgeEvent) -> str | None:
    if not ev.snapshot_jpeg_b64:
        return None
    try:
        data = base64.b64decode(ev.snapshot_jpeg_b64, validate=True)
    except (binascii.Error, ValueError):
        return None
    if len(data) > MAX_SNAPSHOT_BYTES or not data.startswith(b"\xff\xd8"):
        return None
    day = local_date(gym, ev.occurred_at).isoformat()
    safe_id = "".join(ch for ch in ev.client_event_id if ch.isalnum() or ch in "-_")
    return await get_storage().put(f"snapshots/{gym.id}/{day}/{safe_id}.jpg", data, "image/jpeg")


@router.post("/events")
async def post_events(
    batch: EventBatch, device: tuple[Camera, Gym] = Depends(current_device), session: AsyncSession = Depends(get_session)
):
    camera, gym = device
    results, accepted, duplicates = [], 0, 0
    for ev in sorted(batch.events, key=lambda e: e.occurred_at):
        if ev.occurred_at.tzinfo is None:
            raise HTTPException(422, "occurred_at must include a timezone")
        seen = await session.scalar(
            select(AttendanceEvent.id).where(
                AttendanceEvent.gym_id == gym.id, AttendanceEvent.client_event_id == ev.client_event_id
            )
        )
        snapshot = None if seen else await _store_snapshot(gym, ev)
        event, dup = await attendance.ingest_event(
            session,
            gym,
            attendance.EventInput(
                client_event_id=ev.client_event_id,
                event_type=ev.event_type,
                occurred_at=ev.occurred_at,
                member_id=ev.member_id,
                confidence=ev.confidence,
                track_id=ev.track_id,
                snapshot_path=snapshot,
            ),
            camera=camera,
            source=ev.source,
        )
        if dup:
            duplicates += 1
        else:
            accepted += 1
        results.append({"client_event_id": ev.client_event_id, "outcome": event.outcome, "duplicate": dup})
        await session.commit()  # commit per event so one bad event never loses the others
    return {"accepted": accepted, "duplicates": duplicates, "results": results}


@router.get("/embeddings")
async def get_embeddings(
    since: datetime | None = None, device: tuple[Camera, Gym] = Depends(current_device),
    session: AsyncSession = Depends(get_session),
):
    """Delta sync. Pass back server_time from the previous response as `since`."""
    _, gym = device
    server_time = utcnow()
    q = (
        select(FaceEmbedding, Member.name)
        .join(Member, Member.id == FaceEmbedding.member_id)
        .where(FaceEmbedding.gym_id == gym.id)
    )
    tq = select(EmbeddingTombstone.embedding_id).where(EmbeddingTombstone.gym_id == gym.id)
    if since is not None:
        q = q.where(FaceEmbedding.created_at > since)
        tq = tq.where(EmbeddingTombstone.deleted_at > since)
    rows = (await session.execute(q)).all()
    deleted = (await session.scalars(tq)).all() if since is not None else []
    return {
        "server_time": server_time.isoformat(),
        "full": since is None,
        "settings": _edge_settings(gym),
        "embeddings": [
            {
                "id": str(e.id),
                "member_id": str(e.member_id),
                "display_name": name.split()[0],
                "model_name": e.model_name,
                "vector": [float(x) for x in e.embedding],
            }
            for e, name in rows
        ],
        "deleted": [str(i) for i in deleted],
    }


class Heartbeat(BaseModel):
    version: str | None = None
    fps: float | None = None
    queue_depth: int | None = None
    embeddings: int | None = None
    camera_ok: bool = True
    message: str | None = None


@router.post("/heartbeat")
async def heartbeat(
    hb: Heartbeat, device: tuple[Camera, Gym] = Depends(current_device), session: AsyncSession = Depends(get_session)
):
    camera, gym = device
    now = utcnow()
    camera.last_heartbeat_at = now
    camera.last_heartbeat = hb.model_dump()
    camera.online = hb.camera_ok
    if hb.camera_ok:
        stale = await session.scalars(
            select(Alert).where(Alert.camera_id == camera.id, Alert.type == "camera_offline", Alert.status != "resolved")
        )
        for a in stale:
            a.status, a.resolution, a.resolved_at = "resolved", "auto_resolved", now
    else:
        # The gym PC is up but cannot read the camera stream.
        from ..services.alerts import raise_alert

        await raise_alert(
            session, gym, "camera_offline", now=now, camera_id=camera.id, dedupe="camera",
            detail={"reason": hb.message or "camera stream unavailable"},
        )
    await session.commit()
    # Members who may not train right now; the edge attaches a snapshot to their entries for the alert.
    enrolled = select(FaceEmbedding.member_id).where(FaceEmbedding.gym_id == gym.id).distinct()
    members = (await session.scalars(select(Member).where(Member.gym_id == gym.id, Member.id.in_(enrolled)))).all()
    flagged = [str(m.id) for m in members if not status_for(m, gym, now).allowed]
    return {
        "server_time": now.isoformat(),
        "camera": {"id": str(camera.id), "name": camera.name, "role": camera.role},
        "settings": _edge_settings(gym),
        "flagged_member_ids": flagged,
    }
