"""Shared read helpers used by routers, jobs and reports."""

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import DietTemplate, Gym, Member, MemberAssignment, Visit, WorkoutTemplate
from .stats import MemberStats, compute_stats
from .timeutil import day_bounds, local_date, local_today


async def member_visits(session: AsyncSession, gym: Gym, member_id, since: datetime | None = None):
    q = select(Visit.check_in_at, Visit.check_out_at).where(Visit.gym_id == gym.id, Visit.member_id == member_id)
    if since is not None:
        q = q.where(Visit.check_in_at >= since)
    return [(ci, co) for ci, co in (await session.execute(q.order_by(Visit.check_in_at))).all()]


async def member_stats(session: AsyncSession, gym: Gym, member: Member, now: datetime) -> MemberStats:
    visits = await member_visits(session, gym, member.id)
    return compute_stats(
        visits,
        to_local_date=lambda dt: local_date(gym, dt),
        today=local_today(gym, now),
        working_days=set(gym.working_days or []),
        joined_on=member.joined_on,
    )


async def attended_dates(session: AsyncSession, gym: Gym, member_id, start: date, end: date) -> set[date]:
    lo, _ = day_bounds(gym, start)
    _, hi = day_bounds(gym, end)
    rows = await session.execute(
        select(Visit.check_in_at).where(
            Visit.gym_id == gym.id, Visit.member_id == member_id, Visit.check_in_at >= lo, Visit.check_in_at < hi
        )
    )
    return {local_date(gym, r[0]) for r in rows}


async def active_assignments(session: AsyncSession, gym: Gym, member_id):
    """Returns (workout_template | None, diet_template | None, assignments)."""
    rows = (
        await session.scalars(
            select(MemberAssignment)
            .where(MemberAssignment.gym_id == gym.id, MemberAssignment.member_id == member_id, MemberAssignment.active)
            .order_by(MemberAssignment.created_at.desc())
        )
    ).all()
    workout = diet = None
    for a in rows:
        if a.kind == "workout" and workout is None and a.workout_template_id:
            workout = await session.get(WorkoutTemplate, a.workout_template_id)
        if a.kind == "diet" and diet is None and a.diet_template_id:
            diet = await session.get(DietTemplate, a.diet_template_id)
    return workout, diet, rows
