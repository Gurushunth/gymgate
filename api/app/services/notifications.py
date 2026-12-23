"""WhatsApp messages: templates, a queue in the notifications table, and pluggable providers.

ConsoleProvider (default) only logs, so development never messages real people.
WhatsAppCloudProvider sends pre-approved templates through Meta's WhatsApp Business Cloud API.
"""

import logging
import uuid
from datetime import datetime, timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import Gym, Member, Notification

log = logging.getLogger("gymgate.notifications")

# Body parameters in order. Create templates with exactly these {{1}}, {{2}}... slots in WhatsApp Manager.
TEMPLATES: dict[str, dict] = {
    "welcome": {
        "params": ["name", "gym_name"],
        "text": "Hi {name}, welcome to {gym_name}! Just walk in, the camera checks you in automatically.",
    },
    "payment_reminder": {
        "params": ["name", "days_left", "amount", "link"],
        "text": "Hi {name}, your membership ends in {days_left} day(s). Renew for Rs {amount} here: {link}",
    },
    "membership_expired": {
        "params": ["name", "gym_name", "link"],
        "text": "Hi {name}, your {gym_name} membership has ended. Renew any time here: {link}",
    },
    "monthly_report": {
        "params": ["name", "month", "link"],
        "text": "Hi {name}, your {month} progress report is ready: {link}",
    },
    "plan_assigned": {
        "params": ["name", "link"],
        "text": "Hi {name}, your coach has shared your workout and diet plan: {link}",
    },
}

MAX_ATTEMPTS = 5


def render(template_name: str, payload: dict) -> str:
    t = TEMPLATES[template_name]
    return t["text"].format(**{k: payload.get(k, "") for k in t["params"]})


def format_inr(amount: float) -> str:
    """Indian digit grouping: 150000 -> 1,50,000."""
    rupees = int(round(float(amount)))
    s = str(abs(rupees))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if rupees < 0 else "") + s


class ProviderError(Exception):
    pass


class ConsoleProvider:
    name = "console"

    async def send(self, n: Notification) -> str:
        log.info("[whatsapp:console] to=%s template=%s | %s", n.to_phone, n.template_name, render(n.template_name, n.payload))
        return f"console-{uuid.uuid4().hex[:12]}"


class WhatsAppCloudProvider:
    name = "whatsapp"

    def __init__(self):
        s = get_settings()
        if not (s.whatsapp_token and s.whatsapp_phone_number_id):
            raise RuntimeError("NOTIFICATION_PROVIDER=whatsapp needs WHATSAPP_TOKEN and WHATSAPP_PHONE_NUMBER_ID")
        self.url = f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}/messages"
        self.token = s.whatsapp_token
        self.lang = s.whatsapp_template_language

    def build(self, n: Notification) -> dict:
        params = TEMPLATES[n.template_name]["params"]
        return {
            "messaging_product": "whatsapp",
            "to": n.to_phone.lstrip("+"),
            "type": "template",
            "template": {
                "name": n.template_name,
                "language": {"code": self.lang},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": str(n.payload.get(p, ""))} for p in params],
                    }
                ],
            },
        }

    async def send(self, n: Notification) -> str:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(self.url, json=self.build(n), headers={"Authorization": f"Bearer {self.token}"})
        if r.status_code >= 400:
            raise ProviderError(f"{r.status_code}: {r.text[:300]}")
        return r.json()["messages"][0]["id"]


_provider = None


def get_provider():
    global _provider
    if _provider is None:
        _provider = WhatsAppCloudProvider() if get_settings().notification_provider == "whatsapp" else ConsoleProvider()
    return _provider


def set_provider(p) -> None:
    global _provider
    _provider = p


async def queue(
    session: AsyncSession,
    gym: Gym,
    member: Member,
    template_name: str,
    payload: dict,
    *,
    now: datetime,
    dedupe_key: str | None = None,
) -> Notification | None:
    """Queue a message. Returns None if a message with the same dedupe_key already exists."""
    if template_name not in TEMPLATES:
        raise ValueError(f"unknown template {template_name}")
    if dedupe_key and await session.scalar(
        select(Notification.id).where(Notification.gym_id == gym.id, Notification.dedupe_key == dedupe_key)
    ):
        return None
    n = Notification(
        gym_id=gym.id,
        member_id=member.id,
        template_name=template_name,
        payload=payload,
        to_phone=member.phone,
        dedupe_key=dedupe_key,
        scheduled_for=now,
        status="queued",
    )
    session.add(n)
    await session.flush()
    return n


async def send_due(session: AsyncSession, now: datetime, provider=None, limit: int = 50) -> int:
    provider = provider or get_provider()
    due = (
        await session.scalars(
            select(Notification)
            .where(Notification.status == "queued", Notification.scheduled_for <= now)
            .order_by(Notification.scheduled_for)
            .limit(limit)
        )
    ).all()
    sent = 0
    for n in due:
        n.attempts += 1
        try:
            n.provider_message_id = await provider.send(n)
            n.status, n.sent_at, n.error = "sent", now, None
            sent += 1
        except Exception as e:  # noqa: BLE001
            n.error = str(e)[:500]
            if n.attempts >= MAX_ATTEMPTS:
                n.status = "failed"
            else:
                n.scheduled_for = now + timedelta(minutes=2**n.attempts)
            log.warning("notification %s failed (attempt %s): %s", n.id, n.attempts, e)
    await session.flush()
    return sent


STATUS_ORDER = {"queued": 0, "sent": 1, "delivered": 2, "read": 3, "failed": 4}


async def apply_status_webhook(session: AsyncSession, body: dict) -> int:
    """Update delivery status from a WhatsApp webhook payload."""
    updated = 0
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for st in change.get("value", {}).get("statuses", []):
                n = await session.scalar(select(Notification).where(Notification.provider_message_id == st.get("id")))
                new = st.get("status")
                if n is None or new not in STATUS_ORDER:
                    continue
                if new == "failed":
                    n.status = "failed"
                    errs = st.get("errors") or [{}]
                    n.error = str(errs[0].get("title") or errs[0])[:500]
                elif STATUS_ORDER[new] > STATUS_ORDER.get(n.status, 0):
                    n.status = new
                updated += 1
    await session.flush()
    return updated
