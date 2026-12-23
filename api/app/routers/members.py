import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import Principal, current_principal
from ..db import get_session, utcnow
from ..models import EmbeddingTombstone, FaceEmbedding, Member, Membership, Payment, Plan, Visit
from ..serializers import diet_dict, member_summary, membership_dict, payment_dict, status_dict, workout_dict
from ..services import attendance, reminders, reports, tokens
from ..services.audit import CONSENT_TEXT, CONSENT_VERSION, audit, normalize_phone
from ..services.face import EngineUnavailable, enroll_images
from ..services.membership import record_payment, resume_member
from ..services.queries import active_assignments, attended_dates, member_stats
from ..services.storage import get_storage, maybe_signed_url
from ..services.timeutil import local_today

router = APIRouter(prefix="/members", tags=["members"])


class PaymentIn(BaseModel):
    amount: float = Field(ge=0)
    method: str = Field(pattern="^(cash|upi|other)$")
    reference: str | None = None


class MemberCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str
    gender: str | None = None
    dob: date | None = None
    joined_on: date | None = None
    notes: str | None = None
    consent: bool = False
    plan_id: uuid.UUID | None = None
    start_date: date | None = None
    payment: PaymentIn | None = None


class MemberUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    gender: str | None = None
    dob: date | None = None
    notes: str | None = None
    status: str | None = Field(default=None, pattern="^(active|archived)$")


async def get_member(session: AsyncSession, p: Principal, member_id: uuid.UUID) -> Member:
    m = await session.get(Member, member_id)
    if m is None or m.gym_id != p.gym.id:
        raise HTTPException(404, "member not found")
    return m


def _phone(raw: str) -> str:
    try:
        return normalize_phone(raw)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/consent-text")
async def consent_text(p: Principal = Depends(current_principal)):
    return {"version": CONSENT_VERSION, "text": CONSENT_TEXT.format(gym=p.gym.name)}


