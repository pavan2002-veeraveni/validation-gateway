# syntax=docker/dockerfile:1.7

# ==============================================================================
# Stage 1: Build React + TypeScript Frontend (Vite)
# ==============================================================================
FROM node:22-alpine AS frontend-builder

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json* ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY frontend/ ./

# Empty string keeps requests same-origin (/api/*) when served by FastAPI
ARG VITE_API_BASE_URL=""
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

RUN npm run build


# ==============================================================================
# Stage 2: Install Python Dependencies into Isolated Virtualenv
# ==============================================================================
FROM python:3.12-slim AS backend-builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install --upgrade pip \
    && pip install -r /tmp/requirements.txt


# ==============================================================================
# Stage 3: Hardened Non-Root Production Runtime Image
# ==============================================================================
FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.title="validation-gateway" \
      org.opencontainers.image.description="Full Stack Validation Gateway (FastAPI + React SPA)" \
      org.opencontainers.image.version="1.0.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    APP_ENV=production \
    PORT=8000 \
    DATABASE_URL=sqlite:////app/data/validation_gateway.db \
    QUARANTINE_DIR=/app/quarantine \
    STATIC_DIR=/app/static

RUN groupadd --system appgroup \
    && useradd --system --gid appgroup --create-home appuser

WORKDIR /app

# Copy Python virtualenv and application artifacts
COPY --from=backend-builder /opt/venv /opt/venv
COPY backend/app /app/app
COPY backend/alembic /app/alembic
COPY backend/alembic.ini /app/alembic.ini
COPY backend/scripts /app/scripts
COPY --from=frontend-builder /frontend/dist /app/static

# Writable runtime directories for SQLite, quarantine isolation, and benchmark exports
RUN mkdir -p /app/data /app/quarantine /app/artifacts \
    && chown -R appuser:appgroup /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\", \"8000\")}/api/health', timeout=4)"]

# Run Alembic migrations, then exec uvicorn as PID 1 for clean signal handling
CMD ["sh", "-c", "python -m alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
