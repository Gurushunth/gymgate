"""Download the OpenCV Zoo face models and verify their checksums.

    python -m face_core.download [--dir PATH]

YuNet (face detection) is MIT licensed, SFace (face recognition) is Apache-2.0. Both come from
https://github.com/opencv/opencv_zoo. See docs/LICENSES.md.
"""

import argparse
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

_BASE = "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models"

MODELS = {
    # Dynamic input shape; required by OpenCV 5.x
    "face_detection_yunet_2026may.onnx": (
        f"{_BASE}/face_detection_yunet/face_detection_yunet_2026may.onnx",
        "ebafce4e3c118d6554634be5c27ab333b4c047a9a8c3faf1d7cf93101c22f0f0",
        229738,
    ),
    # Fixed input shape; what OpenCV 4.x expects
    "face_detection_yunet_2023mar.onnx": (
        f"{_BASE}/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        232589,
    ),
    "face_recognition_sface_2021dec.onnx": (
        f"{_BASE}/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
        38696353,
    ),
}


def default_dir() -> Path:
    return Path(os.environ.get("FACE_MODELS_DIR") or Path.home() / ".gymgate" / "models")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def is_valid(path: Path, expected_sha: str) -> bool:
    return path.exists() and sha256(path) == expected_sha


def download(dest: Path | None = None, force: bool = False) -> Path:
    dest = Path(dest or default_dir())
    dest.mkdir(parents=True, exist_ok=True)
    for name, (url, digest, size) in MODELS.items():
        target = dest / name
        if not force and is_valid(target, digest):
            print(f"ok      {name}")
            continue
        print(f"fetch   {name} ({size / 1e6:.1f} MB)")
        tmp = target.with_suffix(".part")
        urllib.request.urlretrieve(url, tmp)
        got = sha256(tmp)
        if got != digest:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"checksum mismatch for {name}: expected {digest}, got {got}")
        tmp.replace(target)
        print(f"saved   {target}")
    return dest


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dir", type=Path, default=None, help=f"default: {default_dir()}")
    p.add_argument("--force", action="store_true")
    args = p.parse_args(argv)
    try:
        path = download(args.dir, args.force)
    except Exception as e:  # noqa: BLE001
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"\nModels are in {path}. Set FACE_MODELS_DIR={path} if you used a custom --dir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
