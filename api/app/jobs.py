"""Scheduled jobs. Each takes (session, gym, now) so it can be unit-tested and run by hand.

Run the scheduler in exactly one API process (ENABLE_SCHEDULER=true on one instance only).
"""

import logging
from datetime import datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import sessionmaker, utcnow
from .models import AccessToken, Alert, AttendanceEvent, Camera, Gym
from .services import notifications, reminders, reports
from .services.alerts import raise_alert
from .services.attendance import close_stale_visits
from .services.storage import get_storage

log = logging.getLogger("gymgate.jobs")

CAMERA_OFFLINE_AFTER = timedelta(minutes=2)


async def check_cameras(session: AsyncSession, gym: Gym, now: datetime) -> int:
    raised = 0
    for cam in await session.scalars(select(Camera).where(Camera.gym_id == gym.id)):
        silent = cam.last_heartbeat_at is None or now - cam.last_heartbeat_at > CAMERA_OFFLINE_AFTER
        if silent and cam.last_heartbeat_at is not None:
            if cam.online:
                cam.online = False
            _, created = await raise_alert(
                session, gym, "camera_offline", now=now, camera_id=cam.id, dedupe="camera",
                detail={"last_heartbeat_at": cam.last_heartbeat_at.isoformat()},
            )
            raised += int(created)
    await session.flush()
    return raised


async def retention(session: AsyncSession, gym: Gym, now: datetime) -> int:
    """Delete alert snapshots older than the gym's retention period, and expired member links."""
    cutoff = now - timedelta(days=gym.snapshot_retention_days)
    paths = set()
    events = (
        await session.scalars(
            select(AttendanceEvent).where(
                AttendanceEvent.gym_id == gym.id,
                AttendanceEvent.snapshot_path.is_not(None),
                AttendanceEvent.occurred_at < cutoff,
            )
        )
    ).all()
    for e in events:
        paths.add(e.snapshot_path)
        e.snapshot_path = None
    alerts = (
        await session.scalars(
            select(Alert).where(Alert.gym_id == gym.id, Alert.snapshot_path.is_not(None), Alert.created_at < cutoff)
        )
    ).all()
    for a in alerts:
        paths.add(a.snapshot_path)
        a.snapshot_path = None
    if paths:
        await get_storage().delete(sorted(paths))
    await session.execute(
        delete(AccessToken).where(AccessToken.gym_id == gym.id, AccessToken.expires_at < now - timedelta(days=30))
    )
    await session.flush()
    return len(paths)


async def close_visits(session: AsyncSession, gym: Gym, now: datetime) -> int:
    return await close_stale_visits(session, gym, now)


async def daily_reminders(session: AsyncSession, gym: Gym, now: datetime) -> int:
    return await reminders.run_reminders(session, gym, now)


async def monthly_reports(session: AsyncSession, gym: Gym, now: datetime) -> int:
    return await reports.run_monthly_reports(session, gym, now)


PER_GYM_JOBS = {
    "close_visits": close_visits,
    "check_cameras": check_cameras,
    "reminders": daily_reminders,
    "reports": monthly_reports,
    "retention": retention,
}


async def run_job(name: str, now: datetime | None = None) -> dict:
    now = now or utcnow()
    out = {}
    async with sessionmaker()() as session:
        if name == "send_notifications":
            out["sent"] = await notifications.send_due(session, now)
        else:
            fn = PER_GYM_JOBS[name]
            for gym in (await session.scalars(select(Gym))).all():
                out[str(gym.id)] = await fn(session, gym, now)
        await session.commit()
    return out


def _wrap(name: str):
    async def runner():
        try:
            res = await run_job(name)
            if any(res.values()):
                log.info("job %s: %s", name, res)
        except Exception:  # noqa: BLE001
            log.exception("job %s failed", name)

    return runner


def build_scheduler() -> AsyncIOScheduler:
    # Gym-specific times use Asia/Kolkata; per-gym timezones would need one schedule per gym.
    tz = "Asia/Kolkata"
    s = AsyncIOScheduler(timezone=tz)
    s.add_job(_wrap("close_visits"), "interval", minutes=1, id="close_visits", max_instances=1, coalesce=True)
    s.add_job(_wrap("check_cameras"), "interval", minutes=1, id="check_cameras", max_instances=1, coalesce=True)
    s.add_job(_wrap("send_notifications"), "interval", seconds=30, id="send_notifications", max_instances=1, coalesce=True)
    s.add_job(_wrap("reminders"), CronTrigger(hour=9, minute=0, timezone=tz), id="reminders", coalesce=True)
    s.add_job(_wrap("reports"), CronTrigger(day=1, hour=8, minute=0, timezone=tz), id="reports", coalesce=True)
    s.add_job(_wrap("retention"), CronTrigger(hour=3, minute=15, timezone=tz), id="retention", coalesce=True)
    return s

