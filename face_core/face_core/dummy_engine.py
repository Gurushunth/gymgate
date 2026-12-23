"""A fake engine for UI development and tests. It recognises nobody. Never use it at a real gym."""

import hashlib

import numpy as np

from .types import Face, normalize


class DummyEngine:
    model_name = "dummy"
    dim = 128

    def prepare(self, image_bgr: np.ndarray) -> np.ndarray:
        return image_bgr

    def detect(self, image_bgr: np.ndarray) -> list[Face]:
        h, w = image_bgr.shape[:2]
        s = min(h, w) * 0.5
        x1, y1 = (w - s) / 2, (h - s) / 2
        cx, cy = w / 2, h / 2
        lm = np.array(
            [[cx - s * 0.18, cy - s * 0.1], [cx + s * 0.18, cy - s * 0.1], [cx, cy + s * 0.05],
             [cx - s * 0.14, cy + s * 0.22], [cx + s * 0.14, cy + s * 0.22]],
            dtype=np.float32,
        )
        return [Face(box=(x1, y1, x1 + s, y1 + s), score=0.99, landmarks=lm)]

    def embed(self, image_bgr: np.ndarray, face: Face) -> np.ndarray:
        seed = int.from_bytes(hashlib.sha256(np.ascontiguousarray(image_bgr).tobytes()).digest()[:8], "little")
        return normalize(np.random.default_rng(seed).standard_normal(self.dim))
