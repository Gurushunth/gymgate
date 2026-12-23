"""`python -m edge test-accuracy`: run the recognition pipeline over a recorded clip, offline, and report.

Use this on a few minutes of footage from the gym's real camera before going live. It shows how big faces
are at the door, how often people are recognised, and how fast the PC is.
"""

import json
import time
from collections import Counter

from .capture import resize_max_width
from .config import Config
from .gallery import Gallery
from .pipeline import Pipeline, annotate
from .store import Store


def test_accuracy(cfg: Config, engine, source: str, every: int | None, out_video: str | None, as_json: bool) -> int:
    import cv2

    store = Store(cfg.data_dir)
    gallery = Gallery()
    gallery.load(*store.load_embeddings(engine.model_name))
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        print(f"cannot open {source}")
        return 1
    native_fps = cap.get(cv2.CAP_PROP_FPS) or 25
    step = every or max(1, round(native_fps / cfg.fps))
    t_video = [0.0]
    pipeline = Pipeline(engine, gallery, cfg, clock=lambda: t_video[0])
    timings = {"detect_ms": [], "frame_ms": []}
    sizes, events, writer = [], [], None
    orig_detect = engine.detect

    def timed_detect(img):
        t0 = time.perf_counter()
        faces = orig_detect(img)
        timings["detect_ms"].append((time.perf_counter() - t0) * 1000)
        sizes.extend(f.size for f in faces)
        return faces

    engine.detect = timed_detect
    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            idx += 1
            if idx % step:
                continue
            t_video[0] = idx / native_fps
            frame = resize_max_width(frame, cfg.max_width)
            t0 = time.perf_counter()
            evs, overlays = pipeline.process(frame)
            timings["frame_ms"].append((time.perf_counter() - t0) * 1000)
            for e in evs:
                e = {k: v for k, v in e.items() if k != "snapshot_jpeg_b64"}
                e["video_time_s"] = round(t_video[0], 1)
                e["name"] = gallery.name_of(e["member_id"]) if e["member_id"] else None
                events.append(e)
            if out_video:
                img = annotate(frame, overlays, cfg.line if pipeline.trigger == "line" else None, f"t={t_video[0]:.1f}s")
                if writer is None:
                    writer = cv2.VideoWriter(out_video, cv2.VideoWriter_fourcc(*"mp4v"), cfg.fps,
                                             (img.shape[1], img.shape[0]))
                writer.write(img)
        # People still in view when the clip ends
        for e in pipeline.flush():
            e = {k: v for k, v in e.items() if k != "snapshot_jpeg_b64"}
            e["video_time_s"] = round(t_video[0], 1)
            e["name"] = gallery.name_of(e["member_id"]) if e["member_id"] else None
            events.append(e)
    finally:
        engine.detect = orig_detect
        cap.release()
        if writer is not None:
            writer.release()

    def pct(xs, p):
        xs = sorted(xs)
        return round(xs[min(len(xs) - 1, int(len(xs) * p))], 1) if xs else None

    kinds = Counter(e["event_type"] for e in events)
    report = {
        "frames_processed": pipeline.stats["frames"],
        "faces_detected": pipeline.stats["faces"],
        "tracks": pipeline.stats["tracks"],
        "embeddings_computed": pipeline.stats["embeddings"],
        "gallery_size": len(gallery),
        "trigger": pipeline.trigger,
        "events": dict(kinds),
        "recognised_share": round(kinds["entry"] / max(1, kinds["entry"] + kinds["unknown_entry"]), 2),
        "face_size_px": {"median": pct(sizes, 0.5), "p10": pct(sizes, 0.1), "p90": pct(sizes, 0.9)},
        "detect_ms": {"median": pct(timings["detect_ms"], 0.5), "p95": pct(timings["detect_ms"], 0.95)},
        "frame_ms": {"median": pct(timings["frame_ms"], 0.5), "p95": pct(timings["frame_ms"], 0.95)},
        "max_sustainable_fps": round(1000 / pct(timings["frame_ms"], 0.95), 1) if timings["frame_ms"] else None,
        "event_log": events,
    }
    if as_json:
        print(json.dumps(report, indent=2, default=str))
        return 0
    print(f"\nProcessed {report['frames_processed']} frames (every {step}th), {report['tracks']} people tracked")
    print(f"Events: {dict(kinds) or 'none'}   recognised: {report['recognised_share']:.0%} of entries")
    fs = report["face_size_px"]
    print(f"Face size at the door: median {fs['median']}px (p10 {fs['p10']}, p90 {fs['p90']}); "
          f"need >= {cfg.recognition.min_face_px}px to match")
    print(f"Speed: {report['frame_ms']['median']} ms/frame median, p95 {report['frame_ms']['p95']} ms "
          f"-> up to ~{report['max_sustainable_fps']} fps on this PC")
    for e in events:
        who = e["name"] or "unknown"
        conf = f" conf {e['confidence']:.2f}" if e.get("confidence") else ""
        print(f"  {e['video_time_s']:>7.1f}s  {e['event_type']:<14} {who}{conf}  (track {e['track_id']})")
    if fs["median"] and fs["median"] < cfg.recognition.min_face_px:
        print("\nFaces are too small for reliable matching. Use the camera's main stream, zoom in on the door, "
              "or mount a camera at head height facing the entrance.")
    if not len(gallery):
        print("\nThe gallery is empty: run `python -m edge run` once (or sync) after enrolling members.")
    return 0
