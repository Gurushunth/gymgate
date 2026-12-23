from datetime import date, timedelta

from sqlalchemy import func, select

from app.models import Alert, Visit
from app.services.attendance import EventInput, close_stale_visits, headcount, ingest_event
from app.services.membership import record_payment

from .conftest import ist


def ev(cid, kind="entry", at=None, member=None, track=None):
    return EventInput(client_event_id=cid, event_type=kind, occurred_at=at or ist(2026, 12, 15, 7),
                      member_id=member.id if member else None, track_id=track)


async def paid_member(session, gym, plan, make_member, name="Arjun Kumar"):
    m = await make_member(name=name)
    await record_payment(session, gym, m, amount=1200, method="cash", plan=plan, now=ist(2026, 12, 1, 9))
    return m


async def count(session, model, *where):
    return await session.scalar(select(func.count()).select_from(model).where(*where))


async def test_entry_opens_visit_once_and_is_idempotent(session, gym, plan, camera, make_member):
    m = await paid_member(session, gym, plan, make_member)
    e1, dup = await ingest_event(session, gym, ev("evt-00000001", member=m), camera=camera, source="edge")
    assert not dup and e1.outcome == "opened_visit"
    _, dup = await ingest_event(session, gym, ev("evt-00000001", member=m), camera=camera, source="edge")
    assert dup
    e3, _ = await ingest_event(session, gym, ev("evt-00000002", member=m, at=ist(2026, 12, 15, 7, 3)), camera=camera, source="edge")
    assert e3.outcome == "already_inside"
    assert await count(session, Visit) == 1


async def test_cooldown_after_checkout(session, gym, plan, camera, make_member):
    m = await paid_member(session, gym, plan, make_member)
    await ingest_event(session, gym, ev("evt-a0000001", member=m), camera=camera, source="edge")
    out, _ = await ingest_event(session, gym, ev("evt-a0000002", "exit", ist(2026, 12, 15, 7, 2), m), camera=camera, source="edge")
    assert out.outcome == "closed_visit"
    again, _ = await ingest_event(session, gym, ev("evt-a0000003", member=m, at=ist(2026, 12, 15, 7, 5)), camera=camera, source="edge")
    assert again.outcome == "duplicate"
    later, _ = await ingest_event(session, gym, ev("evt-a0000004", member=m, at=ist(2026, 12, 15, 18)), camera=camera, source="edge")
    assert later.outcome == "opened_visit"


async def test_expired_member_raises_one_alert_per_day(session, gym, plan, camera, make_member):
    m = await make_member()
    await record_payment(session, gym, m, amount=1200, method="cash", plan=plan, start_date=date(2026, 10, 1),
                         now=ist(2026, 10, 1, 9))
    e, _ = await ingest_event(session, gym, ev("evt-b0000001", member=m), camera=camera, source="edge")
    assert e.outcome == "opened_visit_alert"
    await close_stale_visits(session, gym, ist(2026, 12, 15, 12))
    await ingest_event(session, gym, ev("evt-b0000002", member=m, at=ist(2026, 12, 15, 18)), camera=camera, source="edge")
    assert await count(session, Alert, Alert.type == "expired_member") == 1
    await close_stale_visits(session, gym, ist(2026, 12, 15, 23))
    await ingest_event(session, gym, ev("evt-b0000003", member=m, at=ist(2026, 12, 16, 7)), camera=camera, source="edge")
    assert await count(session, Alert, Alert.type == "expired_member") == 2


async def test_unknown_alert_deduped_per_track(session, gym, camera):
    await ingest_event(session, gym, ev("evt-c0000001", "unknown_entry", track="t1"), camera=camera, source="edge")
    await ingest_event(session, gym, ev("evt-c0000002", "unknown_entry", track="t1"), camera=camera, source="edge")
    await ingest_event(session, gym, ev("evt-c0000003", "unknown_entry", track="t2"), camera=camera, source="edge")
    assert await count(session, Alert, Alert.type == "unknown_face") == 2


async def test_unknown_member_id_becomes_unknown_entry(session, gym, camera):
    import uuid

    e = EventInput(client_event_id="evt-d0000001", event_type="entry", occurred_at=ist(2026, 12, 15, 7),
                   member_id=uuid.uuid4())
    out, _ = await ingest_event(session, gym, e, camera=camera, source="edge")
    assert out.event_type == "unknown_entry" and out.outcome == "alert"


async def test_close_stale_visits_timeout_and_closing(session, gym, plan, camera, make_member):
    a = await paid_member(session, gym, plan, make_member, "A One")
    b = await paid_member(session, gym, plan, make_member, "B Two")
    await ingest_event(session, gym, ev("evt-e0000001", member=a, at=ist(2026, 12, 15, 6)), camera=camera, source="edge")
    await ingest_event(session, gym, ev("evt-e0000002", member=b, at=ist(2026, 12, 15, 20, 45)), camera=camera, source="edge")
    assert await close_stale_visits(session, gym, ist(2026, 12, 15, 9)) == 1
    va = await session.scalar(select(Visit).where(Visit.member_id == a.id))
    assert va.closed_by == "auto_timeout" and va.check_out_at - va.check_in_at == timedelta(minutes=150)
    assert await close_stale_visits(session, gym, ist(2026, 12, 15, 21, 31)) == 1
    vb = await session.scalar(select(Visit).where(Visit.member_id == b.id))
    assert vb.closed_by == "closing_time" and vb.check_out_at == ist(2026, 12, 15, 21, 30)


async def test_headcount_prefers_line_counts(session, gym, plan, camera, make_member):
    m = await paid_member(session, gym, plan, make_member)
    now = ist(2026, 12, 15, 8)
    await ingest_event(session, gym, ev("evt-f0000001", member=m, at=ist(2026, 12, 15, 7)), camera=camera, source="edge")
    hc = await headcount(session, gym, now)
    assert (hc.count, hc.method) == (1, "open_visits")
    for i, kind in enumerate(["line_in", "line_in", "line_in", "line_out"]):
        await ingest_event(session, gym, ev(f"evt-f100000{i}", kind, ist(2026, 12, 15, 7, i)), camera=camera, source="edge")
    hc = await headcount(session, gym, now)
    assert (hc.count, hc.method) == (2, "line_counts")
