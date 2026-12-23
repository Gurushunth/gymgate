import uuid
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import Principal, current_principal
from ..db import get_session, utcnow
from ..models import Alert, AttendanceEvent, Camera, Member, Payment, Visit
from ..serializers import alert_dict, camera_dict, event_dict, status_dict
from ..services import attendance
from ..services.audit import audit
from ..services.face import EngineUnavailable, enroll_images
from ..services.storage import get_storage
from ..services.timeutil import day_bounds, local_today
from .members import get_member

router = APIRouter(tags=["live"])


async def _names(session: AsyncSession, ids) -> dict:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict((await session.execute(select(Member.id, Member.name).where(Member.id.in_(ids)))).all())


async def _cameras(session: AsyncSession, gym_id) -> dict:
    return {c.id: c for c in await session.scalars(select(Camera).where(Camera.gym_id == gym_id))}


@router.get("/dashboard")
async def dashboard(p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    now = utcnow()
    gym = p.gym
    hc = await attendance.headcount(session, gym, now)
    inside_rows = (
        await session.execute(
            select(Visit, Member)
            .join(Member, Member.id == Visit.member_id)
            .where(Visit.gym_id == gym.id, Visit.check_out_at.is_(None))
            .order_by(Visit.check_in_at.desc())
        )
    ).all()
    t0, t1 = day_bounds(gym, local_today(gym, now))
    checkins_today = await session.scalar(
        select(func.count()).select_from(Visit).where(Visit.gym_id == gym.id, Visit.check_in_at >= t0, Visit.check_in_at < t1)
    )
    collections_today = await session.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.gym_id == gym.id, Payment.paid_at >= t0, Payment.paid_at < t1
        )
    )
    open_alerts = await session.scalar(
        select(func.count()).select_from(Alert).where(Alert.gym_id == gym.id, Alert.status == "open")
    )
    events = (
        await session.scalars(
            select(AttendanceEvent)
            .where(AttendanceEvent.gym_id == gym.id, AttendanceEvent.event_type.in_(["entry", "exit", "unknown_entry"]))
            .order_by(AttendanceEvent.occurred_at.desc())
            .limit(15)
        )
    ).all()
    latest_alerts = (
        await session.scalars(
            select(Alert).where(Alert.gym_id == gym.id, Alert.status == "open").order_by(Alert.created_at.desc()).limit(3)
        )
    ).all()
    names = await _names(session, [e.member_id for e in events] + [a.member_id for a in latest_alerts])
    cams = await _cameras(session, gym.id)
    return {
        "gym": {"name": gym.name, "opening_time": gym.opening_time.strftime("%H:%M"), "closing_time": gym.closing_time.strftime("%H:%M")},
        "server_time": now.isoformat(),
        "headcount": hc.__dict__,
        "inside": [
            {
                "member_id": str(m.id),
                "name": m.name,
                "check_in_at": v.check_in_at.isoformat(),
                "membership": status_dict(m, gym, now),
            }
            for v, m in inside_rows
        ],
        "today": {"check_ins": checkins_today, "collections": float(collections_today), "open_alerts": open_alerts},
        "recent_events": [
            event_dict(e, names.get(e.member_id), cams[e.camera_id].name if e.camera_id in cams else None) for e in events
        ],
        "alerts": [
            await alert_dict(a, names.get(a.member_id), cams[a.camera_id].name if a.camera_id in cams else None)
            for a in latest_alerts
        ],
        "cameras": [camera_dict(c) for c in cams.values()],
    }


@router.get("/attendance/events")
async def list_events(
    limit: int = Query(default=50, le=200), before: datetime | None = None, member_id: uuid.UUID | None = None,
    p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session),
):
    q = select(AttendanceEvent).where(AttendanceEvent.gym_id == p.gym.id)
    if before:
        q = q.where(AttendanceEvent.occurred_at < before)
    if member_id:
        q = q.where(AttendanceEvent.member_id == member_id)
    events = (await session.scalars(q.order_by(AttendanceEvent.occurred_at.desc()).limit(limit))).all()
    names = await _names(session, [e.member_id for e in events])
    cams = await _cameras(session, p.gym.id)
    return [event_dict(e, names.get(e.member_id), cams[e.camera_id].name if e.camera_id in cams else None) for e in events]


