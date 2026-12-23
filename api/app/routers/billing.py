import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import Principal, current_principal
from ..db import get_session, utcnow
from ..models import Member, Payment, Plan
from ..serializers import membership_dict, payment_dict, plan_dict, status_dict
from ..services.audit import audit
from ..services.membership import record_payment
from ..services.timeutil import day_bounds, local_today
from .members import get_member

router = APIRouter(tags=["billing"])


class PlanIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    duration_days: int = Field(ge=1, le=1100)
    price: float = Field(ge=0)
    active: bool = True


class PlanPatch(BaseModel):
    name: str | None = None
    duration_days: int | None = Field(default=None, ge=1, le=1100)
    price: float | None = Field(default=None, ge=0)
    active: bool | None = None


@router.get("/plans")
async def list_plans(p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    rows = (await session.scalars(select(Plan).where(Plan.gym_id == p.gym.id).order_by(Plan.duration_days))).all()
    return [plan_dict(x) for x in rows]


@router.post("/plans", status_code=201)
async def create_plan(body: PlanIn, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    plan = Plan(gym_id=p.gym.id, **body.model_dump())
    session.add(plan)
    await session.commit()
    return plan_dict(plan)


@router.patch("/plans/{plan_id}")
async def update_plan(
    plan_id: uuid.UUID, body: PlanPatch, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)
):
    plan = await session.get(Plan, plan_id)
    if plan is None or plan.gym_id != p.gym.id:
        raise HTTPException(404, "plan not found")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(plan, k, v)
    await session.commit()
    return plan_dict(plan)


class PaymentCreate(BaseModel):
    member_id: uuid.UUID
    amount: float = Field(ge=0)
    method: str = Field(pattern="^(cash|upi|other)$")
    plan_id: uuid.UUID | None = None
    duration_days: int | None = Field(default=None, ge=1, le=1100)
    start_date: date | None = None
    reference: str | None = None


@router.post("/payments", status_code=201)
async def create_payment(body: PaymentCreate, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    """Recording a payment with a plan (or a number of days) extends the membership."""
    member = await get_member(session, p, body.member_id)
    plan = None
    if body.plan_id:
        plan = await session.get(Plan, body.plan_id)
        if plan is None or plan.gym_id != p.gym.id:
            raise HTTPException(422, "unknown plan")
    now = utcnow()
    payment, membership = await record_payment(
        session, p.gym, member, amount=body.amount, method=body.method, plan=plan, duration_days=body.duration_days,
        start_date=body.start_date, reference=body.reference, staff=p.staff, now=now,
    )
    await audit(session, p.gym, p.actor, "payment.create", "payment", payment.id, {"amount": body.amount})
    await session.commit()
    return {
        "payment": payment_dict(payment, member.name),
        "membership": membership_dict(membership) if membership else None,
        "status": status_dict(member, p.gym, now),
    }


@router.get("/payments")
async def list_payments(
    start: date | None = None, end: date | None = None, p: Principal = Depends(current_principal),
    session: AsyncSession = Depends(get_session),
):
    today = local_today(p.gym, utcnow())
    start = start or today - timedelta(days=30)
    end = end or today
    lo, _ = day_bounds(p.gym, start)
    _, hi = day_bounds(p.gym, end)
    rows = await session.execute(
        select(Payment, Member.name)
        .join(Member, Member.id == Payment.member_id)
        .where(Payment.gym_id == p.gym.id, Payment.paid_at >= lo, Payment.paid_at < hi)
        .order_by(Payment.paid_at.desc())
    )
    return [payment_dict(pay, name) for pay, name in rows]


@router.get("/payments/summary")
async def payments_summary(p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    now = utcnow()
    today = local_today(p.gym, now)
    t0, t1 = day_bounds(p.gym, today)
    m0, _ = day_bounds(p.gym, today.replace(day=1))

    async def total(lo, hi):
        return float(
            await session.scalar(
                select(func.coalesce(func.sum(Payment.amount), 0)).where(
                    Payment.gym_id == p.gym.id, Payment.paid_at >= lo, Payment.paid_at < hi
                )
            )
        )

    members = (
        await session.scalars(select(Member).where(Member.gym_id == p.gym.id, Member.status != "archived"))
    ).all()
    dues = []
    for m in members:
        st = status_dict(m, p.gym, now)
        if st["status"] in ("expiring_soon", "in_grace", "expired"):
            dues.append({"member_id": str(m.id), "name": m.name, "phone": m.phone, **st})
    dues.sort(key=lambda d: d["days_left"] if d["days_left"] is not None else 0)
    return {
        "today_total": await total(t0, t1),
        "month_total": await total(m0, t1),
        "dues": dues,
    }
