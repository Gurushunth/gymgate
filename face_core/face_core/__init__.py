"""Shared face engine for GymGate. Both the API (enrollment) and the edge (matching) use this package,
so embeddings always come from the same model. Every stored embedding records engine.model_name."""

from .quality import assess
from .types import Face, FaceEngine, Quality, cosine, normalize


def load_engine(name: str = "opencv", **kwargs) -> FaceEngine:
    if name == "opencv":
        from .opencv_engine import OpenCVEngine

        return OpenCVEngine(**kwargs)
    if name == "dummy":
        from .dummy_engine import DummyEngine

        return DummyEngine()
    raise ValueError(f"unknown face engine {name!r} (expected 'opencv' or 'dummy')")


__all__ = ["Face", "FaceEngine", "Quality", "assess", "cosine", "load_engine", "normalize"]
