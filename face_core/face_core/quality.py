"""Engine-independent checks for whether a face crop is good enough to embed."""

import numpy as np

from .types import Face, Quality


def _sharpness(image_bgr: np.ndarray, face: Face) -> float:
    import cv2

    h, w = image_bgr.shape[:2]
    x1, y1, x2, y2 = (int(round(v)) for v in face.box)
    x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
    if x2 - x1 < 4 or y2 - y1 < 4:
        return 0.0
    crop = cv2.cvtColor(image_bgr[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    crop = cv2.resize(crop, (112, 112), interpolation=cv2.INTER_AREA)  # scale-independent
    return float(cv2.Laplacian(crop, cv2.CV_64F).var())


def _frontal(face: Face) -> float:
    lm = np.asarray(face.landmarks, dtype=np.float32).reshape(-1, 2)
    if lm.shape[0] < 3:
        return 0.0
    right_eye, left_eye, nose = lm[0], lm[1], lm[2]
    eye_dist = float(np.linalg.norm(left_eye - right_eye))
    if eye_dist < 1e-3:
        return 0.0
    eye_mid = (left_eye + right_eye) / 2
    yaw = abs(float(nose[0] - eye_mid[0])) / eye_dist  # 0 when the nose sits between the eyes
    roll = abs(float(np.degrees(np.arctan2(left_eye[1] - right_eye[1], left_eye[0] - right_eye[0]))))
    roll = min(roll, 180 - roll)
    yaw_score = max(0.0, 1.0 - yaw / 0.5)
    roll_score = max(0.0, 1.0 - roll / 35.0)
    return round(min(yaw_score, roll_score), 3)


def assess(
    image_bgr: np.ndarray,
    face: Face,
    *,
    min_size: float = 60,
    min_sharpness: float = 40.0,
    min_frontal: float = 0.45,
    min_det_score: float = 0.75,
) -> Quality:
    size = face.size
    sharp = _sharpness(image_bgr, face)
    frontal = _frontal(face)
    reasons = []
    if size < min_size:
        reasons.append(f"face too small ({int(size)}px, need {int(min_size)}px)")
    if sharp < min_sharpness:
        reasons.append("image too blurry")
    if frontal < min_frontal:
        reasons.append("face turned away from the camera")
    if face.score < min_det_score:
        reasons.append("face not clearly visible")
    score = (
        0.35 * min(1.0, size / (2 * min_size))
        + 0.25 * min(1.0, sharp / (3 * min_sharpness))
        + 0.25 * frontal
        + 0.15 * float(face.score)
    )
    return Quality(not reasons, round(score, 3), size, round(sharp, 1), frontal, float(face.score), reasons)
