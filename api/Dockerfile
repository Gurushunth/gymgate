# Build from the repo root:  docker build -f api/Dockerfile -t gymgate-api .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# OpenCV headless still needs these shared libraries
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 && rm -rf /var/lib/apt/lists/*

COPY face_core /app/face_core
COPY api /app/api
RUN pip install /app/face_core /app/api tzdata

# Face models for enrollment (~39 MB), verified by checksum
ENV FACE_MODELS_DIR=/app/models
RUN python -m face_core.download --dir /app/models

WORKDIR /app/api
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers"]
