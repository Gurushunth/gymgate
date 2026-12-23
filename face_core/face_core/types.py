from dataclasses import dataclass, field
from typing import Protocol

import numpy as np


@dataclass
class Face:
    """A detected face in image pixel coordinates."""

    box: tuple[float, float, float, float]  # x1, y1, x2, y2
    score: float
    # (5, 2): right eye, left eye, nose tip, right mouth corner, left mouth corner (YuNet order)
    landmarks: np.ndarray
    # Engine-specific detector output needed for alignment (YuNet: the 15-value row)
    raw: np.ndarray | None = None

    @property
    def width(self) -> float:
        return self.box[2] - self.box[0]

    @property
    def height(self) -> float:
        return self.box[3] - self.box[1]

    @property
    def size(self) -> float:
        return min(self.width, self.height)

    @property
    def center(self) -> tuple[float, float]:
        return ((self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2)


@dataclass
class Quality:
    ok: bool
    score: float  # 0..1, higher is better; used to pick the best frames of a track
    size: float
    sharpness: float
    frontal: float  # 0..1, 1 = looking straight at the camera
    det_score: float
    reasons: list[str] = field(default_factory=list)


class FaceEngine(Protocol):
    """Everything that produces embeddings goes through this, so the API and the edge always agree.
    Embeddings from different model_name values are never compared."""

    model_name: str
    dim: int

    def detect(self, image_bgr: np.ndarray) -> list[Face]: ...

    def embed(self, image_bgr: np.ndarray, face: Face) -> np.ndarray:
        """Return an L2-normalised float32 vector of length dim."""
        ...


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    a = np.asarray(a, dtype=np.float32).ravel()
    b = np.asarray(b, dtype=np.float32).ravel()
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    return float(np.dot(a, b) / denom) if denom else 0.0


def normalize(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, dtype=np.float32).ravel()
    n = float(np.linalg.norm(v))
    return v / n if n else v
