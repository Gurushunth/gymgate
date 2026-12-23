"""Membership status rules and payment recording. Pure functions where possible so they are easy to test."""

import uuid
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import utcnow
from ..models import Alert, Gym, Member, Membership, Payment, Plan, Staff
from .timeutil import local_today

# Statuses that may train without an alert.
ALLOWED = {"active", "expiring_soon", "in_grace", "upcoming"}


@dataclass
class MembershipStatus:
    status: str  # active | expiring_soon | in_grace | expired | paused | none | upcoming | archived
    end_date: date | None = None
    days_left: int | None = None  # negative once expired
    membership_id: uuid.UUID | None = None
    plan_id: uuid.UUID | None = None
    plan_name: str | None = None
    plan_price: float | None = None

    @property
    def allowed(self) -> bool:
        return self.status in ALLOWED

    def as_dict(self) -> dict:
        d = asdict(self)
        d["allowed"] = self.allowed
        return d


def compute_status(
    member: Member,
    memberships: list[Membership],
    today: date,
    reminder_days_before: int = 3,
    grace_days: int = 0,
) -> MembershipStatus:
    if member.status == "archived":
        return MembershipStatus("archived")
    latest = max(memberships, key=lambda m: m.end_date, default=None)
    base = MembershipStatus("none")
    if latest is not None:
        days_left = (latest.end_date - today).days
        base = MembershipStatus(
            "none",
            end_date=latest.end_date,
            days_left=days_left,
            membership_id=latest.id,
            plan_id=latest.plan_id,
            plan_name=latest.plan.name if latest.plan else None,
            plan_price=float(latest.plan.price) if latest.plan else float(latest.amount),
        )
    if member.status == "paused":
        base.status = "paused"
        return base
    if latest is None:
        return base

    covering = [m for m in memberships if m.start_date <= today <= m.end_date]
    if covering:
        base.status = "expiring_soon" if base.days_left <= reminder_days_before else "active"
    elif latest.end_date < today:
        base.status = "in_grace" if -base.days_left <= grace_days else "expired"
    else:  # only future memberships
        base.status = "upcoming"
    return base


def status_for(member: Member, gym: Gym, now: datetime) -> MembershipStatus:
    return compute_status(
        member, list(member.memberships), local_today(gym, now), gym.reminder_days_before, gym.grace_days
    )


def next_start_date(memberships: list[Membership], today: date) -> date:
    """Renewals continue from the current end date; lapsed members restart today."""
    latest_end = max((m.end_date for m in memberships), default=None)
    if latest_end is not None and latest_end >= today:
        return latest_end + timedelta(days=1)
    return today


async def record_payment(
    session: AsyncSession,
    gym: Gym,
    member: Member,
    *,
    amount: float,
    method: str,
    plan: Plan | None = None,
    duration_days: int | None = None,
    start_date: date | None = None,
    reference: str | None = None,
    staff: Staff | None = None,
    now: datetime | None = None,
) -> tuple[Payment, Membership | None]:
    """Record a payment. With a plan (or duration), it also creates the membership period it pays for."""
    now = now or utcnow()
    today = local_today(gym, now)
    membership = None
    days = duration_days or (plan.duration_days if plan else None)
    if days:
        start = start_date or next_start_date(list(member.memberships), today)
        membership = Membership(
            gym_id=gym.id,
            member_id=member.id,
            plan_id=plan.id if plan else None,
            start_date=start,
            end_date=start + timedelta(days=days - 1),
            amount=amount,
        )
        session.add(membership)
        member.memberships.append(membership)
        await session.flush()
    payment = Payment(
        gym_id=gym.id,
        member_id=member.id,
        membership_id=membership.id if membership else None,
        amount=amount,
        method=method,
        reference=reference,
        paid_at=now,
        recorded_by=staff.id if staff else None,
    )
    session.add(payment)
    if member.status == "paused":
        member.status, member.paused_on = "active", None

    # A payment settles any open "expired member" alerts for this member.
    open_alerts = await session.scalars(
        select(Alert).where(
            Alert.gym_id == gym.id,
            Alert.member_id == member.id,
            Alert.type == "expired_member",
            Alert.status != "resolved",
        )
    )
    for alert in open_alerts:
        alert.status, alert.resolution, alert.resolved_at = "resolved", "payment_collected", now
        alert.resolved_by = staff.id if staff else None
    await session.flush()
    return payment, membership


def resume_member(member: Member, today: date) -> int:
    """Un-pause a member and push the current membership's end date out by the paused days."""
    if member.status != "paused":
        return 0
    paused_days = (today - member.paused_on).days if member.paused_on else 0
    latest = max(member.memberships, key=lambda m: m.end_date, default=None)
    if latest is not None and paused_days > 0 and latest.end_date >= (member.paused_on or today):
        latest.end_date = latest.end_date + timedelta(days=paused_days)
    member.status, member.paused_on = "active", None
    return paused_days
