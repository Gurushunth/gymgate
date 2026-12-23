"""GymGate edge runner.

    python -m edge run [--config config.yaml] [--source rtsp://... | video.mp4 | 0] [--debug] [--record out.mp4]
    python -m edge calibrate [--source ...] [--points x1,y1,x2,y2] [--snapshot frame.jpg]
    python -m edge simulate [--count 20] [--interval 2]
    python -m edge test-accuracy --source clip.mp4 [--out annotated.mp4] [--json]
    python -m edge sync             pull the latest face data from the API once
"""

import argparse
import logging
import sys
from pathlib import Path

from .config import Config, load


def _engine(name: str):
    from face_core import load_engine
    from face_core.opencv_engine import ModelsMissing

    try:
        return load_engine(name)
    except ModelsMissing as e:
        print(f"{e}\n\nDownload the models with:  python -m face_core.download", file=sys.stderr)
        raise SystemExit(2) from e


def _config(args) -> Config:
    path = Path(args.config)
    if path.exists():
        cfg = load(path)
    elif args.cmd in ("simulate", "sync", "run", "calibrate"):
        print(f"{path} not found. Copy config.example.yaml to config.yaml and edit it.", file=sys.stderr)
        raise SystemExit(2)
    else:
        cfg = Config()
    if getattr(args, "source", None):
        cfg.source = args.source
    if getattr(args, "api_url", None):
        cfg.api_url = args.api_url.rstrip("/")
    if getattr(args, "device_key", None):
        cfg.device_key = args.device_key
    return cfg


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m edge", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default="config.yaml")
    p.add_argument("-v", "--verbose", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="watch the camera and send entries to the API")
    r.add_argument("--source")
    r.add_argument("--debug", action="store_true", help="show a window with boxes, names and scores")
    r.add_argument("--record", help="write an annotated video to this file")
    r.add_argument("--engine", default="opencv", choices=["opencv", "dummy"])

    c = sub.add_parser("calibrate", help="set the door line by clicking on a frame")
    c.add_argument("--source")
    c.add_argument("--points", help="x1,y1,x2,y2 instead of clicking")
    c.add_argument("--snapshot", help="just save a frame to this file (for headless PCs)")

    s = sub.add_parser("simulate", help="post fake events to demo the dashboard without a camera")
    s.add_argument("--count", type=int, default=20)
    s.add_argument("--interval", type=float, default=2.0)
    s.add_argument("--unknown-rate", type=float, default=0.12)
    s.add_argument("--exit-rate", type=float, default=0.2)
    s.add_argument("--seed", type=int)
    s.add_argument("--api-url")
    s.add_argument("--device-key")

    t = sub.add_parser("test-accuracy", help="run recognition on a recorded clip and print a report")
    t.add_argument("--source", required=True)
    t.add_argument("--every", type=int, help="process every Nth frame (default: match the configured fps)")
    t.add_argument("--out", help="write an annotated video")
    t.add_argument("--json", action="store_true")
    t.add_argument("--engine", default="opencv", choices=["opencv", "dummy"])

    sub.add_parser("sync", help="pull face data from the API once")

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = _config(args)

    if args.cmd == "run":
        from .runner import run

        return run(cfg, _engine(args.engine), debug=args.debug, record=args.record)
    if args.cmd == "calibrate":
        from .calibrate import calibrate

        return calibrate(cfg, args.points, args.snapshot)
    if args.cmd == "simulate":
        from .simulate import simulate

        return simulate(cfg, args.count, args.interval, args.unknown_rate, args.exit_rate, args.seed)
    if args.cmd == "test-accuracy":
        from .accuracy import test_accuracy

        return test_accuracy(cfg, _engine(args.engine), args.source, args.every, args.out, args.json)
    if args.cmd == "sync":
        from .client import ApiClient, sync_embeddings
        from .gallery import Gallery
        from .store import Store

        engine = _engine("opencv")
        n = sync_embeddings(ApiClient(cfg), Store(cfg.data_dir), Gallery(), cfg, engine.model_name)
        print(f"{n} embeddings for {engine.model_name} cached in {cfg.data_dir}")
        return 0
    return 1
