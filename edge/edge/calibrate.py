"""`python -m edge calibrate`: click two points on a camera frame to set the door line."""

import logging
import time

from .capture import LatestFrameReader, resize_max_width
from .config import Config, save_line

log = logging.getLogger("gymgate.edge.calibrate")


def grab_frame(source: str, max_width: int, timeout: float = 15):
    reader = LatestFrameReader(source, realtime=False).start()
    deadline = time.time() + timeout
    try:
        while time.time() < deadline:
            frame, _ = reader.latest()
            if frame is not None:
                return resize_max_width(frame, max_width)
            time.sleep(0.1)
    finally:
        reader.stop()
    raise RuntimeError(f"no frame from the camera within {timeout:.0f}s; check the source/RTSP URL")


def calibrate(cfg: Config, points: str | None = None, snapshot: str | None = None) -> int:
    import cv2

    if points:
        x1, y1, x2, y2 = (int(v) for v in points.split(","))
        line = [[x1, y1], [x2, y2]]
    else:
        frame = grab_frame(cfg.source, cfg.max_width)
        if snapshot:
            cv2.imwrite(snapshot, frame)
            log.info("saved a frame to %s; pick two points there and rerun with --points x1,y1,x2,y2", snapshot)
            return 0
        clicks: list[list[int]] = []
        title = "Click two points across the doorway (Enter to save, r to reset, q to cancel)"

        def on_mouse(event, x, y, *_):
            if event == cv2.EVENT_LBUTTONDOWN and len(clicks) < 2:
                clicks.append([x, y])

        cv2.namedWindow(title)
        cv2.setMouseCallback(title, on_mouse)
        while True:
            img = frame.copy()
            for p in clicks:
                cv2.circle(img, tuple(p), 5, (0, 200, 255), -1)
            if len(clicks) == 2:
                cv2.line(img, tuple(clicks[0]), tuple(clicks[1]), (255, 200, 0), 2)
                cv2.putText(img, "people walking IN should cross from left to right of this arrow",
                            (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2)
                cv2.arrowedLine(img, tuple(clicks[0]), tuple(clicks[1]), (255, 200, 0), 2)
            cv2.imshow(title, img)
            key = cv2.waitKey(20) & 0xFF
            if key == ord("r"):
                clicks.clear()
            elif key == ord("q"):
                cv2.destroyAllWindows()
                return 1
            elif key in (13, 10) and len(clicks) == 2:
                break
        cv2.destroyAllWindows()
        line = clicks
    if cfg.path is None:
        print(f"line: {line}")
        return 0
    save_line(cfg.path, line)
    print(f"Saved line {line} to {cfg.path}. Run with --debug and walk through the door: "
          "if entries show as exits, set invert_direction: true.")
    return 0
