"""Turning camera events into visits, alerts and a live headcount."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import AttendanceEvent, Camera, Gym, Member, Visit
from .alerts import raise_alert
from .membership import status_for
from .timeutil import closing_today, opening_today

EVENT_TYPES = {"entry", "exit", "unknown_entry", "line_in", "line_out"}


@dataclass
class EventInput:
    client_event_id: str
    event_type: str
    occurred_at: datetime
    member_id: uuid.UUID | None = None
    confidence: float | None = None
    track_id: str | None = None
    snapshot_path: str | None = None


async def open_visit_for(session: AsyncSession, gym: Gym, member_id: uuid.UUID) -> Visit | None:
    return await session.scalar(
        select(Visit)
        .where(Visit.gym_id == gym.id, Visit.member_id == member_id, Visit.check_out_at.is_(None))
        .order_by(Visit.check_in_at.desc())
        .limit(1)
    )


async def check_in(
    session: AsyncSession, gym: Gym, member: Member, at: datetime, *, event: AttendanceEvent | None = None,
    camera: Camera | None = None, snapshot_path: str | None = None,
) -> str:
    """Open a visit (unless one is open or the member just checked in) and flag unpaid entries."""
    if await open_visit_for(session, gym, member.id):
        return "already_inside"
    recent = await session.scalar(
        select(Visit.id).where(
            Visit.gym_id == gym.id,
            Visit.member_id == member.id,
            Visit.check_in_at > at - timedelta(minutes=gym.cooldown_minutes),
            Visit.check_in_at <= at + timedelta(minutes=gym.cooldown_minutes),
        )
    )
    if recent:
        return "duplicate"
    session.add(Visit(gym_id=gym.id, member_id=member.id, check_in_at=at))
    status = status_for(member, gym, at)
    if not status.allowed:
        await raise_alert(
            session,
            gym,
            "expired_member",
            now=at,
            member_id=member.id,
            event_id=event.id if event else None,
            camera_id=camera.id if camera else None,
            snapshot_path=snapshot_path,
            detail={"membership_status": status.status, "end_date": str(status.end_date) if status.end_date else None},
        )
        await session.flush()
        return "opened_visit_alert"
    await session.flush()
    return "opened_visit"


async def check_out(session: AsyncSession, gym: Gym, member_id: uuid.UUID, at: datetime, closed_by: str) -> str:
    visit = await open_visit_for(session, gym, member_id)
    if visit is None:
        return "no_open_visit"
    visit.check_out_at = max(at, visit.check_in_at)
    visit.closed_by = closed_by
    await session.flush()
    return "closed_visit"


async def ingest_event(
    session: AsyncSession, gym: Gym, ev: EventInput, *, camera: Camera | None, source: str
) -> tuple[AttendanceEvent, bool]:
    """Store one event idempotently and apply its effects. Returns (event, was_duplicate)."""
    existing = await session.scalar(
        select(AttendanceEvent).where(
            AttendanceEvent.gym_id == gym.id, AttendanceEvent.client_event_id == ev.client_event_id
        )
    )
    if existing:
        return existing, True

    member = None
    event_type = ev.event_type
    if ev.member_id is not None:
        member = await session.get(Member, ev.member_id)
        if member is None or member.gym_id != gym.id:
            member = None
            # The edge matched someone the server no longer knows; treat entries as unknown.
            event_type = "unknown_entry" if event_type == "entry" else event_type

    event = AttendanceEvent(
        gym_id=gym.id,
        client_event_id=ev.client_event_id,
        camera_id=camera.id if camera else None,
        member_id=member.id if member else None,
        event_type=event_type,
        occurred_at=ev.occurred_at,
        confidence=ev.confidence,
        track_id=ev.track_id,
        snapshot_path=ev.snapshot_path,
        source=source,
    )
    session.add(event)
    await session.flush()

    if event_type == "entry" and member is not None:
        event.outcome = await check_in(
            session, gym, member, ev.occurred_at, event=event, camera=camera, snapshot_path=ev.snapshot_path
        )
    elif event_type == "exit" and member is not None:
        event.outcome = await check_out(
            session, gym, member.id, ev.occurred_at, "manual" if source == "manual" else "exit_detected"
        )
    elif event_type == "unknown_entry":
        _, created = await raise_alert(
            session,
            gym,
            "unknown_face",
            now=ev.occurred_at,
            event_id=event.id,
            camera_id=camera.id if camera else None,
            snapshot_path=ev.snapshot_path,
            detail={"track_id": ev.track_id, "confidence": ev.confidence},
            dedupe="track" if ev.track_id else "none",
        )
        event.outcome = "alert" if created else "duplicate_alert"
    elif event_type in ("line_in", "line_out"):
        event.outcome = "counted"
    else:
        event.outcome = "ignored"
    await session.flush()
    return event, False


@dataclass
class Headcount:
    count: int
    method: str  # line_counts | open_visits
    open_visits: int
    line_in: int
    line_out: int
    unknown_entries_today: int


async def headcount(session: AsyncSession, gym: Gym, now: datetime) -> Headcount:
    open_visits = await session.scalar(
        select(func.count()).select_from(Visit).where(Visit.gym_id == gym.id, Visit.check_out_at.is_(None))
    )
    since = opening_today(gym, now)
    counts = dict(
        (
            await session.execute(
                select(AttendanceEvent.event_type, func.count())
                .where(
                    AttendanceEvent.gym_id == gym.id,
                    AttendanceEvent.occurred_at >= since,
                    AttendanceEvent.event_type.in_(["line_in", "line_out", "unknown_entry"]),
                )
                .group_by(AttendanceEvent.event_type)
            )
        ).all()
    )
    ins, outs = counts.get("line_in", 0), counts.get("line_out", 0)
    if ins or outs:
        return Headcount(max(ins - outs, 0), "line_counts", open_visits, ins, outs, counts.get("unknown_entry", 0))
    return Headcount(open_visits, "open_visits", open_visits, 0, 0, counts.get("unknown_entry", 0))


async def close_stale_visits(session: AsyncSession, gym: Gym, now: datetime) -> int:
    """Visits rarely get an exit event (people leave with their backs to the camera), so time them out."""
    closed = 0
    closing = closing_today(gym, now)
    max_len = timedelta(minutes=gym.max_visit_minutes)
    visits = await session.scalars(select(Visit).where(Visit.gym_id == gym.id, Visit.check_out_at.is_(None)))
    for v in visits:
        if v.check_in_at + max_len <= now:
            v.check_out_at, v.closed_by = v.check_in_at + max_len, "auto_timeout"
            if v.check_in_at < closing <= v.check_out_at:
                v.check_out_at, v.closed_by = closing, "closing_time"
            closed += 1
        elif now >= closing and v.check_in_at < closing:
            v.check_out_at, v.closed_by = closing, "closing_time"
            closed += 1
    await session.flush()
    return closed
