# Setup

## 1. Run everything locally (no accounts needed)

Needs Python 3.11+ and Node 20+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e face_core -e "api[dev]" -e "edge[dev]" tzdata
cp .env.example .env          # defaults are fine for local dev

cd api
python -m app.manage seed     # demo gym: 40 members, 45 days of attendance
uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
cd web
npm install
npm run dev                   # http://localhost:5173, sign in with the pre-filled demo account
```

In a third terminal, fake some camera traffic:

```bash
cd edge
python -m edge --config config.example.yaml simulate --count 30 --interval 3
```

The Live screen updates every few seconds. Without face models, set `FACE_ENGINE=dummy` in `.env` to try the enrollment screens (dummy embeddings recognise nobody).

Useful while developing: `python -m app.manage run-job reminders` (or `close_visits`, `reports`, `retention`, `check_cameras`, `send_notifications`). WhatsApp messages are only printed to the API log until you configure the WhatsApp provider.

Tests: `cd api && pytest`, `cd edge && pytest`, `cd web && npx tsc -b`.

## 2. Face models

```bash
python -m face_core.download     # ~39 MB into ~/.gymgate/models, checksums verified
```

Needed on the gym PC and wherever the API runs (the Dockerfile does it at build time).

## 3. Supabase

1. Create a project in the Mumbai region (ap-south-1).
2. Apply the schema: `supabase init` (adds `supabase/config.toml` next to the existing migrations), `supabase link --project-ref <ref>`, then `supabase db push`. Or paste `supabase/migrations/20261215000000_init.sql` into the SQL editor.
3. Authentication: create the coach's user (email + password). Copy its user ID.
4. Link the coach to a new gym (from `api/`, with `DATABASE_URL` pointing at Supabase):
   `python -m app.manage create-gym --name "Your Gym" --email coach@example.com --user-id <auth user id>`
5. API `.env`: `APP_ENV=prod`, `DATABASE_URL`, `JWT_SECRET` (Project Settings > API), `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `STORAGE_BACKEND=supabase`. The migration creates the private `gymgate` storage bucket.
6. Web `web/.env.local`: `VITE_API_URL`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`.

## 4. Deploy

- **API**: any Docker host (Render, Railway, Fly.io). `docker build -f api/Dockerfile -t gymgate-api .` from the repo root. Run one instance with `ENABLE_SCHEDULER=true`. Set `PUBLIC_API_URL`, `PUBLIC_WEB_URL` and `CORS_ORIGINS` to the real URLs.
- **Web**: `cd web && npm run build`, deploy `web/dist` to Vercel or Netlify with a rewrite of all paths to `/index.html` (the app uses client-side routes like `/pay/<token>`).

## 5. WhatsApp (Meta WhatsApp Business Cloud API)

1. Create a Meta app with WhatsApp, add the gym's business number, and get a permanent access token and the phone number ID.
2. In WhatsApp Manager create the templates listed on the app's Reminders screen, with exactly the same names and `{{1}}`, `{{2}}`… placeholders in the listed order (category: Utility).
3. API `.env`: `NOTIFICATION_PROVIDER=whatsapp`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_API_VERSION` (current version from Meta's docs), `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`.
4. Webhook URL: `https://<api>/api/v1/webhooks/whatsapp`, subscribe to `messages` to get delivery statuses.

Links in messages point to `https://<web>/pay/<token>` rather than a raw `upi://` link, because WhatsApp doesn't reliably make `upi://` clickable.

## 6. Gym PC (edge)

1. A Windows or Linux mini PC on the same network as the CCTV recorder/camera. Install Python 3.11+.
2. `pip install -e face_core -e edge` then `python -m face_core.download`.
3. In the coach app: Settings > Cameras > Add camera. Copy the key.
4. `cd edge && cp config.example.yaml config.yaml`, then set `camera.source` (RTSP URL; the sub-stream is usually enough), `api.url` and `api.device_key`.
5. Check the picture and set the door line: `python -m edge calibrate` (click two points). On a PC without a screen: `--snapshot frame.jpg`, pick points, then `--points x1,y1,x2,y2`.
6. **Before going live**, record a few minutes at the door and run `python -m edge test-accuracy --source clip.mp4 --out annotated.mp4`. It reports face sizes, recognition rate and speed. Faces under ~60 px won't match reliably: use the main stream, zoom, or mount a camera at head height facing the entrance.
7. Run it: `python -m edge run` (add `--debug` to watch boxes and names live). Use Task Scheduler (Windows) or a systemd service (Linux) to start it on boot.

Common RTSP URLs: Hikvision `rtsp://user:pass@IP:554/Streaming/Channels/102`, Dahua/CP Plus `rtsp://user:pass@IP:554/cam/realmonitor?channel=1&subtype=1`. Check the camera's manual.

## Troubleshooting

- **`--debug` or `calibrate` says the GUI is not available**: the API installs `opencv-python-headless` and the edge installs `opencv-python`; in one shared virtualenv the headless build can win. On the gym PC install only the edge (`pip install -e face_core -e edge`). On a dev machine, `pip uninstall -y opencv-python-headless opencv-python && pip install opencv-python`.
- **"Face engine not available"** when saving photos: run `python -m face_core.download` on the machine running the API, or set `FACE_MODELS_DIR`.
- **Camera shows offline in the app**: the gym PC sends a heartbeat every 30 s. Check `python -m edge run` is running and can reach the API URL.
- **Everyone shows as "not recognised"**: run `test-accuracy` on a clip. Usually faces are too small or side-on at the door; lower `match_strictness` only a little at a time (Settings > Camera recognition).
