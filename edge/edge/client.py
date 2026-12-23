"""Talks to the GymGate API, and keeps the local cache and queue in step with it."""

import logging
from datetime import datetime, timedelta

import httpx

from .config import Config
from .gallery import Gallery
from .store import Store

log = logging.getLogger("gymgate.edge.client")


class ApiClient:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.http = httpx.Client(
            base_url=cfg.api_url, timeout=cfg.timeout_seconds, headers={"X-Device-Key": cfg.device_key}
        )

    def post_events(self, events: list[dict]) -> dict:
        r = self.http.post("/api/v1/edge/events", json={"events": events})
        r.raise_for_status()
        return r.json()

    def embeddings(self, since: str | None) -> dict:
        r = self.http.get("/api/v1/edge/embeddings", params={"since": since} if since else None)
        r.raise_for_status()
        return r.json()

    def heartbeat(self, payload: dict) -> dict:
        r = self.http.post("/api/v1/edge/heartbeat", json=payload)
        r.raise_for_status()
        return r.json()


def apply_settings(cfg: Config, settings: dict | None) -> None:
    if not settings:
        return
    cfg.match_threshold = float(settings.get("match_threshold", cfg.match_threshold))
    cfg.cooldown_minutes = int(settings.get("cooldown_minutes", cfg.cooldown_minutes))


def sync_embeddings(api: ApiClient, store: Store, gallery: Gallery, cfg: Config, model_name: str) -> int:
    """Delta sync with a 2-minute overlap so rows committed during the previous sync are not missed."""
    last = store.get("embeddings_server_time")
    since = None
    if last:
        since = (datetime.fromisoformat(last) - timedelta(minutes=2)).isoformat()
    data = api.embeddings(since)
    if data.get("full"):
        store.replace_all_embeddings(data["embeddings"])
    else:
        store.upsert_embeddings(data["embeddings"])
        store.delete_embeddings(data.get("deleted", []))
    store.set("embeddings_server_time", data["server_time"])
    apply_settings(cfg, data.get("settings"))
    ids, names, mat = store.load_embeddings(model_name)
    gallery.load(ids, names, mat)
    skipped = len(data["embeddings"]) - sum(1 for e in data["embeddings"] if e["model_name"] == model_name)
    if skipped:
        log.info("ignored %d embeddings made by a different face model", skipped)
    return len(ids)


def flush_queue(api: ApiClient, store: Store, batch: int = 50) -> int:
    events = store.due(batch)
    if not events:
        return 0
    ids = [e["client_event_id"] for e in events]
    try:
        res = api.post_events(events)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 422:
            # A malformed event would block the queue forever; drop it and say so.
            log.error("API rejected events: %s", e.response.text[:300])
            store.ack(ids)
            return 0
        store.retry_later(ids)
        raise
    except httpx.HTTPError:
        store.retry_later(ids)
        raise
    store.ack(ids)
    for r in res.get("results", []):
        log.info("event %s -> %s", r["client_event_id"][:8], r["outcome"])
    return len(ids)
