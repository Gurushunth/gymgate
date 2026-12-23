# Licences

GymGate is sold to gyms, so every model and library must allow commercial use. Check this file before adding anything.

## Face models (the part that matters most)

| Model | Used for | Source | Licence | Commercial use |
| --- | --- | --- | --- | --- |
| YuNet (`face_detection_yunet_2026may.onnx`, `_2023mar.onnx`) | Face detection | [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) | MIT | Yes |
| SFace (`face_recognition_sface_2021dec.onnx`) | Face embeddings (128-d) | [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) | Apache-2.0 | Yes |

`python -m face_core.download` fetches them and verifies SHA-256 checksums taken from the OpenCV Zoo repository.

### Deliberately not used

| Thing | Why |
| --- | --- |
| InsightFace pretrained packs (`buffalo_l`, `antelopev2`, ...) | The library is MIT, but the pretrained weights are for non-commercial research only. Commercial use needs a separate licence from InsightFace. |
| Ultralytics YOLO (YOLOv8-face etc.) | AGPL-3.0. Embedding it in a paid product needs an Ultralytics Enterprise Licence. YuNet already does face detection. |

If accuracy on real gym footage is not good enough, the upgrade path is a commercially licensed recognition model behind the same `FaceEngine` interface (`face_core/face_core/types.py`). Every stored embedding records its `model_name`, and embeddings from different models are never compared, so a model change only needs members to be re-enrolled.

## Libraries

| Library | Licence |
| --- | --- |
| OpenCV (`opencv-python`, `opencv-python-headless`) | Apache-2.0 |
| trackers (ByteTrack implementation, Roboflow) | Apache-2.0 |
| supervision (Roboflow) | MIT |
| NumPy | BSD-3-Clause (and compatible) |
| FastAPI, Pydantic, SQLAlchemy, PyJWT, PyYAML, APScheduler, pgvector-python | MIT |
| Uvicorn, httpx | BSD-3-Clause |
| asyncpg | Apache-2.0 |
| ReportLab (open-source edition) | BSD |
| React, React Router, TanStack Query, supabase-js, Tailwind CSS, Radix Dialog, sonner, qrcode, clsx, tailwind-merge | MIT |
| lucide-react | ISC |
| Barlow and Barlow Condensed fonts (@fontsource) | SIL Open Font License 1.1 |
| pgvector (Postgres extension, provided by Supabase) | PostgreSQL Licence |

## Services

Supabase and the Meta WhatsApp Business Cloud API are paid/metered services under their own terms. WhatsApp business-initiated messages need pre-approved templates and are billed per message by Meta.
