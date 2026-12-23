"""Admin commands.

    python -m app.manage seed [--reset]           demo gym with 40 members and 45 days of attendance (dev)
    python -m app.manage create-gym --name "Iron Temple" --email you@example.com --user-id <supabase auth user id>
    python -m app.manage create-camera --gym-id <id> --name Entrance
    python -m app.manage run-job reminders        run a scheduled job once (close_visits, check_cameras,
                                                  reminders, reports, retention, send_notifications)
"""

import argparse
import asyncio
import random
import sys
import uuid
from datetime import datetime, time, timedelta

import cv2
import numpy as np
from sqlalchemy import delete, select

from . import db
from .auth import hash_key, new_device_key
from .config import get_settings
from .models import (
    Alert,
    AttendanceEvent,
    Camera,
    DietTemplate,
    FaceEmbedding,
    Gym,
    Member,
    MemberAssignment,
    Plan,
    Staff,
    Visit,
    WorkoutTemplate,
)
from .seed_data import DIETS, FIRST_NAMES_F, FIRST_NAMES_M, LAST_NAMES, PLANS, WORKOUTS
from .services.audit import CONSENT_VERSION
from .services.membership import record_payment
from .services.storage import get_storage
from .services.timeutil import at_local, local_today

DEV_USER_ID = uuid.UUID("00000000-0000-4000-8000-00000000c0ac")


async def _add_templates(session, gym):
    workouts = [WorkoutTemplate(gym_id=gym.id, **w) for w in WORKOUTS]
    diets = [DietTemplate(gym_id=gym.id, **d) for d in DIETS]
    session.add_all(workouts + diets)
    await session.flush()
    return workouts, diets


async def _add_plans(session, gym):
    plans = [Plan(gym_id=gym.id, name=n, duration_days=d, price=p) for n, d, p in PLANS]
    session.add_all(plans)
    await session.flush()
    return plans


