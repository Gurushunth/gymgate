import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import Principal, current_principal
from ..db import get_session, utcnow
from ..models import DietTemplate, Member, MemberAssignment, WorkoutTemplate
from ..serializers import diet_dict, workout_dict
from ..services import notifications, tokens
from ..services.timeutil import local_today

router = APIRouter(prefix="/programs", tags=["programs"])


class Exercise(BaseModel):
    name: str
    sets: int | None = None
    reps: str | None = None
    rest_sec: int | None = None
    notes: str | None = None


class WorkoutDay(BaseModel):
    day: str
    exercises: list[Exercise] = []


class WorkoutIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    split_type: str = "Custom"
    level: str | None = None
    days: list[WorkoutDay] = []


class Meal(BaseModel):
    meal: str
    time: str | None = None
    items: list[str] = []
    notes: str | None = None


class DietIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    diet_type: str = Field(pattern="^(veg|non-veg|eggetarian|vegan)$")
    calorie_target: int | None = Field(default=None, ge=800, le=6000)
    meals: list[Meal] = []


async def _usage(session, gym_id, col) -> dict:
    rows = await session.execute(
        select(col, func.count())
        .where(MemberAssignment.gym_id == gym_id, MemberAssignment.active, col.is_not(None))
        .group_by(col)
    )
    return {k: v for k, v in rows.all()}


@router.get("/workouts")
async def list_workouts(p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    rows = (await session.scalars(select(WorkoutTemplate).where(WorkoutTemplate.gym_id == p.gym.id).order_by(WorkoutTemplate.name))).all()
    usage = await _usage(session, p.gym.id, MemberAssignment.workout_template_id)
    return [workout_dict(t) | {"assigned": usage.get(t.id, 0)} for t in rows]


@router.get("/diets")
async def list_diets(p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    rows = (await session.scalars(select(DietTemplate).where(DietTemplate.gym_id == p.gym.id).order_by(DietTemplate.name))).all()
    usage = await _usage(session, p.gym.id, MemberAssignment.diet_template_id)
    return [diet_dict(t) | {"assigned": usage.get(t.id, 0)} for t in rows]


@router.post("/workouts", status_code=201)
async def create_workout(body: WorkoutIn, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    t = WorkoutTemplate(gym_id=p.gym.id, **body.model_dump())
    session.add(t)
    await session.commit()
    return workout_dict(t)


@router.post("/diets", status_code=201)
async def create_diet(body: DietIn, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    t = DietTemplate(gym_id=p.gym.id, **body.model_dump())
    session.add(t)
    await session.commit()
    return diet_dict(t)


async def _get(session, model, p: Principal, tid):
    t = await session.get(model, tid)
    if t is None or t.gym_id != p.gym.id:
        raise HTTPException(404, "template not found")
    return t


@router.put("/workouts/{tid}")
async def update_workout(tid: uuid.UUID, body: WorkoutIn, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    t = await _get(session, WorkoutTemplate, p, tid)
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    await session.commit()
    return workout_dict(t)


@router.put("/diets/{tid}")
async def update_diet(tid: uuid.UUID, body: DietIn, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    t = await _get(session, DietTemplate, p, tid)
    for k, v in body.model_dump().items():
        setattr(t, k, v)
    await session.commit()
    return diet_dict(t)


@router.delete("/workouts/{tid}", status_code=204)
async def delete_workout(tid: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    await session.delete(await _get(session, WorkoutTemplate, p, tid))
    await session.commit()


@router.delete("/diets/{tid}", status_code=204)
async def delete_diet(tid: uuid.UUID, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    await session.delete(await _get(session, DietTemplate, p, tid))
    await session.commit()


class AssignIn(BaseModel):
    member_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    workout_template_id: uuid.UUID | None = None
    diet_template_id: uuid.UUID | None = None
    start_date: date | None = None
    notify: bool = False


@router.post("/assign")
async def assign(body: AssignIn, p: Principal = Depends(current_principal), session: AsyncSession = Depends(get_session)):
    if not body.workout_template_id and not body.diet_template_id:
        raise HTTPException(422, "pick a workout or a diet")
    if body.workout_template_id:
        await _get(session, WorkoutTemplate, p, body.workout_template_id)
    if body.diet_template_id:
        await _get(session, DietTemplate, p, body.diet_template_id)
    now = utcnow()
    start = body.start_date or local_today(p.gym, now)
    members = (
        await session.scalars(select(Member).where(Member.gym_id == p.gym.id, Member.id.in_(body.member_ids)))
    ).all()
    for m in members:
        for kind, tid in (("workout", body.workout_template_id), ("diet", body.diet_template_id)):
            if not tid:
                continue
            await session.execute(
                update(MemberAssignment)
                .where(MemberAssignment.member_id == m.id, MemberAssignment.kind == kind, MemberAssignment.active)
                .values(active=False)
            )
            session.add(
                MemberAssignment(
                    gym_id=p.gym.id,
                    member_id=m.id,
                    kind=kind,
                    workout_template_id=tid if kind == "workout" else None,
                    diet_template_id=tid if kind == "diet" else None,
                    start_date=start,
                )
            )
        if body.notify:
            tok = await tokens.create_token(session, p.gym, m, "plan", now=now)
            await notifications.queue(
                session, p.gym, m, "plan_assigned", {"name": m.name.split()[0], "link": tokens.link_for(tok)}, now=now
            )
    await session.commit()
    return {"assigned": len(members)}
