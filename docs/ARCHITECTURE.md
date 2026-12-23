# Architecture

```
 Gym CCTV camera ──RTSP──▶ Gym PC: edge/  (python -m edge run)
                              │  YuNet detect → ByteTrack → quality check → SFace embed
                              │  → vote over a track's best frames → entry / unknown_entry / exit
                              │  SQLite: offline event queue + embedding cache
                              ▼  HTTPS, X-Device-Key
                         API: api/  (FastAPI)
                              │  visits, alerts, headcount, memberships, payments
                              │  APScheduler: reminders 09:00 IST, reports on the 1st,
                              │  close stale visits, camera offline check, retention
                              ▼
                         Supabase: Postgres (+pgvector, RLS), Auth, Storage, Realtime
                              ▲
     Coach phone: web/ (React PWA)  ◀── Realtime (or polling) ──┘
     Member phone: /pay, /plan, /report token pages (from WhatsApp links, no login)
```

## Responsibilities

**face_core/** is shared by the API (enrollment) and the edge (matching), so embeddings always come from the same model. `FaceEngine` has two methods, `detect()` and `embed()`; `assess()` grades a face for size, sharpness, frontalness and detector confidence. Engines: `opencv` (YuNet + SFace) and `dummy` (fake, for UI work).

**edge/** never decides whether someone has paid. It only reports who it saw. It keeps the latest frame only (RTSP lag never builds up), processes 3–5 fps, and:

- tracks each face with ByteTrack;
- embeds only frames that pass quality checks, keeping the best N per track;
- decides identity by majority vote above the gym's `match_threshold` (needs `min_votes` agreeing frames);
- emits one event per track, either when the track crosses the door line (`trigger: line`) or as soon as the vote is decided (`trigger: appearance`, the default when no line is set);
- attaches a snapshot crop only to unknown entries and to members the server flagged as not paid up;
- queues events in SQLite and retries with backoff, so a dropped internet connection loses nothing;
- syncs embeddings every 60 s (delta with tombstones for deletions) and heartbeats every 30 s.

**api/** owns all business rules and every database write. Key services:

| Service | What it does |
| --- | --- |
| `services/membership.py` | Status (`active`, `expiring_soon`, `in_grace`, `expired`, `paused`, `none`, `upcoming`, `archived`), renewals continue from the current end date, pause/resume extends the end date |
| `services/attendance.py` | Idempotent event ingestion, cooldown, visits, expired-member alerts, headcount, closing stale visits |
| `services/alerts.py` | Alert de-duplication (one per member per day, one per track, one per camera) |
| `services/stats.py` | Streaks over working days only, monthly counts, missed days, session length |
| `services/reminders.py` | Pre-expiry, expiry-day and post-expiry reminders, each sent once |
| `services/notifications.py` | Template queue, console and WhatsApp Cloud providers, retries, delivery webhooks |
| `services/reports.py` | Monthly PDF per member |
| `services/face.py` | Enrollment: rejects no-face / multi-face / poor photos, warns on look-alikes |

**web/** is a mobile-first PWA. It talks to the API for everything; Supabase is used only for sign-in and Realtime notifications that trigger a refetch.

## Exits

People usually leave with their backs to an entrance camera, so exits are rarely identified. Visits close when an identified exit arrives, otherwise after `max_visit_minutes`, and all at closing time. Headcount is the number of open visits. If an edge ever reports anonymous `line_in`/`line_out` counts (a person detector, not built yet), headcount switches to ins minus outs since opening.

## Data model

See `supabase/migrations/`. Every table has `gym_id`. RLS lets signed-in coaches *read* their own gym's operational rows (needed for Realtime). `face_embeddings`, `embedding_tombstones`, `cameras`, `access_tokens` and `audit_log` have RLS on and no policies, so only the backend can read them. `tests/test_migration_matches_models.py` fails if the SQL and `app/models.py` drift apart.

## Privacy

- Face enrollment is refused until the member's consent (timestamp + text version) is recorded.
- Photos uploaded for enrollment are turned into embeddings and discarded. A profile photo is stored only if the coach uploads one separately.
- "Delete face data" removes embeddings and writes tombstones; edges purge them on the next sync.
- Alert snapshots are deleted after `snapshot_retention_days` (default 7).
- Camera RTSP URLs (with passwords) live only in `edge/config.yaml` on the gym PC, never in the cloud.
- Device keys are stored hashed. Alerts are worded as suggestions; nothing blocks anyone automatically.
