from datetime import date

import pytest
from sqlalchemy import select

from app.models import Notification
from app.services import notifications
from app.services.membership import record_payment
from app.services.reminders import reminder_kind, run_reminders

from .conftest import ist


@pytest.mark.parametrize(
    "days_left, status, kind",
    [(5, "active", None), (3, "expiring_soon", "pre_expiry"), (1, "expiring_soon", "pre_expiry"),
     (0, "expiring_soon", "expiry_day"), (-1, "expired", "post_expiry"), (-7, "expired", "post_expiry"),
     (-8, "expired", None), (2, "paused", None)],
)
def test_reminder_kind(days_left, status, kind):
    assert reminder_kind(days_left, status, 3) == kind


async def test_reminders_sent_once_per_stage(session, gym, plan, make_member):
    m = await make_member()
    # Membership Nov 19 - Dec 18 inclusive
    await record_payment(session, gym, m, amount=1200, method="cash", plan=plan, start_date=date(2026, 11, 19),
                         now=ist(2026, 11, 19, 9))
    assert await run_reminders(session, gym, ist(2026, 12, 14, 9)) == 0  # 4 days left
    assert await run_reminders(session, gym, ist(2026, 12, 15, 9)) == 1  # 3 days left
    assert await run_reminders(session, gym, ist(2026, 12, 16, 9)) == 0  # already sent pre-expiry
    assert await run_reminders(session, gym, ist(2026, 12, 18, 9)) == 1  # expiry day
    assert await run_reminders(session, gym, ist(2026, 12, 19, 9)) == 1  # after expiry
    assert await run_reminders(session, gym, ist(2026, 12, 20, 9)) == 0
    rows = (await session.scalars(select(Notification).order_by(Notification.created_at))).all()
    assert [r.template_name for r in rows] == ["payment_reminder", "payment_reminder", "membership_expired"]
    assert rows[0].payload["amount"] == "1,200" and rows[0].payload["link"].startswith("https://app.example/pay/")


async def test_renewal_stops_reminders(session, gym, plan, make_member):
    m = await make_member()
    await record_payment(session, gym, m, amount=1200, method="cash", plan=plan, start_date=date(2026, 11, 19),
                         now=ist(2026, 11, 19, 9))
    await record_payment(session, gym, m, amount=1200, method="upi", plan=plan, now=ist(2026, 12, 14, 9))
    assert await run_reminders(session, gym, ist(2026, 12, 15, 9)) == 0


class FlakyProvider:
    def __init__(self, fail_times):
        self.fail_times, self.calls = fail_times, 0

    async def send(self, n):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("network down")
        return "wamid.TEST"


async def test_send_due_retries_with_backoff(session, gym, make_member):
    m = await make_member()
    now = ist(2026, 12, 15, 9)
    n = await notifications.queue(session, gym, m, "welcome", {"name": "Arjun", "gym_name": "Test Gym"}, now=now)
    p = FlakyProvider(fail_times=1)
    assert await notifications.send_due(session, now, provider=p) == 0
    assert n.status == "queued" and n.attempts == 1 and n.scheduled_for > now
    assert await notifications.send_due(session, now, provider=p) == 0  # not due yet
    assert await notifications.send_due(session, n.scheduled_for, provider=p) == 1
    assert n.status == "sent" and n.provider_message_id == "wamid.TEST"


async def test_webhook_updates_status(session, gym, make_member):
    m = await make_member()
    n = await notifications.queue(session, gym, m, "welcome", {"name": "A", "gym_name": "G"}, now=ist(2026, 12, 15, 9))
    n.status, n.provider_message_id = "sent", "wamid.X"
    body = {"entry": [{"changes": [{"value": {"statuses": [{"id": "wamid.X", "status": "delivered"}]}}]}]}
    assert await notifications.apply_status_webhook(session, body) == 1
    assert n.status == "delivered"
    body["entry"][0]["changes"][0]["value"]["statuses"][0]["status"] = "sent"  # out-of-order update
    await notifications.apply_status_webhook(session, body)
    assert n.status == "delivered"


def test_whatsapp_payload_shape(monkeypatch):
    from app.config import get_settings
    from app.models import Notification as N

    s = get_settings()
    monkeypatch.setattr(s, "whatsapp_token", "t")
    monkeypatch.setattr(s, "whatsapp_phone_number_id", "123")
    p = notifications.WhatsAppCloudProvider()
    body = p.build(N(template_name="payment_reminder", to_phone="+919876543210",
                     payload={"name": "Arjun", "days_left": 3, "amount": "1,200", "link": "https://x/pay/t"}))
    assert body["to"] == "919876543210"
    params = body["template"]["components"][0]["parameters"]
    assert [x["text"] for x in params] == ["Arjun", "3", "1,200", "https://x/pay/t"]
    assert p.url.endswith("/123/messages")
