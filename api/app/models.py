"""ORM models. Keep in sync with supabase/migrations (tests/test_migration_matches_models.py checks columns)."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    Date,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, EmbeddingType, JSONType, UTCDateTime, utcnow


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, primary_key=True, default=uuid.uuid4)


def _gym_fk() -> Mapped[uuid.UUID]:
    return mapped_column(Uuid, ForeignKey("gyms.id", ondelete="CASCADE"), index=True)


def _created() -> Mapped[datetime]:
    return mapped_column(UTCDateTime, default=utcnow)


class Gym(Base):
    __tablename__ = "gyms"
    id: Mapped[uuid.UUID] = _id()
    name: Mapped[str] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(20))
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata")
    opening_time: Mapped[time] = mapped_column(Time, default=time(5, 30))
    closing_time: Mapped[time] = mapped_column(Time, default=time(22, 0))
    # 0 = Monday ... 6 = Sunday
    working_days: Mapped[list] = mapped_column(JSONType, default=lambda: [0, 1, 2, 3, 4, 5])
    upi_id: Mapped[str | None] = mapped_column(String(100))
    upi_payee_name: Mapped[str | None] = mapped_column(String(100))
    reminder_days_before: Mapped[int] = mapped_column(Integer, default=3)
    grace_days: Mapped[int] = mapped_column(Integer, default=0)
    match_threshold: Mapped[float] = mapped_column(Float, default=0.40)
    cooldown_minutes: Mapped[int] = mapped_column(Integer, default=10)
    max_visit_minutes: Mapped[int] = mapped_column(Integer, default=150)
    snapshot_retention_days: Mapped[int] = mapped_column(Integer, default=7)
    created_at: Mapped[datetime] = _created()


class Staff(Base):
    __tablename__ = "staff"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    # Supabase auth.users.id
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, unique=True)
    email: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20), default="owner")  # owner | coach
    created_at: Mapped[datetime] = _created()


class Member(Base):
    __tablename__ = "members"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(20))  # E.164, e.g. +919876543210
    gender: Mapped[str | None] = mapped_column(String(20))
    dob: Mapped[date | None] = mapped_column(Date)
    photo_path: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | paused | archived
    paused_on: Mapped[date | None] = mapped_column(Date)
    joined_on: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    consent_given_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    consent_version: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = _created()

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="member", order_by="Membership.end_date", lazy="selectin"
    )


class FaceEmbedding(Base):
    __tablename__ = "face_embeddings"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    member_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"), index=True)
    embedding: Mapped[list] = mapped_column(EmbeddingType)
    model_name: Mapped[str] = mapped_column(String(60))
    quality_score: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = _created()


class EmbeddingTombstone(Base):
    """Lets edge devices learn which embeddings were deleted, without keeping any biometric data."""

    __tablename__ = "embedding_tombstones"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    embedding_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    deleted_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class Plan(Base):
    __tablename__ = "plans"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    name: Mapped[str] = mapped_column(String(80))
    duration_days: Mapped[int] = mapped_column(Integer)
    price: Mapped[float] = mapped_column(Numeric(10, 2))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _created()


class Membership(Base):
    __tablename__ = "memberships"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    member_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"), index=True)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("plans.id", ondelete="SET NULL"))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)  # inclusive
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = _created()

    member: Mapped[Member] = relationship(back_populates="memberships")
    plan: Mapped[Plan | None] = relationship(lazy="selectin")


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    member_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"), index=True)
    membership_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("memberships.id", ondelete="SET NULL"))
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    method: Mapped[str] = mapped_column(String(20))  # cash | upi | other
    reference: Mapped[str | None] = mapped_column(String(120))
    paid_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("staff.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created()


class Camera(Base):
    __tablename__ = "cameras"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(10), default="entry")  # entry | exit | both
    # [[x1, y1], [x2, y2]] in pixels; informational copy of the edge config
    line: Mapped[list | None] = mapped_column(JSONType)
    device_api_key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    key_prefix: Mapped[str] = mapped_column(String(16))
    last_heartbeat_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    last_heartbeat: Mapped[dict | None] = mapped_column(JSONType)
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = _created()


class AttendanceEvent(Base):
    __tablename__ = "attendance_events"
    __table_args__ = (UniqueConstraint("gym_id", "client_event_id"),)
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    client_event_id: Mapped[str] = mapped_column(String(64))
    camera_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("cameras.id", ondelete="SET NULL"))
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("members.id", ondelete="SET NULL"), index=True
    )
    # entry | exit | unknown_entry | line_in | line_out
    event_type: Mapped[str] = mapped_column(String(20))
    occurred_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    confidence: Mapped[float | None] = mapped_column(Float)
    track_id: Mapped[str | None] = mapped_column(String(40))
    snapshot_path: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="edge")  # edge | manual | simulator
    # What the server did with it: opened_visit | closed_visit | duplicate | alert | counted | ignored
    outcome: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = _created()


class Visit(Base):
    __tablename__ = "visits"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    member_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"), index=True)
    check_in_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    check_out_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    # exit_detected | auto_timeout | closing_time | manual
    closed_by: Mapped[str | None] = mapped_column(String(20))
    created_at: Mapped[datetime] = _created()


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    type: Mapped[str] = mapped_column(String(20))  # unknown_face | expired_member | camera_offline
    member_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("members.id", ondelete="SET NULL"))
    event_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("attendance_events.id", ondelete="SET NULL"))
    camera_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("cameras.id", ondelete="SET NULL"))
    snapshot_path: Mapped[str | None] = mapped_column(Text)
    detail: Mapped[dict | None] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # open | acknowledged | resolved
    # enrolled_member | guest | false_alarm | payment_collected | dismissed | auto_resolved
    resolution: Mapped[str | None] = mapped_column(String(30))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("staff.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    resolved_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class WorkoutTemplate(Base):
    __tablename__ = "workout_templates"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    name: Mapped[str] = mapped_column(String(80))
    split_type: Mapped[str] = mapped_column(String(40))
    level: Mapped[str | None] = mapped_column(String(20))
    # [{"day": "Push", "exercises": [{"name": "Bench press", "sets": 4, "reps": "8-10", "rest_sec": 90}]}]
    days: Mapped[list] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = _created()


class DietTemplate(Base):
    __tablename__ = "diet_templates"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    name: Mapped[str] = mapped_column(String(80))
    diet_type: Mapped[str] = mapped_column(String(20))  # veg | non-veg | eggetarian
    calorie_target: Mapped[int | None] = mapped_column(Integer)
    # [{"meal": "Breakfast", "time": "08:00", "items": ["4 idli", "sambar"], "notes": ""}]
    meals: Mapped[list] = mapped_column(JSONType, default=list)
    created_at: Mapped[datetime] = _created()


class MemberAssignment(Base):
    __tablename__ = "member_assignments"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    member_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # workout | diet
    workout_template_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("workout_templates.id", ondelete="CASCADE")
    )
    diet_template_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("diet_templates.id", ondelete="CASCADE"))
    start_date: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = _created()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("gym_id", "dedupe_key"),)
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    member_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"), index=True)
    channel: Mapped[str] = mapped_column(String(20), default="whatsapp")
    template_name: Mapped[str] = mapped_column(String(60))
    payload: Mapped[dict] = mapped_column(JSONType, default=dict)
    to_phone: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)  # queued|sent|delivered|read|failed
    dedupe_key: Mapped[str | None] = mapped_column(String(120))
    scheduled_for: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    provider_message_id: Mapped[str | None] = mapped_column(String(120), index=True)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()


class AccessToken(Base):
    __tablename__ = "access_tokens"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    token: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(10))  # pay | plan | report
    member_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("members.id", ondelete="CASCADE"))
    amount: Mapped[float | None] = mapped_column(Numeric(10, 2))
    # e.g. {"plan_id": ..., "report_path": ..., "month": "2026-11"}
    data: Mapped[dict | None] = mapped_column(JSONType)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    created_at: Mapped[datetime] = _created()


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[uuid.UUID] = _id()
    gym_id: Mapped[uuid.UUID] = _gym_fk()
    actor: Mapped[str] = mapped_column(String(80))  # staff:<id> | device:<camera id> | system
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(40))
    detail: Mapped[dict | None] = mapped_column(JSONType)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
