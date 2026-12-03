# ==================== Stage 1: Build React Web UI ====================
FROM node:22-alpine AS frontend-builder

WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci

COPY vite.config.js jsconfig.json ./
COPY frontend ./frontend
RUN npm run build

# ==================== Stage 2: Python Runtime ====================
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    HOST=0.0.0.0 \
    PORT=18080 \
    SMZDM_DATA_DIR=/app/data \
    SMZDM_LOG_DIR=/app/logs \
    ACCESS_PASSWORD=adminadmin \
    INIT_PRESET_CATEGORY=baby_trial

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY start.py ./
COPY src ./src
COPY --from=frontend-builder /build/static ./static

RUN mkdir -p /app/data/backups /app/data/images /app/logs

VOLUME ["/app/data", "/app/logs"]
EXPOSE 18080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import os, urllib.request; p = os.getenv('PORT', '18080'); urllib.request.urlopen(f'http://127.0.0.1:{p}/api/health', timeout=4)"

CMD ["python", "start.py"]
