# Syria Tourism AI v2 — Cross-Platform Linux Server (Offline-First PWA + API + Deterministic Engines)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8765 \
    SYRIA_PWA_ENABLE_LLM=0 \
    SYRIA_TTS_BACKEND=piper \
    PIPER_MODEL_PATH=/app/audio/models/ar_JO-kareem-medium.onnx

# System dependencies: ffmpeg (Opus voice notes), espeak-ng (offline Arabic TTS fallback), curl (healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        espeak-ng \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements-server.txt /app/
RUN pip install --no-cache-dir -r requirements-server.txt

# Python for the phone page (about 15 MB), so a phone that downloaded the pack answers without a connection
COPY scripts/fetch_phone_python.py /app/scripts/
COPY web/phone_runtime.json /app/web/
RUN python scripts/fetch_phone_python.py

# Copy runtime modules (zero training/MLX artifacts required)
COPY core/ /app/core/
COPY web/ /app/web/
COPY search_geo/ /app/search_geo/
COPY planner/ /app/planner/
COPY content/ /app/content/
COPY audio/ /app/audio/
COPY agents/ /app/agents/
COPY deploy/system_prompt.txt /app/deploy/system_prompt.txt
COPY data/registry/ /app/data/registry/
COPY data/content/ /app/data/content/
COPY data/offline_pack/ /app/data/offline_pack/

# Ensure raw staging directory is not kept inside production image
RUN rm -rf /app/data/content/staging/*

EXPOSE 8765

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1

CMD ["sh", "-c", "uvicorn web.api:app --host 0.0.0.0 --port ${PORT}"]