def _placeholder_snapshot() -> bytes:
    """A grey silhouette so the demo alert has an image. Real alerts carry the camera crop."""
    img = np.full((240, 200, 3), 58, np.uint8)
    cv2.circle(img, (100, 95), 48, (120, 120, 120), -1)
    cv2.ellipse(img, (100, 235), (85, 75), 0, 180, 360, (120, 120, 120), -1)
    cv2.putText(img, "DEMO", (68, 225), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()


async def seed(reset: bool) -> None:
    s = get_settings()
    db.configure()
    if s.is_sqlite:
        await db.create_all_for_sqlite()
    rng = random.Random(42)
    async with db.sessionmaker()() as session:
        existing = await session.scalar(select(Staff).where(Staff.user_id == DEV_USER_ID))
        if existing:
            if not reset:
                print("Demo data already exists. Use --reset to recreate it.")
                return
            await session.execute(delete(Gym).where(Gym.id == existing.gym_id))
            await session.commit()

        now = datetime.now().astimezone()
        gym = Gym(
            name="Iron Temple Fitness",
            address="2nd Avenue, Anna Nagar, Chennai",
            phone="+914400000000",
            timezone="Asia/Kolkata",
            opening_time=time(5, 30),
            closing_time=time(21, 30),
            working_days=[0, 1, 2, 3, 4, 5],
            upi_id="irontemple@okaxis",
            upi_payee_name="Iron Temple Fitness",
        )
        session.add(gym)
        await session.flush()
        session.add(Staff(gym_id=gym.id, user_id=DEV_USER_ID, email=s.dev_coach_email, name="Coach Senthil", role="owner"))
        plans = await _add_plans(session, gym)
        workouts, diets = await _add_templates(session, gym)
        cam = Camera(
            gym_id=gym.id, name="Entrance", role="entry", device_api_key_hash=hash_key(s.dev_device_key),
            key_prefix=s.dev_device_key[:10], line=[[320, 420], [960, 420]],
        )
        session.add(cam)
        await session.flush()

        today = local_today(gym, now)
        names = set()
        while len(names) < 40:
            female = rng.random() < 0.4
            first = rng.choice(FIRST_NAMES_F if female else FIRST_NAMES_M)
            names.add((f"{first} {rng.choice(LAST_NAMES)}", "female" if female else "male"))
        groups = ["active"] * 25 + ["expiring"] * 6 + ["expired"] * 6 + ["paused"] * 3
        members = []
        for i, ((name, gender), group) in enumerate(zip(sorted(names), groups)):
            if group == "active":
                plan = rng.choice(plans)
                end = today + timedelta(days=rng.randint(8, min(plan.duration_days - 1, 200)))
            elif group == "expiring":
                plan = plans[0]
                end = today + timedelta(days=[0, 1, 2, 3, 5, 7][i % 6])
            elif group == "expired":
                plan = plans[0]
                end = today - timedelta(days=[1, 2, 4, 9, 20, 40][i % 6])
            else:
                plan = rng.choice(plans[:2])
                end = today + timedelta(days=rng.randint(10, 40))
            start = end - timedelta(days=plan.duration_days - 1)
            joined = min(start, today - timedelta(days=rng.randint(50, 400)))
            m = Member(
                gym_id=gym.id, name=name, gender=gender, phone=f"+9198{rng.randint(10000000, 99999999)}",
                joined_on=joined, status="active", consent_given_at=now, consent_version=CONSENT_VERSION,
                memberships=[],
            )
            session.add(m)
            await session.flush()
            pay_time = at_local(gym, start, time(rng.randint(6, 20), rng.randint(0, 59)))
            if pay_time > now:
                pay_time = now - timedelta(hours=1)
            await record_payment(
                session, gym, m, amount=float(plan.price), method=rng.choice(["cash", "upi", "upi"]),
                plan=plan, start_date=start, now=pay_time,
            )
            if group == "paused":
                m.status, m.paused_on = "paused", today - timedelta(days=rng.randint(3, 12))
            members.append((m, group))

        # 45 days of attendance with morning and evening peaks, Monday to Saturday.
        for m, group in members:
            regular = rng.random()
            prob = 0.25 + 0.6 * regular
            morning_person = rng.random() < 0.55
            last_day = today
            if group == "expired":
                last_day = max(m.memberships[-1].end_date, today - timedelta(days=45))
            elif group == "paused":
                last_day = m.paused_on
            d = today - timedelta(days=45)
            while d < last_day:
                if d.weekday() in gym.working_days and d >= m.joined_on and rng.random() < prob:
                    if morning_person:
                        start_t = time(rng.choice([5, 6, 6, 7, 7, 8]), rng.randint(0, 59))
                    else:
                        start_t = time(rng.choice([17, 18, 18, 19, 19, 20]), rng.randint(0, 59))
                    ci = at_local(gym, d, start_t)
                    co = ci + timedelta(minutes=rng.randint(45, 95))
                    closing = at_local(gym, d, gym.closing_time)
                    session.add(Visit(gym_id=gym.id, member_id=m.id, check_in_at=ci, check_out_at=min(co, closing),
                                      closed_by="auto_timeout" if co <= closing else "closing_time"))
                    session.add(AttendanceEvent(
                        gym_id=gym.id, client_event_id=f"seed-{uuid.uuid4().hex}", camera_id=cam.id,
                        member_id=m.id, event_type="entry", occurred_at=ci, confidence=round(rng.uniform(0.5, 0.8), 2),
                        source="simulator", outcome="opened_visit",
                    ))
                d += timedelta(days=1)

        # A few people inside right now, if the gym is open.
        open_at, close_at = at_local(gym, today, gym.opening_time), at_local(gym, today, gym.closing_time)
        if open_at <= now < close_at and today.weekday() in gym.working_days:
            for m, _ in rng.sample([x for x in members if x[1] in ("active", "expiring")], 5):
                ci = now - timedelta(minutes=rng.randint(5, 70))
                session.add(Visit(gym_id=gym.id, member_id=m.id, check_in_at=ci))
                session.add(AttendanceEvent(
                    gym_id=gym.id, client_event_id=f"seed-{uuid.uuid4().hex}", camera_id=cam.id, member_id=m.id,
                    event_type="entry", occurred_at=ci, confidence=0.66, source="simulator", outcome="opened_visit",
                ))

        # Placeholder face data so the simulator can pick members. Real enrollment replaces these.
        np_rng = np.random.default_rng(7)
        for m, _ in members[:34]:
            for _ in range(3):
                v = np_rng.standard_normal(128).astype(np.float32)
                session.add(FaceEmbedding(gym_id=gym.id, member_id=m.id, embedding=[float(x) for x in v / np.linalg.norm(v)],
                                          model_name="seed-random", quality_score=0.8))

        # Programs for about half the members.
        for idx, (m, _) in enumerate(members[:22]):
            session.add(MemberAssignment(gym_id=gym.id, member_id=m.id, kind="workout",
                                         workout_template_id=workouts[idx % 3].id, start_date=today - timedelta(days=20)))
            session.add(MemberAssignment(gym_id=gym.id, member_id=m.id, kind="diet",
                                         diet_template_id=diets[idx % 3].id, start_date=today - timedelta(days=20)))

        # Two open alerts to show the flow.
        snap = await get_storage().put(f"snapshots/{gym.id}/demo/unknown.jpg", _placeholder_snapshot(), "image/jpeg")
        session.add(Alert(gym_id=gym.id, type="unknown_face", camera_id=cam.id, snapshot_path=snap,
                          detail={"track_id": "demo-1"}, created_at=now - timedelta(minutes=12)))
        expired_member = next(m for m, g in members if g == "expired")
        session.add(Alert(gym_id=gym.id, type="expired_member", member_id=expired_member.id, camera_id=cam.id,
                          detail={"membership_status": "expired"}, created_at=now - timedelta(minutes=35)))
        await session.commit()
        print(f"Seeded gym {gym.name} ({gym.id})")
        print(f"  coach login: {s.dev_coach_email} / {s.dev_coach_password}")
        print(f"  camera 'Entrance' device key: {s.dev_device_key}")
        print("  40 members: 25 active, 6 expiring within a week, 6 expired, 3 paused")


async def create_gym(name: str, email: str, user_id: str, staff_name: str) -> None:
    db.configure()
    async with db.sessionmaker()() as session:
        gym = Gym(name=name)
        session.add(gym)
        await session.flush()
        session.add(Staff(gym_id=gym.id, user_id=uuid.UUID(user_id), email=email, name=staff_name, role="owner"))
        await _add_plans(session, gym)
        await _add_templates(session, gym)
        await session.commit()
        print(f"Created gym {name} ({gym.id}) owned by {email}")


async def create_camera(gym_id: str, name: str, role: str) -> None:
    db.configure()
    async with db.sessionmaker()() as session:
        key = new_device_key()
        cam = Camera(gym_id=uuid.UUID(gym_id), name=name, role=role, device_api_key_hash=hash_key(key), key_prefix=key[:10])
        session.add(cam)
        await session.commit()
        print(f"Camera {name} ({cam.id})\nDevice key (shown once): {key}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m app.manage", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed")
    s.add_argument("--reset", action="store_true")
    g = sub.add_parser("create-gym")
    g.add_argument("--name", required=True)
    g.add_argument("--email", required=True)
    g.add_argument("--user-id", required=True, help="the coach's Supabase auth user id (Authentication > Users)")
    g.add_argument("--staff-name", default="Owner")
    c = sub.add_parser("create-camera")
    c.add_argument("--gym-id", required=True)
    c.add_argument("--name", default="Entrance")
    c.add_argument("--role", default="entry", choices=["entry", "exit", "both"])
    j = sub.add_parser("run-job")
    j.add_argument("name")
    args = p.parse_args(argv)
    if args.cmd == "seed":
        asyncio.run(seed(args.reset))
    elif args.cmd == "create-gym":
        asyncio.run(create_gym(args.name, args.email, args.user_id, args.staff_name))
    elif args.cmd == "create-camera":
        asyncio.run(create_camera(args.gym_id, args.name, args.role))
    elif args.cmd == "run-job":
        from .jobs import run_job

        db.configure()
        print(asyncio.run(run_job(args.name)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
