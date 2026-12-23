"""Model -> JSON helpers for API responses."""

from datetime import datetime

from .models import (
    Alert,
    AttendanceEvent,
    Camera,
    DietTemplate,
    Gym,
    Member,
    Membership,
    Notification,
    Payment,
    Plan,
    Staff,
    WorkoutTemplate,
)
from .services.membership import status_for
from .services.notifications import render
from .services.storage import maybe_signed_url


def gym_dict(g: Gym) -> dict:
    return {
        "id": str(g.id),
        "name": g.name,
        "address": g.address,
        "phone": g.phone,
        "timezone": g.timezone,
        "opening_time": g.opening_time.strftime("%H:%M"),
        "closing_time": g.closing_time.strftime("%H:%M"),
        "working_days": g.working_days,
        "upi_id": g.upi_id,
        "upi_payee_name": g.upi_payee_name,
        "reminder_days_before": g.reminder_days_before,
        "grace_days": g.grace_days,
        "match_threshold": g.match_threshold,
        "cooldown_minutes": g.cooldown_minutes,
        "max_visit_minutes": g.max_visit_minutes,
        "snapshot_retention_days": g.snapshot_retention_days,
    }


def staff_dict(s: Staff) -> dict:
    return {"id": str(s.id), "name": s.name, "email": s.email, "role": s.role}


def plan_dict(p: Plan) -> dict:
    return {"id": str(p.id), "name": p.name, "duration_days": p.duration_days, "price": float(p.price), "active": p.active}


def membership_dict(m: Membership) -> dict:
    return {
        "id": str(m.id),
        "plan_id": str(m.plan_id) if m.plan_id else None,
        "plan_name": m.plan.name if m.plan else None,
        "start_date": m.start_date.isoformat(),
        "end_date": m.end_date.isoformat(),
        "amount": float(m.amount),
    }


def status_dict(member: Member, gym: Gym, now: datetime) -> dict:
    st = status_for(member, gym, now)
    d = st.as_dict()
    d["end_date"] = st.end_date.isoformat() if st.end_date else None
    for k in ("membership_id", "plan_id"):
        d[k] = str(d[k]) if d[k] else None
    return d


def member_summary(m: Member, gym: Gym, now: datetime, *, faces: int = 0, last_visit_at=None, inside=False) -> dict:
    return {
        "id": str(m.id),
        "name": m.name,
        "phone": m.phone,
        "gender": m.gender,
        "status": m.status,
        "joined_on": m.joined_on.isoformat(),
        "membership": status_dict(m, gym, now),
        "faces": faces,
        "has_consent": m.consent_given_at is not None,
        "last_visit_at": last_visit_at.isoformat() if last_visit_at else None,
        "inside": inside,
    }


def payment_dict(p: Payment, member_name: str | None = None) -> dict:
    return {
        "id": str(p.id),
        "member_id": str(p.member_id),
        "member_name": member_name,
        "membership_id": str(p.membership_id) if p.membership_id else None,
        "amount": float(p.amount),
        "method": p.method,
        "reference": p.reference,
        "paid_at": p.paid_at.isoformat(),
    }


def event_dict(e: AttendanceEvent, member_name: str | None = None, camera_name: str | None = None) -> dict:
    return {
        "id": str(e.id),
        "event_type": e.event_type,
        "member_id": str(e.member_id) if e.member_id else None,
        "member_name": member_name,
        "camera_name": camera_name,
        "occurred_at": e.occurred_at.isoformat(),
        "confidence": e.confidence,
        "outcome": e.outcome,
        "source": e.source,
    }


async def alert_dict(a: Alert, member_name: str | None = None, camera_name: str | None = None) -> dict:
    return {
        "id": str(a.id),
        "type": a.type,
        "status": a.status,
        "resolution": a.resolution,
        "member_id": str(a.member_id) if a.member_id else None,
        "member_name": member_name,
        "camera_name": camera_name,
        "detail": a.detail or {},
        "snapshot_url": await maybe_signed_url(a.snapshot_path),
        "created_at": a.created_at.isoformat(),
        "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
    }


def camera_dict(c: Camera) -> dict:
    return {
        "id": str(c.id),
        "name": c.name,
        "role": c.role,
        "line": c.line,
        "key_prefix": c.key_prefix,
        "online": c.online,
        "last_heartbeat_at": c.last_heartbeat_at.isoformat() if c.last_heartbeat_at else None,
        "last_heartbeat": c.last_heartbeat or {},
    }


def workout_dict(t: WorkoutTemplate) -> dict:
    return {"id": str(t.id), "name": t.name, "split_type": t.split_type, "level": t.level, "days": t.days}


def diet_dict(t: DietTemplate) -> dict:
    return {
        "id": str(t.id),
        "name": t.name,
        "diet_type": t.diet_type,
        "calorie_target": t.calorie_target,
        "meals": t.meals,
    }


def notification_dict(n: Notification, member_name: str | None = None) -> dict:
    try:
        preview = render(n.template_name, n.payload)
    except Exception:  # noqa: BLE001
        preview = ""
    return {
        "id": str(n.id),
        "member_id": str(n.member_id) if n.member_id else None,
        "member_name": member_name,
        "template_name": n.template_name,
        "to_phone": n.to_phone,
        "status": n.status,
        "preview": preview,
        "attempts": n.attempts,
        "error": n.error,
        "scheduled_for": n.scheduled_for.isoformat(),
        "sent_at": n.sent_at.isoformat() if n.sent_at else None,
        "created_at": n.created_at.isoformat(),
    }
