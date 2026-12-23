# Changelog

## 0.1.0 (2026-12-15): first working prototype

All seven phases of the original brief, built in one pass.

**Changes from the brief**
- Face models: OpenCV Zoo YuNet + SFace instead of InsightFace / YOLOv8-Face, for commercial licensing (docs/LICENSES.md).
- Tracking uses Roboflow's `trackers` package (ByteTrack moved out of `supervision`, which is still used for detections).
- Door-line crossing is computed in `edge/geometry.py` instead of `supervision.LineZone`, so it can be unit-tested and works with ByteTrack's IDs.
- Snapshots travel inside the event (`snapshot_jpeg_b64`, at most 300 KB) instead of a separate `/edge/snapshots` upload, so an event and its photo are queued and retried together.
- Edge `trigger: appearance` mode (default when no line is drawn): reports a person as soon as the vote is decided. Most gym cameras only see faces of people walking in.
- `upcoming` membership status for plans that start in the future.
- Fonts are self-hosted, so the installed PWA works offline.
- Without Supabase configured, the web app uses the API's dev login and polls every 5 s instead of Realtime.

**Built**
- Phase 1: repo scaffold, Supabase migration with RLS, SQLAlchemy models, seed (40 members, 45 days of attendance, templates), FastAPI with Supabase JWT + dev auth.
- Phase 2: members, plans, memberships, payments, status rules, pause/resume.
- Phase 3: edge ingestion (idempotent), simulator, Live screen, alerts with enroll-from-snapshot.
- Phase 4: workout/diet templates, assignment, public plan page, streaks and stats, attendance heatmap.
- Phase 5: notification queue with console and WhatsApp Cloud providers, reminders, UPI pay page with QR, monthly PDF reports.
- Phase 6: face_core (YuNet + SFace), edge pipeline with tracking, voting, door line, offline queue, embedding sync, calibrate, debug view, test-accuracy.
- Phase 7: WhatsApp webhook with signature check, retention job, camera-offline alerts, Dockerfile, CI, deploy notes.

**Tested**
- 55 API tests, run on both SQLite and Postgres 16 + pgvector; a migration-vs-models check; RLS checked by hand against a stubbed Supabase auth schema.
- 10 edge tests with a scripted face engine (line crossing, voting, unknowns, cooldown, exit role, offline queue).
- End to end: seed → simulator → API → web; edge runner on a video file with the dummy engine → queue → API alert.
- Web app type-checks, builds as a PWA, and every screen was checked in a headless browser at phone and desktop sizes.

**Not yet verified**
- The real YuNet/SFace models were not run (the build sandbox could not download them). Run `python -m face_core.download` and `python -m edge test-accuracy` on real footage first.
- Against a live Supabase project (Auth sign-in, Realtime, Storage) and a live WhatsApp number.
- RTSP from a real camera.

**Not built**
- Anonymous person counting for `line_in`/`line_out` (headcount uses open visits until then).
- Member self-service login; online payment confirmation (coaches confirm UPI payments by hand).