@router.get("")
async def list_members(
    q: str | None = None,
    status: str | None = Query(default=None, description="membership status or 'archived'"),
    p: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    now = utcnow()
    query = select(Member).where(Member.gym_id == p.gym.id)
    if status != "archived":
        query = query.where(Member.status != "archived")
    members = (await session.scalars(query.order_by(Member.name))).all()
    faces = dict(
        (
            await session.execute(
                select(FaceEmbedding.member_id, func.count()).where(FaceEmbedding.gym_id == p.gym.id).group_by(
                    FaceEmbedding.member_id
                )
            )
        ).all()
    )
    last = dict(
        (
            await session.execute(
                select(Visit.member_id, func.max(Visit.check_in_at)).where(Visit.gym_id == p.gym.id).group_by(
                    Visit.member_id
                )
            )
        ).all()
    )
    inside = set(
        (await session.scalars(select(Visit.member_id).where(Visit.gym_id == p.gym.id, Visit.check_out_at.is_(None)))).all()
    )
    out = []
    needle = (q or "").strip().lower()
    for m in members:
        if needle and needle not in m.name.lower() and needle not in m.phone:
            continue
        row = member_summary(m, p.gym, now, faces=faces.get(m.id, 0), last_visit_at=last.get(m.id), inside=m.id in inside)
        if status and status != "archived" and row["membership"]["status"] != status:
            continue
        if status == "archived" and m.status != "archived":
            continue
        out.append(row)
    return out


@router.post("", status_code=201)
async def create_member(body: MemberCreate, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    now = utcnow()
    today = local_today(p.gym, now)
    m = Member(
        gym_id=p.gym.id,
        name=body.name.strip(),
        phone=_phone(body.phone),
        gender=body.gender,
        dob=body.dob,
        joined_on=body.joined_on or today,
        notes=body.notes,
        status="active",
        memberships=[],
    )
    if body.consent:
        m.consent_given_at, m.consent_version = now, CONSENT_VERSION
    session.add(m)
    await session.flush()
    if body.plan_id:
        plan = await session.get(Plan, body.plan_id)
        if plan is None or plan.gym_id != p.gym.id:
            raise HTTPException(422, "unknown plan")
        pay = body.payment or PaymentIn(amount=float(plan.price), method="cash")
        await record_payment(
            session, p.gym, m, amount=pay.amount, method=pay.method, plan=plan, start_date=body.start_date,
            reference=pay.reference, staff=p.staff, now=now,
        )
    await audit(session, p.gym, p.actor, "member.create", "member", m.id, {"consent": body.consent})
    await session.commit()
    return member_summary(m, p.gym, now)


@router.get("/{member_id}")
async def member_detail(member_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    now = utcnow()
    m = await get_member(session, p, member_id)
    faces = (
        await session.scalars(select(FaceEmbedding).where(FaceEmbedding.member_id == m.id).order_by(FaceEmbedding.created_at))
    ).all()
    payments = (
        await session.scalars(select(Payment).where(Payment.member_id == m.id).order_by(Payment.paid_at.desc()).limit(50))
    ).all()
    visits = (
        await session.scalars(select(Visit).where(Visit.member_id == m.id).order_by(Visit.check_in_at.desc()).limit(20))
    ).all()
    workout, diet, _ = await active_assignments(session, p.gym, m.id)
    stats = await member_stats(session, p.gym, m, now)
    inside = any(v.check_out_at is None for v in visits)
    return {
        **member_summary(m, p.gym, now, faces=len(faces), last_visit_at=stats.last_visit_at, inside=inside),
        "dob": m.dob.isoformat() if m.dob else None,
        "notes": m.notes,
        "consent_given_at": m.consent_given_at.isoformat() if m.consent_given_at else None,
        "consent_version": m.consent_version,
        "photo_url": await maybe_signed_url(m.photo_path),
        "memberships": [membership_dict(x) for x in sorted(m.memberships, key=lambda x: x.end_date, reverse=True)],
        "payments": [payment_dict(x) for x in payments],
        "visits": [
            {
                "id": str(v.id),
                "check_in_at": v.check_in_at.isoformat(),
                "check_out_at": v.check_out_at.isoformat() if v.check_out_at else None,
                "closed_by": v.closed_by,
            }
            for v in visits
        ],
        "face_records": [
            {"id": str(f.id), "model_name": f.model_name, "quality": f.quality_score, "created_at": f.created_at.isoformat()}
            for f in faces
        ],
        "stats": stats.as_dict() | {"last_visit_at": stats.last_visit_at.isoformat() if stats.last_visit_at else None},
        "workout": workout_dict(workout) if workout else None,
        "diet": diet_dict(diet) if diet else None,
    }


@router.patch("/{member_id}")
async def update_member(
    member_id: uuid.UUID, body: MemberUpdate, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)
):
    m = await get_member(session, p, member_id)
    data = body.model_dump(exclude_unset=True)
    if "phone" in data and data["phone"]:
        data["phone"] = _phone(data["phone"])
    for k, v in data.items():
        setattr(m, k, v)
    await audit(session, p.gym, p.actor, "member.update", "member", m.id, {"fields": sorted(data)})
    await session.commit()
    return member_summary(m, p.gym, utcnow())


@router.post("/{member_id}/consent")
async def give_consent(member_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    m = await get_member(session, p, member_id)
    m.consent_given_at, m.consent_version = utcnow(), CONSENT_VERSION
    await audit(session, p.gym, p.actor, "member.consent", "member", m.id, {"version": CONSENT_VERSION})
    await session.commit()
    return {"consent_given_at": m.consent_given_at.isoformat(), "consent_version": m.consent_version}


@router.post("/{member_id}/pause")
async def pause(member_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    m = await get_member(session, p, member_id)
    if m.status == "active":
        m.status, m.paused_on = "paused", local_today(p.gym, utcnow())
        await audit(session, p.gym, p.actor, "member.pause", "member", m.id)
        await session.commit()
    return status_dict(m, p.gym, utcnow())


@router.post("/{member_id}/resume")
async def resume(member_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    m = await get_member(session, p, member_id)
    days = resume_member(m, local_today(p.gym, utcnow()))
    await audit(session, p.gym, p.actor, "member.resume", "member", m.id, {"extended_days": days})
    await session.commit()
    return status_dict(m, p.gym, utcnow()) | {"extended_days": days}


@router.post("/{member_id}/faces")
async def add_faces(
    member_id: uuid.UUID,
    files: list[UploadFile] = File(...),
    p: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    m = await get_member(session, p, member_id)
    if m.consent_given_at is None:
        raise HTTPException(409, "Record the member's consent before enrolling their face.")
    if not 1 <= len(files) <= 8:
        raise HTTPException(422, "send 1 to 8 photos")
    images = [(f.filename or "photo", await f.read()) for f in files]
    try:
        res = await enroll_images(session, p.gym, m, images)
    except EngineUnavailable as e:
        raise HTTPException(503, f"Face engine not available: {e}") from e
    await audit(session, p.gym, p.actor, "member.faces.add", "member", m.id, {"added": len(res.added)})
    await session.commit()
    total = await session.scalar(select(func.count()).select_from(FaceEmbedding).where(FaceEmbedding.member_id == m.id))
    return {"added": res.added, "rejected": res.rejected, "warnings": res.warnings, "total_faces": total}


@router.delete("/{member_id}/faces")
async def delete_faces(member_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    """Deletes all face data. Edge devices purge it on their next sync."""
    m = await get_member(session, p, member_id)
    ids = (await session.scalars(select(FaceEmbedding.id).where(FaceEmbedding.member_id == m.id))).all()
    for i in ids:
        session.add(EmbeddingTombstone(gym_id=p.gym.id, embedding_id=i))
    await session.execute(delete(FaceEmbedding).where(FaceEmbedding.member_id == m.id))
    if m.photo_path:
        await get_storage().delete([m.photo_path])
        m.photo_path = None
    await audit(session, p.gym, p.actor, "member.faces.delete", "member", m.id, {"count": len(ids)})
    await session.commit()
    return {"deleted": len(ids)}


@router.post("/{member_id}/photo")
async def set_photo(
    member_id: uuid.UUID, file: UploadFile = File(...), p: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    """Optional profile photo, kept only when the coach chooses to."""
    m = await get_member(session, p, member_id)
    if m.consent_given_at is None:
        raise HTTPException(409, "Record the member's consent first.")
    data = await file.read()
    if len(data) > 5_000_000:
        raise HTTPException(413, "photo too large")
    m.photo_path = await get_storage().put(f"photos/{p.gym.id}/{m.id}.jpg", data, file.content_type or "image/jpeg")
    await session.commit()
    return {"photo_url": await maybe_signed_url(m.photo_path)}


@router.get("/{member_id}/attendance")
async def member_attendance(
    member_id: uuid.UUID, days: int = Query(default=182, le=730), p: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    m = await get_member(session, p, member_id)
    today = local_today(p.gym, utcnow())
    start = today - timedelta(days=days - 1)
    dates = await attended_dates(session, p.gym, m.id, start, today)
    return {
        "start": start.isoformat(),
        "end": today.isoformat(),
        "working_days": p.gym.working_days,
        "joined_on": m.joined_on.isoformat(),
        "dates": sorted(d.isoformat() for d in dates),
    }


@router.post("/{member_id}/remind")
async def remind_now(member_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    m = await get_member(session, p, member_id)
    n = await reminders.queue_reminder(session, p.gym, m, utcnow(), force=True)
    if n is None:
        raise HTTPException(409, "This member has no membership to remind about.")
    await session.commit()
    return {"notification_id": str(n.id), "status": n.status}


@router.post("/{member_id}/report")
async def make_report(
    member_id: uuid.UUID, month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$"), send: bool = False,
    p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session),
):
    now = utcnow()
    m = await get_member(session, p, member_id)
    if month:
        year, mon = (int(x) for x in month.split("-"))
    else:
        t = local_today(p.gym, now)
        year, mon = t.year, t.month
    if send:
        n, tok = await reports.send_report(session, p.gym, m, year, mon, now, dedupe=False)
        await session.commit()
        return {"link": tokens.link_for(tok), "notification_id": str(n.id) if n else None}
    path = await reports.build_report(session, p.gym, m, year, mon, now)
    await session.commit()
    return {"url": await get_storage().signed_url(path, 900)}


@router.post("/{member_id}/plan-link")
async def plan_link(
    member_id: uuid.UUID, send: bool = False, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)
):
    from ..services import notifications

    now = utcnow()
    m = await get_member(session, p, member_id)
    tok = await tokens.create_token(session, p.gym, m, "plan", now=now)
    n = None
    if send:
        n = await notifications.queue(
            session, p.gym, m, "plan_assigned", {"name": m.name.split()[0], "link": tokens.link_for(tok)}, now=now
        )
    await session.commit()
    return {"link": tokens.link_for(tok), "notification_id": str(n.id) if n else None}


class ManualAttendance(BaseModel):
    action: str = Field(pattern="^(check_in|check_out)$")


@router.post("/{member_id}/attendance")
async def manual_attendance(
    member_id: uuid.UUID, body: ManualAttendance, p: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    now = utcnow()
    m = await get_member(session, p, member_id)
    ev = attendance.EventInput(
        client_event_id=f"manual-{uuid.uuid4().hex}",
        event_type="entry" if body.action == "check_in" else "exit",
        occurred_at=now,
        member_id=m.id,
    )
    event, _ = await attendance.ingest_event(session, p.gym, ev, camera=None, source="manual")
    await audit(session, p.gym, p.actor, f"attendance.{body.action}", "member", m.id)
    await session.commit()
    return {"outcome": event.outcome}


# Payments for one member are recorded through /payments; memberships listed here for convenience.
@router.get("/{member_id}/memberships")
async def list_memberships(member_id: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    m = await get_member(session, p, member_id)
    rows = (await session.scalars(select(Membership).where(Membership.member_id == m.id).order_by(Membership.end_date.desc()))).all()
    return [membership_dict(x) for x in rows]
