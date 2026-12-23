"""End-to-end API tests over HTTP (in-process), covering auth, edge sync, enrollment and public pages."""

import base64
from datetime import datetime, timezone

import cv2
import numpy as np

from .conftest import DEVICE_KEY

EDGE = {"X-Device-Key": DEVICE_KEY}


def jpeg(seed=0, size=320) -> bytes:
    img = np.random.default_rng(seed).integers(0, 255, (size, size, 3), dtype=np.uint8)
    return cv2.imencode(".jpg", img)[1].tobytes()


async def test_requires_auth(client):
    r = await client.get("/api/v1/members", headers={"Authorization": ""})
    assert r.status_code == 401
    r = await client.get("/api/v1/members", headers={"Authorization": "Bearer nonsense"})
    assert r.status_code == 401


async def test_member_lifecycle(client, plan):
    r = await client.post("/api/v1/members", json={"name": "Priya Nair", "phone": "98765 43210", "consent": True,
                                                    "plan_id": str(plan.id), "payment": {"amount": 1200, "method": "upi"}})
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["phone"] == "+919876543210" and m["membership"]["status"] == "active"
    assert m["membership"]["days_left"] == 29

    r = await client.post(f"/api/v1/members/{m['id']}/faces", files=[("files", ("a.jpg", jpeg(1))), ("files", ("b.jpg", jpeg(2)))])
    assert r.status_code == 200 and len(r.json()["added"]) == 2
    r = await client.post(f"/api/v1/members/{m['id']}/faces", files=[("files", ("x.txt", b"not an image"))])
    assert r.json()["rejected"][0]["reasons"] == ["not an image"]

    d = (await client.get(f"/api/v1/members/{m['id']}")).json()
    assert d["faces"] == 2 and len(d["payments"]) == 1 and d["stats"]["total_visits"] == 0

    r = await client.post(f"/api/v1/members/{m['id']}/attendance", json={"action": "check_in"})
    assert r.json()["outcome"] == "opened_visit"
    dash = (await client.get("/api/v1/dashboard")).json()
    assert dash["headcount"]["count"] == 1 and dash["inside"][0]["name"] == "Priya Nair"

    r = await client.delete(f"/api/v1/members/{m['id']}/faces")
    assert r.json()["deleted"] == 2


async def test_consent_required_for_faces(client):
    m = (await client.post("/api/v1/members", json={"name": "No Consent", "phone": "9876500000"})).json()
    r = await client.post(f"/api/v1/members/{m['id']}/faces", files=[("files", ("a.jpg", jpeg()))])
    assert r.status_code == 409


async def test_edge_flow(client, camera, plan):
    m = (await client.post("/api/v1/members", json={"name": "Karthik Raman", "phone": "9876511111", "consent": True,
                                                     "plan_id": str(plan.id)})).json()
    await client.post(f"/api/v1/members/{m['id']}/faces", files=[("files", ("a.jpg", jpeg(3)))])

    r = await client.get("/api/v1/edge/embeddings", headers=EDGE)
    sync = r.json()
    assert r.status_code == 200 and sync["full"] and len(sync["embeddings"]) == 1
    assert sync["embeddings"][0]["display_name"] == "Karthik" and len(sync["embeddings"][0]["vector"]) == 128

    now = datetime.now(timezone.utc).isoformat()
    snap = base64.b64encode(jpeg(4, 96)).decode()
    batch = {"events": [
        {"client_event_id": "edge-0000000001", "event_type": "entry", "occurred_at": now, "member_id": m["id"],
         "confidence": 0.62, "track_id": "5"},
        {"client_event_id": "edge-0000000002", "event_type": "unknown_entry", "occurred_at": now, "track_id": "6",
         "snapshot_jpeg_b64": snap},
    ]}
    r = await client.post("/api/v1/edge/events", json=batch, headers=EDGE)
    assert r.json()["accepted"] == 2
    r = await client.post("/api/v1/edge/events", json=batch, headers=EDGE)
    assert r.json()["duplicates"] == 2

    alerts = (await client.get("/api/v1/alerts")).json()
    assert len(alerts) == 1 and alerts[0]["type"] == "unknown_face" and alerts[0]["snapshot_url"]
    # Signed snapshot URL is served (path after host)
    path = alerts[0]["snapshot_url"].split("localhost:8000", 1)[-1]
    img = await client.get(path)
    assert img.status_code == 200 and img.content[:2] == b"\xff\xd8"

    # The unknown person turns out to be Karthik: enroll from the snapshot and resolve.
    r = await client.post(f"/api/v1/alerts/{alerts[0]['id']}/enroll", json={"member_id": m["id"]})
    assert r.status_code == 200 and r.json()["alert"]["status"] == "resolved"

    r = await client.post("/api/v1/edge/heartbeat", json={"fps": 4.0, "queue_depth": 0}, headers=EDGE)
    assert r.json()["settings"]["match_threshold"] == 0.4
    assert (await client.get("/api/v1/edge/embeddings", headers={"X-Device-Key": "wrong"})).status_code == 401


