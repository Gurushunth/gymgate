"""YuNet (detection) + SFace (recognition) from OpenCV Zoo. Runs on CPU, no extra runtime needed."""

import threading
from pathlib import Path

import numpy as np

from .download import MODELS, default_dir
from .types import Face, normalize


class ModelsMissing(RuntimeError):
    pass


def _pick(models_dir: Path, name: str) -> Path:
    path = models_dir / name
    if not path.exists():
        raise ModelsMissing(
            f"{path} not found. Run `python -m face_core.download` (or set FACE_MODELS_DIR) first."
        )
    return path


class OpenCVEngine:
    model_name = "opencv-sface-2021dec"
    dim = 128

    def __init__(
        self,
        models_dir: str | Path | None = None,
        det_score: float = 0.7,
        nms: float = 0.3,
        max_side: int = 1280,
    ):
        import cv2

        self._cv2 = cv2
        models_dir = Path(models_dir or default_dir())
        # OpenCV 5's ONNX Runtime engine needs YuNet with dynamic input dims.
        yunet = "face_detection_yunet_2026may.onnx" if int(cv2.__version__.split(".")[0]) >= 5 else (
            "face_detection_yunet_2023mar.onnx"
        )
        assert yunet in MODELS
        self.detector_path = _pick(models_dir, yunet)
        self.recognizer_path = _pick(models_dir, "face_recognition_sface_2021dec.onnx")
        self.detector = cv2.FaceDetectorYN.create(str(self.detector_path), "", (320, 320), det_score, nms, 5000)
        self.recognizer = cv2.FaceRecognizerSF.create(str(self.recognizer_path), "")
        self.max_side = max_side
        self._lock = threading.Lock()  # the OpenCV objects are not thread-safe

    def _fit(self, image: np.ndarray) -> np.ndarray:
        h, w = image.shape[:2]
        scale = self.max_side / max(h, w)
        if scale >= 1:
            return image
        return self._cv2.resize(image, (int(w * scale), int(h * scale)), interpolation=self._cv2.INTER_AREA)

    def prepare(self, image_bgr: np.ndarray) -> np.ndarray:
        """Downscale very large photos. Call once and pass the result to detect() and embed()."""
        return self._fit(image_bgr)

    def detect(self, image_bgr: np.ndarray) -> list[Face]:
        h, w = image_bgr.shape[:2]
        with self._lock:
            self.detector.setInputSize((w, h))
            _, rows = self.detector.detect(image_bgr)
        if rows is None:
            return []
        faces = []
        for r in rows:
            x, y, bw, bh = (float(v) for v in r[:4])
            faces.append(
                Face(
                    box=(x, y, x + bw, y + bh),
                    score=float(r[14]),
                    landmarks=np.asarray(r[4:14], dtype=np.float32).reshape(5, 2),
                    raw=np.asarray(r, dtype=np.float32),
                )
            )
        return faces

    def embed(self, image_bgr: np.ndarray, face: Face) -> np.ndarray:
        if face.raw is None:
            raise ValueError("face has no detector row; detect it with this engine first")
        with self._lock:
            aligned = self.recognizer.alignCrop(image_bgr, face.raw)
            feat = self.recognizer.feature(aligned)
        return normalize(feat)
