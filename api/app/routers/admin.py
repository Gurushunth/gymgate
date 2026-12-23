import csv
import io
import uuid
from datetime import time

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import Principal, current_principal, hash_key, new_device_key
from ..db import get_session, utcnow
from ..models import Camera, Member, Notification, Payment, Visit
from ..serializers import camera_dict, gym_dict, notification_dict, staff_dict, status_dict
from ..services.audit import audit
from ..services.notifications import TEMPLATES
from ..services.timeutil import local_date

router = APIRouter(tags=["admin"])


@router.get("/me")
async def me(p: Principal = Depends(current_principal)):
    return {"staff": staff_dict(p.staff), "gym": gym_dict(p.gym)}


class GymPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    address: str | None = None
    phone: str | None = None
    opening_time: time | None = None
    closing_time: time | None = None
    working_days: list[int] | None = None
    upi_id: str | None = Field(default=None, max_length=100)
    upi_payee_name: str | None = Field(default=None, max_length=100)
    reminder_days_before: int | None = Field(default=None, ge=0, le=30)
    grace_days: int | None = Field(default=None, ge=0, le=30)
    match_threshold: float | None = Field(default=None, ge=0.2, le=0.9)
    cooldown_minutes: int | None = Field(default=None, ge=1, le=240)
    max_visit_minutes: int | None = Field(default=None, ge=30, le=600)
    snapshot_retention_days: int | None = Field(default=None, ge=1, le=90)

    @field_validator("working_days")
    @classmethod
    def _days(cls, v):
        if v is not None and (not v or any(d not in range(7) for d in v)):
            raise ValueError("working_days must be weekday numbers 0 (Mon) to 6 (Sun)")
        return sorted(set(v)) if v is not None else v

    @field_validator("upi_id")
    @classmethod
    def _upi(cls, v):
        if v and "@" not in v:
            raise ValueError("a UPI ID looks like name@bank")
        return v


@router.get("/settings/gym")
async def get_gym(p: Principal = Depends(current_principal)):
    return gym_dict(p.gym)


@router.patch("/settings/gym")
async def patch_gym(body: GymPatch, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    gym = await session.merge(p.gym)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(gym, k, v)
    await audit(session, gym, p.actor, "gym.update", "gym", gym.id, {"fields": sorted(data)})
    await session.commit()
    return gym_dict(gym)


# ---------------- Cameras ----------------


class CameraIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    role: str = Field(default="entry", pattern="^(entry|exit|both)$")


class CameraPatch(BaseModel):
    name: str | None = None
    role: str | None = Field(default=None, pattern="^(entry|exit|both)$")


@router.get("/cameras")
async def list_cameras(p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    return [camera_dict(c) for c in await session.scalars(select(Camera).where(Camera.gym_id == p.gym.id))]


@router.post("/cameras", status_code=201)
async def create_camera(body: CameraIn, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    key = new_device_key()
    cam = Camera(gym_id=p.gym.id, name=body.name, role=body.role, device_api_key_hash=hash_key(key), key_prefix=key[:10])
    session.add(cam)
    await audit(session, p.gym, p.actor, "camera.create", "camera", cam.id)
    await session.commit()
    return {"camera": camera_dict(cam), "device_key": key, "note": "Copy this key now. It is not shown again."}


async def _camera(session, p, cid) -> Camera:
    cam = await session.get(Camera, cid)
    if cam is None or cam.gym_id != p.gym.id:
        raise HTTPException(404, "camera not found")
    return cam


@router.patch("/cameras/{camera_id}")
async def patch_camera(
    camera_id: uuid.UUID, body: CameraPatch, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)
):
    cam = await _camera(session, p, camera_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(cam, k, v)
    await session.commit()
    return camera_dict(cam)


@router.post("/cameras/{camera_id}/rotate-key")
async def rotate_key(camera_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    cam = await _camera(session, p, camera_id)
    key = new_device_key()
    cam.device_api_key_hash, cam.key_prefix = hash_key(key), key[:10]
    await audit(session, p.gym, p.actor, "camera.rotate_key", "camera", cam.id)
    await session.commit()
    return {"camera": camera_dict(cam), "device_key": key, "note": "Update edge/config.yaml with the new key."}


@router.delete("/cameras/{camera_id}", status_code=204)
async def delete_camera(camera_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    cam = await _camera(session, p, camera_id)
    await audit(session, p.gym, p.actor, "camera.delete", "camera", cam.id)
    await session.delete(cam)
    await session.commit()


# ---------------- Notifications ----------------


@router.get("/notifications")
async def list_notifications(
    status: str | None = Query(default=None, pattern="^(queued|sent|delivered|read|failed)$"),
    limit: int = Query(default=100, le=500),
    p: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    q = select(Notification, Member.name).outerjoin(Member, Member.id == Notification.member_id).where(
        Notification.gym_id == p.gym.id
    )
    if status:
        q = q.where(Notification.status == status)
    rows = await session.execute(q.order_by(Notification.created_at.desc()).limit(limit))
    return [notification_dict(n, name) for n, name in rows]


@router.get("/notifications/templates")
async def list_templates(p: Principal = Depends(current_principal)):
    return [{"name": k, "params": v["params"], "text": v["text"]} for k, v in TEMPLATES.items()]


@router.post("/notifications/{notification_id}/retry")
async def retry_notification(
    notification_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)
):
    n = await session.get(Notification, notification_id)
    if n is None or n.gym_id != p.gym.id:
        raise HTTPException(404, "notification not found")
    n.status, n.scheduled_for, n.attempts, n.error = "queued", utcnow(), 0, None
    await session.commit()
    return notification_dict(n)


# ---------------- CSV export ----------------


def _csv(name: str, header: list[str], rows) -> StreamingResponse:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(rows)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{name}.csv"'},
    )


@router.get("/export/{kind}.csv")
async def export_csv(kind: str, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    now = utcnow()
    gym = p.gym
    if kind == "members":
        members = (await session.scalars(select(Member).where(Member.gym_id == gym.id).order_by(Member.name))).all()
        rows = []
        for m in members:
            st = status_dict(m, gym, now)
            rows.append([m.name, m.phone, m.status, st["status"], st["end_date"] or "", st["plan_name"] or "", m.joined_on])
        return _csv("members", ["name", "phone", "member_status", "membership", "ends_on", "plan", "joined_on"], rows)
    if kind == "payments":
        res = await session.execute(
            select(Payment, Member.name).join(Member, Member.id == Payment.member_id).where(Payment.gym_id == gym.id)
            .order_by(Payment.paid_at)
        )
        rows = [[local_date(gym, pay.paid_at), name, float(pay.amount), pay.method, pay.reference or ""] for pay, name in res]
        return _csv("payments", ["date", "member", "amount_inr", "method", "reference"], rows)
    if kind == "attendance":
        res = await session.execute(
            select(Visit, Member.name).join(Member, Member.id == Visit.member_id).where(Visit.gym_id == gym.id)
            .order_by(Visit.check_in_at)
        )
        from ..services.timeutil import tz

        z = tz(gym)
        rows = [
            [
                name,
                v.check_in_at.astimezone(z).strftime("%Y-%m-%d %H:%M"),
                v.check_out_at.astimezone(z).strftime("%Y-%m-%d %H:%M") if v.check_out_at else "",
                v.closed_by or "",
            ]
            for v, name in res
        ]
        return _csv("attendance", ["member", "check_in", "check_out", "closed_by"], rows)
    raise HTTPException(404, "export must be members, payments or attendance")
