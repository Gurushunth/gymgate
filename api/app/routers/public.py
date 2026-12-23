"""No-login endpoints: member token pages, signed file downloads and the WhatsApp webhook."""

import hashlib
import hmac
import json
from urllib.parse import quote, urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_session, utcnow
from ..models import Gym, Member, Plan
from ..serializers import diet_dict, workout_dict
from ..services.membership import status_for
from ..services.notifications import apply_status_webhook
from ..services.queries import active_assignments
from ..services.storage import LocalStorage, get_storage
from ..services.tokens import resolve_token

router = APIRouter(tags=["public"])


def upi_uri(upi_id: str, payee: str, amount: float, note: str) -> str:
    params = {"pa": upi_id, "pn": payee, "am": f"{amount:.2f}", "cu": "INR", "tn": note[:50]}
    return "upi://pay?" + urlencode(params, quote_via=quote)


async def _token(session, token: str, purpose: str):
    tok = await resolve_token(session, token, purpose, utcnow())
    if tok is None:
        raise HTTPException(404, "This link has expired or is not valid. Ask your gym for a new one.")
    member = await session.get(Member, tok.member_id)
    gym = await session.get(Gym, tok.gym_id)
    return tok, member, gym


@router.get("/public/pay/{token}")
async def pay_page(token: str, session: AsyncSession = Depends(get_session)):
    tok, member, gym = await _token(session, token, "pay")
    st = status_for(member, gym, utcnow())
    amount = float(tok.amount or 0)
    plan = None
    plan_id = (tok.data or {}).get("plan_id")
    if plan_id:
        import uuid

        plan = await session.get(Plan, uuid.UUID(plan_id))
    note = f"{gym.name} - {member.name}"
    return {
        "gym_name": gym.name,
        "gym_phone": gym.phone,
        "member_name": member.name.split()[0],
        "amount": amount,
        "plan_name": plan.name if plan else st.plan_name,
        "membership_status": st.status,
        "end_date": st.end_date.isoformat() if st.end_date else None,
        "upi_id": gym.upi_id,
        "payee_name": gym.upi_payee_name or gym.name,
        "upi_uri": upi_uri(gym.upi_id, gym.upi_payee_name or gym.name, amount, note) if gym.upi_id and amount else None,
        "note": note,
        "expires_at": tok.expires_at.isoformat(),
    }


@router.get("/public/plan/{token}")
async def plan_page(token: str, session: AsyncSession = Depends(get_session)):
    _, member, gym = await _token(session, token, "plan")
    workout, diet, _ = await active_assignments(session, gym, member.id)
    return {
        "gym_name": gym.name,
        "member_name": member.name.split()[0],
        "workout": workout_dict(workout) if workout else None,
        "diet": diet_dict(diet) if diet else None,
    }


@router.get("/public/report/{token}")
async def report_meta(token: str, session: AsyncSession = Depends(get_session)):
    tok, member, gym = await _token(session, token, "report")
    return {
        "gym_name": gym.name,
        "member_name": member.name.split()[0],
        "month": (tok.data or {}).get("month"),
        "download_url": f"{get_settings().public_api_url.rstrip('/')}/api/v1/public/report/{token}/pdf",
    }


@router.get("/public/report/{token}/pdf")
async def report_pdf(token: str, session: AsyncSession = Depends(get_session)):
    tok, member, _ = await _token(session, token, "report")
    path = (tok.data or {}).get("report_path")
    if not path:
        raise HTTPException(404, "report not found")
    try:
        pdf = await get_storage().get(path)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(404, "report not found") from e
    month = (tok.data or {}).get("month", "report")
    return Response(
        pdf, media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{member.name.split()[0]}-{month}.pdf"'},
    )


@router.get("/files/{path:path}")
async def signed_file(path: str, exp: int = Query(...), sig: str = Query(...)):
    storage = get_storage()
    if not isinstance(storage, LocalStorage) or not storage.verify(path, exp, sig):
        raise HTTPException(403, "link expired")
    try:
        data = await storage.get(path)
    except FileNotFoundError as e:
        raise HTTPException(404, "not found") from e
    media = "application/pdf" if path.endswith(".pdf") else "image/jpeg"
    return Response(data, media_type=media, headers={"Cache-Control": "private, max-age=300"})


# ---------------- WhatsApp webhook ----------------


@router.get("/webhooks/whatsapp")
async def whatsapp_verify(
    mode: str = Query(alias="hub.mode"), token: str = Query(alias="hub.verify_token"),
    challenge: str = Query(alias="hub.challenge"),
):
    s = get_settings()
    if mode == "subscribe" and s.whatsapp_verify_token and hmac.compare_digest(token, s.whatsapp_verify_token):
        return PlainTextResponse(challenge)
    raise HTTPException(403, "verification failed")


@router.post("/webhooks/whatsapp")
async def whatsapp_webhook(request: Request, session: AsyncSession = Depends(get_session)):
    raw = await request.body()
    secret = get_settings().whatsapp_app_secret
    if secret:
        expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, request.headers.get("X-Hub-Signature-256", "")):
            raise HTTPException(403, "bad signature")
    updated = await apply_status_webhook(session, json.loads(raw or b"{}"))
    await session.commit()
    return {"updated": updated}
