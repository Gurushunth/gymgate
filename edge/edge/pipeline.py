"""Frame -> faces -> tracks -> identity votes -> entry/exit events.

Each person gets a track (ByteTrack). For every good-quality frame of a track we compute an embedding and
note the best-matching member. The identity is decided by a vote over the track's best frames, so one bad
frame cannot check in the wrong person. An event is emitted once per track, when the track crosses the
door line (line trigger) or as soon as the vote is decided (appearance trigger).
"""

import base64
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np

from face_core import assess

from .config import Config
from .gallery import Gallery
from .geometry import CrossingDetector, iou

GREEN, AMBER, RED, GREY = (80, 200, 120), (0, 190, 255), (60, 60, 230), (170, 170, 170)


@dataclass
class Sample:
    quality: float
    member_id: str | None
    name: str | None
    score: float


@dataclass
class Decision:
    kind: str  # member | unknown | undecided
    member_id: str | None = None
    name: str | None = None
    confidence: float = 0.0
    votes: int = 0


@dataclass
class Track:
    track_id: int
    first_seen: float
    last_seen: float
    box: tuple = (0, 0, 0, 0)
    frames: int = 0
    samples: list[Sample] = field(default_factory=list)
    best_crop: np.ndarray | None = None
    best_crop_q: float = -1.0
    emitted: str | None = None  # event type emitted for this track, if any
    decision: Decision = field(default_factory=lambda: Decision("undecided"))


@dataclass
class Overlay:
    box: tuple
    label: str
    color: tuple


