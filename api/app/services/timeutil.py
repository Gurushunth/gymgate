"""Gym-local time helpers. The database stores UTC; business rules run in the gym's timezone."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo


def tz(gym) -> ZoneInfo:
    return ZoneInfo(gym.timezone or "Asia/Kolkata")


def local_date(gym, dt: datetime) -> date:
    return dt.astimezone(tz(gym)).date()


def local_today(gym, now: datetime) -> date:
    return local_date(gym, now)


def at_local(gym, d: date, t: time) -> datetime:
    """Gym-local wall-clock time on day d, returned as aware UTC."""
    return datetime.combine(d, t, tzinfo=tz(gym)).astimezone(timezone.utc)


def day_bounds(gym, d: date) -> tuple[datetime, datetime]:
    start = at_local(gym, d, time(0, 0))
    return start, at_local(gym, d + timedelta(days=1), time(0, 0))


def opening_today(gym, now: datetime) -> datetime:
    return at_local(gym, local_today(gym, now), gym.opening_time)


def closing_today(gym, now: datetime) -> datetime:
    return at_local(gym, local_today(gym, now), gym.closing_time)


def is_working_day(gym, d: date) -> bool:
    return d.weekday() in set(gym.working_days or [])
