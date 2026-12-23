"""`python -m edge run`: the long-running process on the gym PC."""

import logging
import signal
import threading
import time

from . import __version__
from .capture import LatestFrameReader, resize_max_width
from .client import ApiClient, apply_settings, flush_queue, sync_embeddings
from .config import Config
from .gallery import Gallery
from .pipeline import Pipeline, annotate
from .store import Store

log = logging.getLogger("gymgate.edge")


class Background:
    """Sends queued events, syncs embeddings and heartbeats, each on its own interval. Never crashes the loop."""

    def __init__(self, cfg: Config, api: ApiClient, store: Store, gallery: Gallery, pipeline: Pipeline,
                 reader: LatestFrameReader, model_name: str):
        self.cfg, self.api, self.store, self.gallery = cfg, api, store, gallery
        self.pipeline, self.reader, self.model_name = pipeline, reader, model_name
        self.stop = threading.Event()
        self.measured_fps = 0.0
        self.online = False

    def _every(self, seconds: float, fn, name: str) -> None:
        def loop():
            while not self.stop.is_set():
                try:
                    fn()
                    self.online = True
                except Exception as e:  # noqa: BLE001
                    self.online = False
                    log.warning("%s failed: %s", name, e)
                self.stop.wait(seconds)

        threading.Thread(target=loop, daemon=True, name=name).start()

    def _send(self) -> None:
        while flush_queue(self.api, self.store):
            pass

    def _sync(self) -> None:
        n = sync_embeddings(self.api, self.store, self.gallery, self.cfg, self.model_name)
        log.debug("gallery: %d embeddings", n)

    def _heartbeat(self) -> None:
        res = self.api.heartbeat(
            {
                "version": __version__,
                "fps": round(self.measured_fps, 1),
                "queue_depth": self.store.queue_depth(),
                "embeddings": len(self.gallery),
                "camera_ok": self.reader.ok,
                "message": None if self.reader.ok else "cannot read the camera stream",
            }
        )
        apply_settings(self.cfg, res.get("settings"))
        self.pipeline.flagged = set(res.get("flagged_member_ids", []))

    def start(self) -> None:
        self._every(2, self._send, "sender")
        self._every(60, self._sync, "embedding-sync")
        self._every(30, self._heartbeat, "heartbeat")


def run(cfg: Config, engine, debug: bool = False, record: str | None = None) -> int:
    store = Store(cfg.data_dir)
    gallery = Gallery()
    ids, names, mat = store.load_embeddings(engine.model_name)  # works offline from the last sync
    gallery.load(ids, names, mat)
    api = ApiClient(cfg)
    pipeline = Pipeline(engine, gallery, cfg)
    reader = LatestFrameReader(cfg.source).start()
    bg = Background(cfg, api, store, gallery, pipeline, reader, engine.model_name)
    bg.start()
    log.info("edge %s started: trigger=%s role=%s gallery=%d", __version__, pipeline.trigger, cfg.role, len(gallery))

    stopping = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, lambda *_: stopping.set())

    writer = None
    period = 1.0 / max(0.5, cfg.fps)
    last_ts, frames, window_start = 0.0, 0, time.time()
    try:
        import cv2

        while not stopping.is_set():
            started = time.time()
            frame, ts = reader.latest()
            if frame is None or ts == last_ts:
                if reader.finished:
                    break
                time.sleep(0.05)
                continue
            last_ts = ts
            frame = resize_max_width(frame, cfg.max_width)
            events, overlays = pipeline.process(frame)
            for ev in events:
                store.enqueue(ev)
                who = gallery.name_of(ev["member_id"]) if ev["member_id"] else "unknown"
                log.info("%s: %s (conf %s)", ev["event_type"], who, ev["confidence"])
            frames += 1
            if time.time() - window_start >= 10:
                bg.measured_fps = frames / (time.time() - window_start)
                frames, window_start = 0, time.time()
            if debug or record:
                info = f"{bg.measured_fps:.1f} fps | gallery {len(gallery)} | queue {store.queue_depth()} | " + (
                    "online" if bg.online else "OFFLINE"
                )
                img = annotate(frame, overlays, cfg.line if pipeline.trigger == "line" else None, info)
                if record:
                    if writer is None:
                        writer = cv2.VideoWriter(record, cv2.VideoWriter_fourcc(*"mp4v"), cfg.fps,
                                                 (img.shape[1], img.shape[0]))
                    writer.write(img)
                if debug:
                    cv2.imshow("GymGate edge (q to quit)", img)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        break
            time.sleep(max(0.0, period - (time.time() - started)))
    finally:
        reader.stop()
        bg.stop.set()
        if writer is not None:
            writer.release()
        try:
            flush_queue(api, store)
        except Exception:  # noqa: BLE001
            log.info("%d events stay queued until the API is reachable", store.queue_depth())
        if debug:
            import cv2

            cv2.destroyAllWindows()
    return 0
