# GymGate

Camera-based attendance and membership tracking for small gyms that run without a front desk for most of the day.

The gym's existing CCTV camera recognises members as they walk in. The coach's phone shows who is inside right now, flags anyone unknown or unpaid with a photo, and GymGate sends WhatsApp payment reminders with a UPI link before memberships run out.

- **No extra hardware**: a Python program on any PC at the gym reads the camera over RTSP.
- **Passive check-in**: no fingerprint queue. Members walk past the door.
- **Coach app** (installable PWA): live headcount, alerts with photos, members, payments, workout and diet plans, reminders.
- **Members never log in**: they get WhatsApp links to pay (UPI QR), see their plan, and download a monthly progress PDF.
- **Privacy built in**: consent before enrollment, faces stored as numbers not photos, delete on request, alert photos auto-expire.

## Repository

| Folder | What |
| --- | --- |
| `api/` | FastAPI backend: memberships, payments, attendance, alerts, reminders, reports, scheduled jobs |
| `web/` | React PWA for the coach, plus the member pay/plan/report pages |
| `edge/` | Runs on the gym PC: camera → face tracking → recognition → events, with an offline queue |
| `face_core/` | Shared face detection/embedding (OpenCV Zoo YuNet + SFace) |
| `supabase/` | Database schema, row-level security, storage bucket |
| `docs/` | [Setup](docs/SETUP.md), [Architecture](docs/ARCHITECTURE.md), [Licences](docs/LICENSES.md), [Changelog](docs/CHANGELOG.md) |

## Try it in five minutes

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e face_core -e "api[dev]" -e "edge[dev]" tzdata
cp .env.example .env
cd api && python -m app.manage seed && uvicorn app.main:app --port 8000
# new terminal
cd web && npm install && npm run dev                    # open http://localhost:5173
# new terminal: pretend to be the camera
cd edge && python -m edge --config config.example.yaml simulate --count 30 --interval 3
```

Then read [docs/SETUP.md](docs/SETUP.md) for Supabase, WhatsApp, deployment and installing the edge on a real gym PC. Run `python -m edge test-accuracy` on real footage from the gym's camera before going live: camera position matters more than the code.
