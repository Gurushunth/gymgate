"""`python -m edge simulate`: posts realistic fake events so the dashboard can be demoed without a camera."""

import logging
import random
import time
import uuid
from datetime import datetime, timezone

from .client import ApiClient
from .config import Config

log = logging.getLogger("gymgate.edge.simulate")


def _snapshot_b64() -> str:
    import base64

    import cv2
    import numpy as np

    img = np.full((200, 160, 3), 70, np.uint8)
    cv2.circle(img, (80, 80), 40, (130, 130, 130), -1)
    cv2.ellipse(img, (80, 200), (70, 60), 0, 180, 360, (130, 130, 130), -1)
    cv2.putText(img, "SIM", (58, 185), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (220, 220, 220), 2)
    return base64.b64encode(cv2.imencode(".jpg", img)[1].tobytes()).decode()


def simulate(cfg: Config, count: int, interval: float, unknown_rate: float, exit_rate: float, seed: int | None) -> int:
    rng = random.Random(seed)
    api = ApiClient(cfg)
    data = api.embeddings(None)
    members = {}
    for e in data["embeddings"]:
        members.setdefault(e["member_id"], e["display_name"])
    if not members:
        log.error("No enrolled members yet. Run `python -m app.manage seed` in api/ or enroll faces in the app.")
        return 1
    hb = api.heartbeat({"version": "simulator", "fps": 4.0, "queue_depth": 0, "embeddings": len(members)})
    flagged = set(hb.get("flagged_member_ids", []))
    log.info("simulating %d events for %d enrolled members (%d not paid up)", count, len(members), len(flagged))
    inside: list[str] = []
    for i in range(count):
        roll = rng.random()
        now = datetime.now(timezone.utc).isoformat()
        ev = {"client_event_id": uuid.uuid4().hex, "occurred_at": now, "source": "simulator",
              "track_id": f"sim-{i}"}
        if roll < unknown_rate:
            ev |= {"event_type": "unknown_entry", "snapshot_jpeg_b64": _snapshot_b64()}
            label = "unknown person"
        elif inside and roll < unknown_rate + exit_rate:
            mid = inside.pop(rng.randrange(len(inside)))
            ev |= {"event_type": "exit", "member_id": mid, "confidence": round(rng.uniform(0.45, 0.75), 2)}
            label = f"{members[mid]} leaves"
        else:
            # Mostly paid-up members, sometimes someone whose membership lapsed.
            pool = list(flagged) if flagged and rng.random() < 0.15 else [m for m in members if m not in flagged]
            mid = rng.choice(pool or list(members))
            ev |= {"event_type": "entry", "member_id": mid, "confidence": round(rng.uniform(0.45, 0.8), 2)}
            if mid in flagged:
                ev["snapshot_jpeg_b64"] = _snapshot_b64()
            inside.append(mid)
            label = f"{members[mid]} arrives"
        res = api.post_events([ev])["results"][0]
        log.info("%-28s -> %s", label, res["outcome"])
        if i < count - 1:
            time.sleep(interval)
    return 0
