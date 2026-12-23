"""Line-crossing maths, kept separate so it is easy to test."""


def side(line, point) -> float:
    """>0 on one side of the directed line start->end, <0 on the other, 0 on it."""
    (x1, y1), (x2, y2) = line
    px, py = point
    return (x2 - x1) * (py - y1) - (y2 - y1) * (px - x1)


def within_segment(line, point, margin: float = 0.15) -> bool:
    """True if the point projects onto the segment (with a little margin past each end)."""
    (x1, y1), (x2, y2) = line
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return False
    t = ((point[0] - x1) * dx + (point[1] - y1) * dy) / length2
    return -margin <= t <= 1 + margin


def iou(a, b) -> float:
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


class CrossingDetector:
    """Reports when a track's anchor point moves from one side of the line to the other.

    Direction "in" means the anchor moved from the negative to the positive side of start->end
    (flip with invert=True). A track must spend min_frames on a side before a crossing counts, which
    filters out jitter right on the line.
    """

    def __init__(self, line, invert: bool = False, min_frames: int = 1):
        self.line = line
        self.invert = invert
        self.min_frames = min_frames
        self._state: dict = {}  # track_id -> (sign, frames_on_sign)

    def update(self, track_id, point) -> str | None:
        if not within_segment(self.line, point):
            return None
        s = side(self.line, point)
        if s == 0:
            return None
        sign = 1 if s > 0 else -1
        prev = self._state.get(track_id)
        if prev is None:
            self._state[track_id] = (sign, 1)
            return None
        prev_sign, frames = prev
        if sign == prev_sign:
            self._state[track_id] = (sign, frames + 1)
            return None
        self._state[track_id] = (sign, 1)
        if frames < self.min_frames:
            return None
        went_in = sign > 0
        if self.invert:
            went_in = not went_in
        return "in" if went_in else "out"

    def forget(self, track_id) -> None:
        self._state.pop(track_id, None)