@router.get("/attendance/visits")
async def list_visits(
    day: date | None = None, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)
):
    day = day or local_today(p.gym, utcnow())
    lo, hi = day_bounds(p.gym, day)
    rows = (
        await session.execute(
            select(Visit, Member.name)
            .join(Member, Member.id == Visit.member_id)
            .where(Visit.gym_id == p.gym.id, Visit.check_in_at >= lo, Visit.check_in_at < hi)
            .order_by(Visit.check_in_at)
        )
    ).all()
    return [
        {
            "id": str(v.id),
            "member_id": str(v.member_id),
            "name": name,
            "check_in_at": v.check_in_at.isoformat(),
            "check_out_at": v.check_out_at.isoformat() if v.check_out_at else None,
            "closed_by": v.closed_by,
        }
        for v, name in rows
    ]


# ---------------- Alerts ----------------


@router.get("/alerts")
async def list_alerts(
    status: str = Query(default="open", pattern="^(open|all|resolved)$"), limit: int = Query(default=50, le=200),
    p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session),
):
    q = select(Alert).where(Alert.gym_id == p.gym.id)
    if status == "open":
        q = q.where(Alert.status != "resolved")
    elif status == "resolved":
        q = q.where(Alert.status == "resolved")
    alerts = (await session.scalars(q.order_by(Alert.created_at.desc()).limit(limit))).all()
    names = await _names(session, [a.member_id for a in alerts])
    cams = await _cameras(session, p.gym.id)
    return [await alert_dict(a, names.get(a.member_id), cams[a.camera_id].name if a.camera_id in cams else None) for a in alerts]


async def _alert(session, p: Principal, alert_id: uuid.UUID) -> Alert:
    a = await session.get(Alert, alert_id)
    if a is None or a.gym_id != p.gym.id:
        raise HTTPException(404, "alert not found")
    return a


@router.post("/alerts/{alert_id}/ack")
async def ack_alert(alert_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    a = await _alert(session, p, alert_id)
    if a.status == "open":
        a.status, a.acknowledged_at = "acknowledged", utcnow()
        await session.commit()
    return await alert_dict(a)


class ResolveIn(BaseModel):
    resolution: str = Field(pattern="^(guest|false_alarm|payment_collected|dismissed|enrolled_member)$")
    note: str | None = None


@router.post("/alerts/{alert_id}/resolve")
async def resolve_alert(
    alert_id: uuid.UUID, body: ResolveIn, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)
):
    a = await _alert(session, p, alert_id)
    now = utcnow()
    a.status, a.resolution, a.resolved_at, a.resolved_by = "resolved", body.resolution, now, p.staff.id
    if body.note:
        a.detail = {**(a.detail or {}), "note": body.note}
    await audit(session, p.gym, p.actor, "alert.resolve", "alert", a.id, {"resolution": body.resolution})
    await session.commit()
    return await alert_dict(a)


class EnrollFromAlert(BaseModel):
    member_id: uuid.UUID
    check_in: bool = True


@router.post("/alerts/{alert_id}/enroll")
async def enroll_from_alert(
    alert_id: uuid.UUID, body: EnrollFromAlert, p: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    """The unknown person is a member (new, or not recognised). Add the camera snapshot to their face data,
    which also teaches the system what they look like on this camera, and check them in."""
    a = await _alert(session, p, alert_id)
    if a.type != "unknown_face":
        raise HTTPException(422, "only unknown-face alerts can be enrolled")
    m = await get_member(session, p, body.member_id)
    if m.consent_given_at is None:
        raise HTTPException(409, "Record the member's consent before enrolling their face.")
    result = {"added": [], "rejected": [], "warnings": []}
    if a.snapshot_path:
        try:
            data = await get_storage().get(a.snapshot_path)
            res = await enroll_images(session, p.gym, m, [("snapshot.jpg", data)], relaxed=True)
            result = {"added": res.added, "rejected": res.rejected, "warnings": res.warnings}
        except EngineUnavailable as e:
            raise HTTPException(503, f"Face engine not available: {e}") from e
        except FileNotFoundError:
            result["rejected"].append({"filename": "snapshot.jpg", "reasons": ["snapshot no longer stored"]})
    outcome = None
    if body.check_in:
        event = await session.get(AttendanceEvent, a.event_id) if a.event_id else None
        at = event.occurred_at if event else a.created_at
        outcome = await attendance.check_in(session, p.gym, m, at)
        if event:
            event.member_id = m.id
    now = utcnow()
    a.status, a.resolution, a.resolved_at, a.resolved_by = "resolved", "enrolled_member", now, p.staff.id
    a.member_id = m.id
    await audit(session, p.gym, p.actor, "alert.enroll", "alert", a.id, {"member_id": str(m.id)})
    await session.commit()
    return {"alert": await alert_dict(a, m.name), "enroll": result, "check_in": outcome}
