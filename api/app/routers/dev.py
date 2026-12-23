"""Development-only helpers. Mounted only when APP_ENV=dev."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import Principal, current_principal, issue_dev_token
from ..config import get_settings
from ..db import get_session
from ..jobs import PER_GYM_JOBS, run_job
from ..models import Gym, Staff
from ..serializers import gym_dict, staff_dict

router = APIRouter(prefix="/dev", tags=["dev"])


class LoginIn(BaseModel):
    email: str
    password: str


@router.post("/login")
async def dev_login(body: LoginIn, session: AsyncSession = Depends(get_session)):
    s = get_settings()
    if body.email.strip().lower() != s.dev_coach_email.lower() or body.password != s.dev_coach_password:
        raise HTTPException(401, "Wrong email or password")
    staff = await session.scalar(select(Staff).where(Staff.email == s.dev_coach_email))
    if staff is None:
        raise HTTPException(409, "No dev coach yet. Run: python -m app.seed")
    gym = await session.get(Gym, staff.gym_id)
    return {"access_token": issue_dev_token(staff), "staff": staff_dict(staff), "gym": gym_dict(gym)}


@router.post("/jobs/{name}")
async def trigger_job(name: str, _: Principal = Depends(current_principal)):
    if name not in PER_GYM_JOBS and name != "send_notifications":
        raise HTTPException(404, f"jobs: {', '.join([*PER_GYM_JOBS, 'send_notifications'])}")
    return {"job": name, "result": await run_job(name)}
