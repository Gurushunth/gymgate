"""Attendance statistics: streaks, monthly counts, session length. Pure functions over visit data."""

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta


@dataclass
class MemberStats:
    total_visits: int
    visits_this_month: int
    missed_working_days_this_month: int
    current_streak: int
    best_streak: int
    avg_visits_per_week: float
    avg_session_minutes: float | None
    last_visit_at: datetime | None

    def as_dict(self) -> dict:
        return asdict(self)


def working_days_between(start: date, end: date, working_days: set[int]) -> list[date]:
    days, d = [], start
    while d <= end:
        if d.weekday() in working_days:
            days.append(d)
        d += timedelta(days=1)
    return days


def current_streak(attended: set[date], today: date, working_days: set[int]) -> int:
    """Consecutive attended working days ending today. Today only counts once attended, so an
    unfinished day never breaks the streak; closed days are skipped (they neither count nor break)."""
    if not working_days:
        return 0
    d, streak = today, 0
    if d.weekday() in working_days and d not in attended:
        d -= timedelta(days=1)
    for _ in range(3660):
        if d.weekday() not in working_days:
            d -= timedelta(days=1)
            continue
        if d in attended:
            streak += 1
            d -= timedelta(days=1)
        else:
            break
    return streak


def best_streak(attended: set[date], today: date, working_days: set[int]) -> int:
    if not attended or not working_days:
        return 0
    best = run = 0
    for d in working_days_between(min(attended), today, working_days):
        if d in attended:
            run += 1
            best = max(best, run)
        elif d != today:
            run = 0
    return best


def compute_stats(
    visits: list[tuple[datetime, datetime | None]],
    *,
    to_local_date,
    today: date,
    working_days: set[int],
    joined_on: date,
) -> MemberStats:
    """visits: (check_in_at, check_out_at) pairs in UTC. to_local_date converts a UTC datetime to the gym's date."""
    attended = {to_local_date(ci) for ci, _ in visits}
    month_start = today.replace(day=1)
    visits_this_month = sum(1 for d in attended if d >= month_start)

    # Missed days: working days this month since joining, up to yesterday (today isn't over yet).
    window_start = max(month_start, joined_on)
    missed = [
        d for d in working_days_between(window_start, today - timedelta(days=1), working_days) if d not in attended
    ]

    last_28 = sum(1 for d in attended if today - timedelta(days=27) <= d <= today)
    weeks_known = max(1.0, min(4.0, ((today - joined_on).days + 1) / 7))
    durations = [
        (co - ci).total_seconds() / 60
        for ci, co in visits
        if co is not None and to_local_date(ci) >= today - timedelta(days=30)
    ]
    return MemberStats(
        total_visits=len(attended),
        visits_this_month=visits_this_month,
        missed_working_days_this_month=len(missed),
        current_streak=current_streak(attended, today, working_days),
        best_streak=best_streak(attended, today, working_days),
        avg_visits_per_week=round(last_28 / weeks_known, 1),
        avg_session_minutes=round(sum(durations) / len(durations), 1) if durations else None,
        last_visit_at=max((ci for ci, _ in visits), default=None),
    )
