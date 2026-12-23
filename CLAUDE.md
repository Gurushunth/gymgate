# GymGate: notes for Claude Code sessions

Camera attendance and membership app for small, unattended gyms in India. Read `docs/ARCHITECTURE.md` first.

## Layout

- `api/`: FastAPI. `app/services/` holds the business rules (pure where possible); `app/routers/` stays thin. Tests in `api/tests/`.
- `face_core/`: the only place face models are loaded. API and edge both use it.
- `edge/`: runs on the gym PC. Must keep working offline.
- `web/`: React + Vite + Tailwind v4 PWA. `src/lib/` (api, auth, format, types), `src/components/ui.tsx` (all base UI), `src/pages/`.
- `supabase/migrations/`: the production schema. Change it together with `api/app/models.py`.

## Rules

- FastAPI owns every write. The web app uses Supabase only for sign-in and Realtime.
- Every table has `gym_id`; every query filters by the caller's gym.
- Store datetimes as UTC (`UTCDateTime`); apply gym-local rules via `services/timeutil.py` (Asia/Kolkata by default).
- No face enrollment without recorded consent. No new model or library without checking its licence and adding it to `docs/LICENSES.md` (no InsightFace pretrained packs, no AGPL code).
- Never put secrets or RTSP URLs in the cloud database or in git.
- Alerts never block anyone and never use accusing language.
- Money is INR with Indian grouping (`format_inr` in Python, `rupees()` in web). Phones are stored E.164 (`+91…`).
- UI: plate colours carry membership status (green paid, yellow expiring, red unpaid, white paused, blue actions). Sentence case, no all-caps labels. One loud element per screen.
- Ask before adding a major dependency.

## Commands

```bash
cd api && python -m app.manage seed --reset && uvicorn app.main:app --reload   # API on :8000
cd web && npm run dev                                                           # web on :5173
cd edge && python -m edge --config config.example.yaml simulate                 # fake camera traffic
cd api && pytest -q; cd edge && pytest -q; cd web && npx tsc -b                 # tests
```

Postgres check (needs a database with the migration applied):
`MIGRATED_DATABASE_URL=postgresql+asyncpg://... pytest tests/test_migration_matches_models.py`

Update `docs/CHANGELOG.md` when a phase or notable change lands.
