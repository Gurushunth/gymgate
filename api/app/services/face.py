"""Face enrollment: photos in, embeddings out. Photos are not kept unless the coach asks for a profile photo."""

import threading
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import FaceEmbedding, Gym, Member

_engine = None
_lock = threading.Lock()


class EngineUnavailable(RuntimeError):
    pass


def get_engine():
    global _engine
    with _lock:
        if _engine is None:
            from face_core import load_engine

            s = get_settings()
            try:
                kwargs = {"models_dir": s.face_models_dir} if s.face_engine == "opencv" and s.face_models_dir else {}
                _engine = load_engine(s.face_engine, **kwargs)
            except Exception as e:  # noqa: BLE001
                raise EngineUnavailable(str(e)) from e
    return _engine


def set_engine(engine) -> None:
    global _engine
    _engine = engine


def decode_image(data: bytes) -> np.ndarray | None:
    import cv2

    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    return img


@dataclass
class EnrollResult:
    added: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


async def enroll_images(
    session: AsyncSession,
    gym: Gym,
    member: Member,
    images: list[tuple[str, bytes]],
    *,
    min_size: float = 80,
    relaxed: bool = False,
) -> EnrollResult:
    """Compute embeddings for each photo. Reject photos with no face, several faces, or poor quality."""
    from face_core import assess, cosine

    engine = get_engine()
    res = EnrollResult()
    new_vectors = []
    for filename, data in images:
        img = decode_image(data)
        if img is None:
            res.rejected.append({"filename": filename, "reasons": ["not an image"]})
            continue
        img = engine.prepare(img) if hasattr(engine, "prepare") else img
        faces = engine.detect(img)
        if not faces:
            res.rejected.append({"filename": filename, "reasons": ["no face found"]})
            continue
        faces.sort(key=lambda f: f.size, reverse=True)
        # A second face that is nearly as large means we can't tell who this photo is of.
        if len(faces) > 1 and faces[1].size > 0.6 * faces[0].size:
            res.rejected.append({"filename": filename, "reasons": ["more than one face in the photo"]})
            continue
        q = assess(
            img,
            faces[0],
            min_size=40 if relaxed else min_size,
            min_sharpness=15 if relaxed else 40,
            min_frontal=0.3 if relaxed else 0.45,
            min_det_score=0.6 if relaxed else 0.75,
        )
        if not q.ok:
            res.rejected.append({"filename": filename, "reasons": q.reasons})
            continue
        vec = engine.embed(img, faces[0])
        new_vectors.append(vec)
        row = FaceEmbedding(
            gym_id=gym.id,
            member_id=member.id,
            embedding=[float(x) for x in vec],
            model_name=engine.model_name,
            quality_score=q.score,
        )
        session.add(row)
        res.added.append({"filename": filename, "quality": q.score})

    if new_vectors:
        # Warn if these photos look like someone else who is already enrolled.
        others = await session.execute(
            select(FaceEmbedding.embedding, Member.name, Member.id)
            .join(Member, Member.id == FaceEmbedding.member_id)
            .where(
                FaceEmbedding.gym_id == gym.id,
                FaceEmbedding.member_id != member.id,
                FaceEmbedding.model_name == engine.model_name,
            )
        )
        best: dict = {}
        for emb, name, mid in others:
            score = max(cosine(np.asarray(emb, dtype=np.float32), v) for v in new_vectors)
            if score >= gym.match_threshold and score > best.get(mid, (0, ""))[0]:
                best[mid] = (score, name)
        for score, name in sorted(best.values(), reverse=True)[:3]:
            res.warnings.append(f"Looks similar to {name} (match {score:.2f}). Check this is the right person.")
    await session.flush()
    return res
