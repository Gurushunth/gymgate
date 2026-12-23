"""Reads the camera on a background thread and keeps only the newest frame, so RTSP lag never builds up."""

import logging
import os
import threading
import time

import numpy as np

log = logging.getLogger("gymgate.edge.capture")

# TCP is far more reliable than UDP for RTSP over a busy gym Wi-Fi/LAN.
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")


def _open(source: str):
    import cv2

    src = int(source) if source.isdigit() else source
    cap = cv2.VideoCapture(src, cv2.CAP_FFMPEG) if isinstance(src, str) and "://" in src else cv2.VideoCapture(src)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap


class LatestFrameReader:
    def __init__(self, source: str, realtime: bool = True):
        """realtime=False reads a video file frame by frame (for test-accuracy) instead of dropping frames."""
        self.source = source
        self.realtime = realtime
        self._frame: np.ndarray | None = None
        self._ts = 0.0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.ok = False
        self.reconnects = 0
        self._thread = threading.Thread(target=self._loop, daemon=True, name="capture")

    def start(self) -> "LatestFrameReader":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        backoff = 1.0
        is_file = not self.source.isdigit() and "://" not in self.source
        while not self._stop.is_set():
            cap = _open(self.source)
            if not cap.isOpened():
                self.ok = False
                log.warning("cannot open %s, retrying in %.0fs", _redact(self.source), backoff)
                time.sleep(backoff)
                backoff = min(30.0, backoff * 2)
                self.reconnects += 1
                continue
            backoff, self.ok = 1.0, True
            fps = cap.get(5) or 25  # CAP_PROP_FPS
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    break
                with self._lock:
                    self._frame, self._ts = frame, time.time()
                if is_file and self.realtime:
                    time.sleep(1.0 / fps)  # play files at their own speed
            cap.release()
            self.ok = False
            if is_file:
                self._stop.set()
                break
            log.warning("stream from %s dropped, reconnecting", _redact(self.source))
            self.reconnects += 1

    def latest(self) -> tuple[np.ndarray | None, float]:
        with self._lock:
            return self._frame, self._ts

    @property
    def finished(self) -> bool:
        return self._stop.is_set()


def _redact(source: str) -> str:
    """Hide the camera password in logs."""
    if "://" in source and "@" in source:
        scheme, rest = source.split("://", 1)
        return f"{scheme}://***@{rest.split('@', 1)[1]}"
    return source


def resize_max_width(frame: np.ndarray, max_width: int) -> np.ndarray:
    import cv2

    h, w = frame.shape[:2]
    if w <= max_width:
        return frame
    scale = max_width / w
    return cv2.resize(frame, (max_width, int(h * scale)), interpolation=cv2.INTER_AREA)
