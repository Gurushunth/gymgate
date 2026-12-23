"""Payment reminders: before expiry, on the expiry day, and once after expiry. Never the same one twice."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Gym, Member, Notification
from . import notifications, tokens
from .membership import status_for

POST_EXPIRY_WINDOW_DAYS = 7


def reminder_kind(days_left: int, status: str, reminder_days_before: int) -> str | None:
    if status in ("paused", "archived", "none", "upcoming"):
        return None
    if 0 < days_left <= reminder_days_before:
        return "pre_expiry"
    if days_left == 0:
        return "expiry_day"
    if -POST_EXPIRY_WINDOW_DAYS <= days_left < 0:
        return "post_expiry"
    return None


async def queue_reminder(
    session: AsyncSession, gym: Gym, member: Member, now: datetime, *, kind: str | None = None, force: bool = False
):
    """Queue the right reminder for this member. force=True is the coach's "Send reminder now" button."""
    st = status_for(member, gym, now)
    if st.end_date is None:
        return None
    kind = kind or reminder_kind(st.days_left, st.status, gym.reminder_days_before)
    if kind is None:
        if not force:
            return None
        kind = "post_expiry" if st.days_left < 0 else "pre_expiry"
    dedupe = None if force else f"reminder:{st.membership_id}:{kind}"
    if dedupe and await session.scalar(
        select(Notification.id).where(Notification.gym_id == gym.id, Notification.dedupe_key == dedupe)
    ):
        return None
    amount = st.plan_price or 0
    tok = await tokens.create_token(
        session, gym, member, "pay", now=now, amount=amount, data={"plan_id": str(st.plan_id) if st.plan_id else None}
    )
    first = member.name.split()[0]
    if kind == "post_expiry":
        payload = {"name": first, "gym_name": gym.name, "link": tokens.link_for(tok)}
        template = "membership_expired"
    else:
        payload = {
            "name": first,
            "days_left": max(st.days_left, 0),
            "amount": notifications.format_inr(amount),
            "link": tokens.link_for(tok),
        }
        template = "payment_reminder"
    return await notifications.queue(session, gym, member, template, payload, now=now, dedupe_key=dedupe)


async def run_reminders(session: AsyncSession, gym: Gym, now: datetime) -> int:
    members = await session.scalars(select(Member).where(Member.gym_id == gym.id, Member.status == "active"))
    queued = 0
    for m in members:
        if await queue_reminder(session, gym, m, now):
            queued += 1
    await session.flush()
    return queued
