from datetime import date, timedelta

import pytest

from app.models import Alert, Membership
from app.services.audit import normalize_phone
from app.services.membership import compute_status, next_start_date, record_payment, resume_member
from app.services.notifications import format_inr

from .conftest import ist

TODAY = date(2026, 12, 15)


class FakeMember:
    def __init__(self, status="active", paused_on=None):
        self.status, self.paused_on, self.memberships = status, paused_on, []


def ms(start, end, amount=1200):
    return Membership(start_date=start, end_date=end, amount=amount, plan=None, plan_id=None)


@pytest.mark.parametrize(
    "end_offset, grace, expected",
    [
        (20, 0, "active"),
        (4, 0, "active"),
        (3, 0, "expiring_soon"),
        (0, 0, "expiring_soon"),  # last day still counts as covered
        (-1, 0, "expired"),
        (-1, 2, "in_grace"),
        (-2, 2, "in_grace"),
        (-3, 2, "expired"),
    ],
)
def test_status_by_days_left(end_offset, grace, expected):
    end = TODAY + timedelta(days=end_offset)
    st = compute_status(FakeMember(), [ms(end - timedelta(days=29), end)], TODAY, 3, grace)
    assert st.status == expected
    assert st.days_left == end_offset


def test_no_membership_and_paused_and_upcoming():
    assert compute_status(FakeMember(), [], TODAY).status == "none"
    assert not compute_status(FakeMember(), [], TODAY).allowed
    paused = compute_status(FakeMember("paused"), [ms(TODAY, TODAY + timedelta(days=29))], TODAY)
    assert paused.status == "paused" and not paused.allowed
    future = compute_status(FakeMember(), [ms(TODAY + timedelta(days=2), TODAY + timedelta(days=31))], TODAY)
    assert future.status == "upcoming" and future.allowed
    assert compute_status(FakeMember("archived"), [], TODAY).status == "archived"


def test_renewal_continues_from_current_end():
    current = ms(TODAY - timedelta(days=20), TODAY + timedelta(days=9))
    assert next_start_date([current], TODAY) == TODAY + timedelta(days=10)
    lapsed = ms(TODAY - timedelta(days=40), TODAY - timedelta(days=11))
    assert next_start_date([lapsed], TODAY) == TODAY


async def test_record_payment_extends_and_resolves_alerts(session, gym, plan, make_member):
    m = await make_member()
    now = ist(2026, 12, 15, 10)
    _, first = await record_payment(session, gym, m, amount=1200, method="cash", plan=plan, now=now)
    assert first.start_date == date(2026, 12, 15) and first.end_date == date(2027, 1, 13)
    alert = Alert(gym_id=gym.id, type="expired_member", member_id=m.id, status="open")
    session.add(alert)
    await session.flush()
    _, second = await record_payment(session, gym, m, amount=1200, method="upi", plan=plan, now=now)
    assert second.start_date == date(2027, 1, 14)
    assert alert.status == "resolved" and alert.resolution == "payment_collected"


def test_resume_extends_by_paused_days():
    m = FakeMember("paused", paused_on=TODAY - timedelta(days=10))
    current = ms(TODAY - timedelta(days=15), TODAY + timedelta(days=14))
    m.memberships = [current]
    assert resume_member(m, TODAY) == 10
    assert current.end_date == TODAY + timedelta(days=24) and m.status == "active"


@pytest.mark.parametrize(
    "raw, out",
    [("98765 43210", "+919876543210"), ("098765-43210", "+919876543210"), ("+91 98765 43210", "+919876543210"),
     ("919876543210", "+919876543210")],
)
def test_normalize_phone(raw, out):
    assert normalize_phone(raw) == out


def test_normalize_phone_rejects_short():
    with pytest.raises(ValueError):
        normalize_phone("12345")


@pytest.mark.parametrize("n, s", [(999, "999"), (1200, "1,200"), (150000, "1,50,000"), (12345678, "1,23,45,678")])
def test_format_inr(n, s):
    assert format_inr(n) == s