class Pipeline:
    def __init__(self, engine, gallery: Gallery, cfg: Config, clock=time.time):
        from trackers import ByteTrackTracker

        self.engine, self.gallery, self.cfg, self.clock = engine, gallery, cfg, clock
        fps = max(1.0, float(cfg.fps))
        self.tracker = ByteTrackTracker(
            lost_track_buffer=int(fps * 3),
            frame_rate=fps,
            track_activation_threshold=0.5,
            minimum_consecutive_frames=1,
            minimum_iou_threshold=0.05,
            high_conf_det_threshold=0.6,
        )
        self.trigger = cfg.effective_trigger
        self.crossing = CrossingDetector(cfg.line, cfg.invert_direction) if self.trigger == "line" else None
        self.tracks: dict[int, Track] = {}
        self.recent: dict[str, float] = {}  # member_id -> last emitted time (local cooldown)
        self.flagged: set[str] = set()  # members the server says may not train (send a snapshot with their entry)
        self.lost_after = max(2.0, 3.0 / fps * 3)
        self.stats = Counter()

    # ------------------------------------------------------------------ decisions
    def decide(self, t: Track, final: bool = False) -> Decision:
        r = self.cfg.recognition
        thr = self.cfg.match_threshold
        top = sorted(t.samples, key=lambda s: s.quality, reverse=True)[: r.samples_per_track]
        if not top:
            return Decision("undecided")
        votes = Counter(s.member_id for s in top if s.member_id and s.score >= thr)
        if votes:
            (mid, n), *rest = votes.most_common()
            runner_up = rest[0][1] if rest else 0
            agreeing = [s for s in top if s.member_id == mid and s.score >= thr]
            conf = float(np.mean([s.score for s in agreeing]))
            enough = n >= r.min_votes or (final and conf >= thr + 0.1)
            if enough and n > runner_up and n >= 0.4 * len(top):
                return Decision("member", mid, agreeing[0].name, round(conf, 3), n)
        if len(top) >= r.unknown_after_samples or (final and top):
            best = max(s.score for s in top)
            return Decision("unknown", confidence=round(best, 3))
        return Decision("undecided")

    # ------------------------------------------------------------------ events
    def _snapshot(self, t: Track) -> str | None:
        if not self.cfg.save_snapshots or t.best_crop is None:
            return None
        import cv2

        ok, buf = cv2.imencode(".jpg", t.best_crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return base64.b64encode(buf.tobytes()).decode() if ok else None

    def _event(self, t: Track, event_type: str, d: Decision, with_snapshot: bool) -> dict:
        self.stats[event_type] += 1
        return {
            "client_event_id": uuid.uuid4().hex,
            "event_type": event_type,
            "occurred_at": datetime.fromtimestamp(self.clock(), timezone.utc).isoformat(),
            "member_id": d.member_id,
            "confidence": d.confidence if d.kind == "member" else None,
            "track_id": str(t.track_id),
            "snapshot_jpeg_b64": self._snapshot(t) if with_snapshot else None,
        }

    def _emit(self, t: Track, direction: str, final: bool = False) -> dict | None:
        """direction: 'in' (towards the gym) or 'out'."""
        if t.emitted:
            return None
        role = self.cfg.role
        d = self.decide(t, final=True if self.trigger == "line" else final)
        t.decision = d
        if d.kind == "undecided":
            return None  # no usable face: nothing trustworthy to report
        if role == "exit" or (role == "both" and direction == "out"):
            if d.kind != "member":
                t.emitted = "skipped"
                return None
            t.emitted = "exit"
            return self._event(t, "exit", d, with_snapshot=False)
        if direction != "in":
            return None
        if d.kind == "member":
            now = self.clock()
            last = self.recent.get(d.member_id)
            t.emitted = "entry"
            if last is not None and now - last < self.cfg.cooldown_minutes * 60:
                self.stats["cooldown_skips"] += 1
                return None
            self.recent[d.member_id] = now
            return self._event(t, "entry", d, with_snapshot=d.member_id in self.flagged)
        t.emitted = "unknown_entry"
        return self._event(t, "unknown_entry", d, with_snapshot=True)

    # ------------------------------------------------------------------ frame processing
    def _crop(self, frame: np.ndarray, box) -> np.ndarray:
        import cv2

        h, w = frame.shape[:2]
        x1, y1, x2, y2 = box
        bw, bh = x2 - x1, y2 - y1
        x1, y1 = int(max(0, x1 - 0.5 * bw)), int(max(0, y1 - 0.5 * bh))
        x2, y2 = int(min(w, x2 + 0.5 * bw)), int(min(h, y2 + 0.5 * bh))
        crop = frame[y1:y2, x1:x2]
        scale = 240 / max(crop.shape[:2]) if max(crop.shape[:2]) > 240 else 1.0
        if scale < 1:
            crop = cv2.resize(crop, (int(crop.shape[1] * scale), int(crop.shape[0] * scale)))
        return crop.copy()

    def _track(self, faces):
        import supervision as sv

        if not faces:
            self.tracker.update(sv.Detections.empty())
            return []
        dets = sv.Detections(
            xyxy=np.asarray([f.box for f in faces], dtype=np.float32),
            confidence=np.asarray([f.score for f in faces], dtype=np.float32),
            class_id=np.zeros(len(faces), dtype=int),
        )
        out = self.tracker.update(dets)
        pairs = []
        for box, tid in zip(out.xyxy, out.tracker_id):
            if tid is None or int(tid) < 0:
                continue
            face = max(faces, key=lambda f: iou(f.box, box))
            pairs.append((int(tid), face))
        return pairs

    def process(self, frame: np.ndarray) -> tuple[list[dict], list[Overlay]]:
        r = self.cfg.recognition
        now = self.clock()
        events: list[dict] = []
        overlays: list[Overlay] = []
        faces = self.engine.detect(frame)
        self.stats["frames"] += 1
        self.stats["faces"] += len(faces)
        for tid, face in self._track(faces):
            t = self.tracks.get(tid)
            if t is None:
                t = self.tracks[tid] = Track(tid, now, now)
                self.stats["tracks"] += 1
            t.last_seen, t.box, t.frames = now, face.box, t.frames + 1
            q = assess(frame, face, min_size=r.min_face_px, min_sharpness=r.min_sharpness,
                       min_frontal=r.min_frontal, min_det_score=0.6)
            if q.ok:
                worst = min((s.quality for s in t.samples), default=-1)
                if len(t.samples) < r.samples_per_track * 2 or q.score > worst:
                    vec = self.engine.embed(frame, face)
                    mid, name, score = self.gallery.best(vec)
                    t.samples.append(Sample(q.score, mid, name, score))
                    self.stats["embeddings"] += 1
                    if len(t.samples) > r.samples_per_track * 2:
                        t.samples.remove(min(t.samples, key=lambda s: s.quality))
                if q.score > t.best_crop_q:
                    t.best_crop, t.best_crop_q = self._crop(frame, face.box), q.score
            if not t.emitted:
                t.decision = self.decide(t)
            if self.crossing is not None:
                anchor = ((face.box[0] + face.box[2]) / 2, (face.box[1] + face.box[3]) / 2)
                crossed = self.crossing.update(tid, anchor)
                if crossed:
                    ev = self._emit(t, crossed)
                    if ev:
                        events.append(ev)
            elif not t.emitted and t.decision.kind != "undecided":
                ev = self._emit(t, "in")
                if ev:
                    events.append(ev)
            overlays.append(self._overlay(t, q.ok))

        # Tracks that disappeared: in appearance mode, decide with whatever we saw.
        for tid in [k for k, t in self.tracks.items() if now - t.last_seen > self.lost_after]:
            t = self.tracks.pop(tid)
            if self.crossing is not None:
                self.crossing.forget(tid)
            elif not t.emitted and t.samples:
                ev = self._emit(t, "in", final=True)
                if ev:
                    events.append(ev)
        cutoff = now - self.cfg.cooldown_minutes * 60
        self.recent = {k: v for k, v in self.recent.items() if v > cutoff}
        return events, overlays

    def flush(self) -> list[dict]:
        """Finalise every open track (end of a video file, or shutdown)."""
        events = []
        for tid in list(self.tracks):
            t = self.tracks.pop(tid)
            if self.crossing is None and not t.emitted and t.samples:
                ev = self._emit(t, "in", final=True)
                if ev:
                    events.append(ev)
        return events

    def _overlay(self, t: Track, good: bool) -> Overlay:
        d = t.decision
        if d.kind == "member":
            label, color = f"#{t.track_id} {d.name or '?'} {d.confidence:.2f} ({d.votes})", GREEN
        elif d.kind == "unknown":
            label, color = f"#{t.track_id} unknown {d.confidence:.2f}", RED
        else:
            label, color = f"#{t.track_id} {len(t.samples)} samples", AMBER if good else GREY
        if t.emitted and t.emitted != "skipped":
            label += f" [{t.emitted}]"
        return Overlay(t.box, label, color)


def annotate(frame: np.ndarray, overlays: list[Overlay], line=None, info: str = "") -> np.ndarray:
    import cv2

    img = frame.copy()
    if line and len(line) == 2:
        cv2.line(img, tuple(map(int, line[0])), tuple(map(int, line[1])), (255, 200, 0), 2)
        cv2.putText(img, "IN ->", tuple(map(int, line[1])), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 200, 0), 1)
    for o in overlays:
        x1, y1, x2, y2 = (int(v) for v in o.box)
        cv2.rectangle(img, (x1, y1), (x2, y2), o.color, 2)
        cv2.putText(img, o.label, (x1, max(12, y1 - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, o.color, 1, cv2.LINE_AA)
    if info:
        cv2.putText(img, info, (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
    return img