async def test_reminder_and_pay_page(client, plan):
    m = (await client.post("/api/v1/members", json={"name": "Divya Iyer", "phone": "9876522222", "consent": True,
                                                     "plan_id": str(plan.id)})).json()
    r = await client.post(f"/api/v1/members/{m['id']}/remind")
    assert r.status_code == 200
    notes = (await client.get("/api/v1/notifications")).json()
    link = notes[0]["preview"].rsplit(" ", 1)[-1]
    token = link.rsplit("/", 1)[-1]
    pay = (await client.get(f"/api/v1/public/pay/{token}")).json()
    assert pay["amount"] == 1200 and pay["upi_uri"].startswith("upi://pay?pa=test%40upi")
    assert "am=1200.00" in pay["upi_uri"] and "cu=INR" in pay["upi_uri"]
    assert (await client.get("/api/v1/public/pay/not-a-token")).status_code == 404


async def test_programs_and_plan_page(client, plan):
    m = (await client.post("/api/v1/members", json={"name": "Meena Rao", "phone": "9876533333"})).json()
    w = (await client.post("/api/v1/programs/workouts", json={
        "name": "PPL", "split_type": "PPL", "days": [{"day": "Push", "exercises": [{"name": "Bench", "sets": 3, "reps": "8"}]}]
    })).json()
    d = (await client.post("/api/v1/programs/diets", json={"name": "Veg", "diet_type": "veg", "meals": [
        {"meal": "Breakfast", "items": ["idli"]}]})).json()
    r = await client.post("/api/v1/programs/assign", json={"member_ids": [m["id"]], "workout_template_id": w["id"],
                                                         "diet_template_id": d["id"]})
    assert r.json()["assigned"] == 1
    link = (await client.post(f"/api/v1/members/{m['id']}/plan-link")).json()["link"]
    page = (await client.get(f"/api/v1/public/plan/{link.rsplit('/', 1)[-1]}")).json()
    assert page["workout"]["name"] == "PPL" and page["diet"]["meals"][0]["items"] == ["idli"]


async def test_report_pdf(client, plan):
    m = (await client.post("/api/v1/members", json={"name": "Rahul Menon", "phone": "9876544444", "consent": True,
                                                     "plan_id": str(plan.id)})).json()
    r = await client.post(f"/api/v1/members/{m['id']}/report", params={"month": "2026-11", "send": "true"})
    token = r.json()["link"].rsplit("/", 1)[-1]
    pdf = await client.get(f"/api/v1/public/report/{token}/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


async def test_settings_and_cameras(client):
    r = await client.patch("/api/v1/settings/gym", json={"upi_id": "gym@okhdfc", "working_days": [0, 1, 2, 3, 4, 5, 6]})
    assert r.status_code == 200 and r.json()["working_days"] == [0, 1, 2, 3, 4, 5, 6]
    assert (await client.patch("/api/v1/settings/gym", json={"upi_id": "nope"})).status_code == 422
    r = await client.post("/api/v1/cameras", json={"name": "Door", "role": "entry"})
    key = r.json()["device_key"]
    assert key.startswith("gg_")
    hb = await client.post("/api/v1/edge/heartbeat", json={}, headers={"X-Device-Key": key})
    assert hb.status_code == 200
    csv = await client.get("/api/v1/export/members.csv")
    assert csv.status_code == 200 and csv.text.startswith("name,phone")


async def test_dev_login(client):
    r = await client.post("/api/v1/dev/login", json={"email": "x@y", "password": "bad"})
    assert r.status_code == 401
