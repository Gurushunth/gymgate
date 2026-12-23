"""Pipeline tests with a scripted face engine: no models or camera needed."""

import numpy as np
import pytest

from edge.config import Config, Recognition
from edge.gallery import Gallery
from edge.geometry import CrossingDetector, side
from edge.pipeline import Pipeline
from edge.store import Store
from face_core import Face, normalize

DIM = 16
RNG = np.random.default_rng(0)
IDENTITIES = {name: normalize(RNG.standard_normal(DIM)) for name in ["asha", "ravi", "stranger"]}


def face_at(x, y, who, size=110):
    lm = np.array([[x + size * 0.3, y + size * 0.4], [x + size * 0.7, y + size * 0.4], [x + size * 0.5, y + size * 0.6],
                   [x + size * 0.35, y + size * 0.8], [x + size * 0.65, y + size * 0.8]], np.float32)
    f = Face(box=(x, y, x + size, y + size), score=0.95, landmarks=lm)
    f.who = who
    return f


class ScriptedEngine:
    model_name, dim = "scripted", DIM

    def __init__(self):
        self.next_faces = []

    def detect(self, image):
        return self.next_faces

    def embed(self, image, face):
        noise = np.random.default_rng(int(face.box[0] * 7 + face.box[1])).standard_normal(DIM) * 0.25
        return normalize(IDENTITIES[face.who] + noise)


def textured_frame():
    # Random texture so the sharpness check passes.
    return np.random.default_rng(1).integers(0, 255, (720, 1280, 3), dtype=np.uint8)


class Clock:
    def __init__(self):
        self.t = 1_000_000.0

    def __call__(self):
        return self.t


def make(trigger="line", role="entry", line=None):
    gallery = Gallery()
    gallery.load(["m-asha", "m-ravi"], ["Asha", "Ravi"], np.stack([IDENTITIES["asha"], IDENTITIES["ravi"]]))
    cfg = Config(fps=4, role=role, trigger=trigger, line=line or [[0, 400], [1280, 400]], match_threshold=0.5,
                 cooldown_minutes=10, recognition=Recognition(min_face_px=48, min_sharpness=5, min_frontal=0.3,
                                                              samples_per_track=6, min_votes=2, unknown_after_samples=4))
    engine, clock = ScriptedEngine(), Clock()
    return Pipeline(engine, gallery, cfg, clock=clock), engine, clock


def walk(p, engine, clock, who, ys, x=500, frames=None):
    frame = frames if frames is not None else textured_frame()
    out = []
    for y in ys:
        engine.next_faces = [face_at(x, y, who)] if y is not None else []
        clock.t += 0.25
        evs, _ = p.process(frame)
        out.extend(evs)
    return out


def test_side_and_crossing_direction():
    line = [[0, 400], [1280, 400]]
    assert side(line, (100, 300)) < 0 < side(line, (100, 500))
    c = CrossingDetector(line)
    assert c.update(1, (100, 300)) is None
    assert c.update(1, (100, 500)) == "in"
    assert c.update(1, (100, 300)) == "out"
    assert CrossingDetector(line, invert=True).update(2, (5, 300)) is None


def test_member_crossing_line_emits_one_entry():
    p, engine, clock = make()
    evs = walk(p, engine, clock, "asha", [150, 200, 250, 300, 350, 420, 470, 500])
    assert [e["event_type"] for e in evs] == ["entry"]
    assert evs[0]["member_id"] == "m-asha" and evs[0]["confidence"] >= 0.5
    assert evs[0]["snapshot_jpeg_b64"] is None  # paid-up members send no photo


def test_stranger_crossing_line_emits_unknown_with_snapshot():
    p, engine, clock = make()
    evs = walk(p, engine, clock, "stranger", [150, 200, 250, 300, 350, 420])
    assert [e["event_type"] for e in evs] == ["unknown_entry"]
    assert evs[0]["member_id"] is None and evs[0]["snapshot_jpeg_b64"]


def test_flagged_member_entry_carries_snapshot():
    p, engine, clock = make()
    p.flagged = {"m-ravi"}
    evs = walk(p, engine, clock, "ravi", [150, 220, 290, 360, 430])
    assert evs[0]["event_type"] == "entry" and evs[0]["snapshot_jpeg_b64"]


def test_walking_out_of_entry_camera_emits_nothing():
    p, engine, clock = make()
    assert walk(p, engine, clock, "asha", [500, 450, 420, 380, 300, 250]) == []


def test_exit_role():
    p, engine, clock = make(role="exit")
    evs = walk(p, engine, clock, "ravi", [150, 220, 290, 360, 430])
    assert [e["event_type"] for e in evs] == ["exit"] and evs[0]["member_id"] == "m-ravi"


def test_cooldown_suppresses_quick_reentry():
    p, engine, clock = make()
    assert len(walk(p, engine, clock, "asha", [150, 220, 290, 360, 430])) == 1
    walk(p, engine, clock, "asha", [None] * 20)  # track lost
    assert walk(p, engine, clock, "asha", [150, 220, 290, 360, 430]) == []
    clock.t += 11 * 60
    walk(p, engine, clock, "asha", [None] * 20)
    assert len(walk(p, engine, clock, "asha", [150, 220, 290, 360, 430])) == 1


def test_appearance_trigger_without_line():
    p, engine, clock = make(trigger="appearance")
    evs = walk(p, engine, clock, "asha", [300, 305, 310, 315])
    assert [e["event_type"] for e in evs] == ["entry"]
    evs = walk(p, engine, clock, "stranger", [None] * 12 + [300, 302, 304, 306, 308, 310])
    assert [e["event_type"] for e in evs] == ["unknown_entry"]


def test_tiny_faces_are_never_reported():
    p, engine, clock = make()
    frame = textured_frame()
    out = []
    for y in [150, 250, 350, 450]:
        engine.next_faces = [face_at(500, y, "asha", size=30)]
        clock.t += 0.25
        out.extend(p.process(frame)[0])
    assert out == []


def test_store_queue_and_cache(tmp_path):
    s = Store(tmp_path)
    s.enqueue({"client_event_id": "a" * 10, "event_type": "entry"})
    s.enqueue({"client_event_id": "a" * 10, "event_type": "entry"})  # idempotent
    assert s.queue_depth() == 1
    s.retry_later(["a" * 10])
    assert s.due() == []  # backing off
    s.ack(["a" * 10])
    assert s.queue_depth() == 0
    s.replace_all_embeddings([{"id": "e1", "member_id": "m1", "display_name": "A", "model_name": "x", "vector": [3, 4]},
                              {"id": "e2", "member_id": "m2", "display_name": "B", "model_name": "y", "vector": [1, 0]}])
    ids, names, mat = s.load_embeddings("x")
    assert ids == ["m1"] and mat[0].tolist() == pytest.approx([0.6, 0.8])
    s.delete_embeddings(["e1"])
    assert s.load_embeddings("x")[0] == []
