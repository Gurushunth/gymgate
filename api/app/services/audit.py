from sqlalchemy.ext.asyncio import AsyncSession

from ..models import AuditLog, Gym


async def audit(
    session: AsyncSession, gym: Gym, actor: str, action: str, entity: str | None = None, entity_id=None,
    detail: dict | None = None,
) -> None:
    session.add(
        AuditLog(
            gym_id=gym.id,
            actor=actor,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id else None,
            detail=detail,
        )
    )


CONSENT_VERSION = "v1"
CONSENT_TEXT = (
    "I agree that {gym} may record my face as a numerical template (not a photo) to mark my attendance "
    "automatically at the entrance, and may send me membership and progress messages on WhatsApp. "
    "I can ask the gym to delete my face data at any time."
)


def normalize_phone(raw: str, default_cc: str = "91") -> str:
    """'98765 43210', '098765-43210', '+91 98765 43210' -> '+919876543210'."""
    digits = "".join(ch for ch in raw if ch.isdigit())
    if raw.strip().startswith("+"):
        return "+" + digits
    if digits.startswith("0"):
        digits = digits.lstrip("0")
    if len(digits) == 10:
        return f"+{default_cc}{digits}"
    if len(digits) == 12 and digits.startswith(default_cc):
        return "+" + digits
    raise ValueError("enter a 10-digit mobile number")
