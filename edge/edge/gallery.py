"""In-memory matrix of enrolled embeddings for fast cosine matching."""

import threading

import numpy as np


class Gallery:
    def __init__(self):
        self._lock = threading.Lock()
        self.member_ids: list[str] = []
        self.names: list[str] = []
        self.matrix = np.zeros((0, 0), np.float32)

    def load(self, member_ids: list[str], names: list[str], matrix: np.ndarray) -> None:
        with self._lock:
            self.member_ids, self.names, self.matrix = member_ids, names, matrix

    def __len__(self) -> int:
        return len(self.member_ids)

    def best(self, vec: np.ndarray) -> tuple[str | None, str | None, float]:
        """Best (member_id, display_name, score) for one L2-normalised vector. Several embeddings per member are
        compared and the highest wins."""
        with self._lock:
            if not self.member_ids or self.matrix.shape[1] != vec.shape[0]:
                return None, None, 0.0
            scores = self.matrix @ vec
            i = int(np.argmax(scores))
            return self.member_ids[i], self.names[i], float(scores[i])

    def name_of(self, member_id: str) -> str:
        with self._lock:
            try:
                return self.names[self.member_ids.index(member_id)]
            except ValueError:
                return "?"
