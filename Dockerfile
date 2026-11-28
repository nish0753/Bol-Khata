# Bol-Khata: one container serving the React app and the FastAPI backend (Cloud Run ready).

# ---- 1. Build the frontend -------------------------------------------------------------
FROM node:22-alpine AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Empty API URL = call the API on the same origin (the backend serves this build).
ENV VITE_API_URL=""
RUN npm run build

# ---- 2. Python runtime -----------------------------------------------------------------
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8080 \
    FRONTEND_DIST=/app/frontend/dist \
    BOLKHATA_DB_PATH=/data/Bol-Khata.db \
    TTS_CACHE_DIR=/data/tts_cache

WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install -r requirements.txt

COPY backend/ ./
COPY --from=frontend /app/frontend/dist /app/frontend/dist

# Run as a non-root user; /data holds the SQLite file and TTS cache.
RUN useradd --create-home --uid 10001 app && mkdir -p /data && chown -R app:app /data
USER app

EXPOSE 8080
# Cloud Run sets $PORT. One worker: SQLite is a single local file.
CMD ["sh", "-c", "exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8080} --proxy-headers --forwarded-allow-ips='*'"]
