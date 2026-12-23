import os
import tempfile
import uuid
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="gymgate-test-"))
os.environ.update(
    {
        "APP_ENV": "dev",
        # Set TEST_DATABASE_URL to run the suite against Postgres (needs the vector extension installed).
        "DATABASE_URL": os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{_tmp / 'test.db'}",
        "ENABLE_SCHEDULER": "false",
        "FACE_ENGINE": "dummy",
        "STORAGE_BACKEND": "local",
        "LOCAL_STORAGE_DIR": str(_tmp / "storage"),
        "NOTIFICATION_PROVIDER": "console",
        "JWT_SECRET": "test-secret-test-secret-test-secret-123",
        "PUBLIC_WEB_URL": "https://app.example",
    }
)

from app import db  # noqa: E402
from app.models import Base, Camera, Gym, Member, Plan, Staff  # noqa: E402
from app.auth import hash_key, issue_dev_token  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


def ist(y, mo, d, h=12, mi=0) -> datetime:
    """A gym-local (IST) wall-clock time as an aware datetime."""
    return datetime(y, mo, d, h, mi, tzinfo=IST)


@pytest.fixture
async def session():
    db.configure(os.environ["DATABASE_URL"])
    async with db.get_engine().begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with db.sessionmaker()() as s:
        yield s
    await db.get_engine().dispose()


@pytest.fixture
async def gym(session):
    g = Gym(
        name="Test Gym",
        timezone="Asia/Kolkata",
        opening_time=time(5, 30),
        closing_time=time(21, 30),
        working_days=[0, 1, 2, 3, 4, 5],
        upi_id="test@upi",
        upi_payee_name="Test Gym",
        reminder_days_before=3,
        grace_days=0,
        match_threshold=0.4,
        cooldown_minutes=10,
        max_visit_minutes=150,
        snapshot_retention_days=7,
    )
    session.add(g)
    await session.flush()
    session.add(Staff(gym_id=g.id, user_id=uuid.uuid4(), email="coach@test", name="Coach", role="owner"))
    await session.commit()
    return g


@pytest.fixture
async def plan(session, gym):
    p = Plan(gym_id=gym.id, name="Monthly", duration_days=30, price=1200)
    session.add(p)
    await session.commit()
    return p


@pytest.fixture
def make_member(session, gym):
    async def _make(name="Arjun Kumar", joined=date(2026, 1, 1), consent=True, phone="+919876543210"):
        m = Member(gym_id=gym.id, name=name, phone=phone, joined_on=joined, status="active", memberships=[])
        if consent:
            m.consent_given_at, m.consent_version = datetime.now(timezone.utc), "v1"
        session.add(m)
        await session.flush()
        return m

    return _make


DEVICE_KEY = "gg_test_device_key_123456"


@pytest.fixture
async def camera(session, gym):
    c = Camera(gym_id=gym.id, name="Entrance", role="entry", device_api_key_hash=hash_key(DEVICE_KEY), key_prefix="gg_test")
    session.add(c)
    await session.commit()
    return c


@pytest.fixture
async def client(session, gym):
    import httpx
    from sqlalchemy import select

    from app.main import create_app

    app = create_app()
    staff = await session.scalar(select(Staff).where(Staff.gym_id == gym.id))
    token = issue_dev_token(staff)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers={"Authorization": f"Bearer {token}"}
    ) as c:
        yield c
