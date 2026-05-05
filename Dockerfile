# syntax=docker/dockerfile:1.7
# -----------------------------------------------------------------------------
# Stage 1: builder — compile any native wheels, then pip-install into a
# throwaway prefix that we'll copy into the slim runtime stage.
# -----------------------------------------------------------------------------
FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

# build-essential is needed by psycopg2-binary's fallback path and any
# source-only wheels. We drop it in the runtime stage.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

COPY requirements.txt ./

# Install the CPU-only torch wheel first. The default PyPI index serves the
# CUDA-enabled build (~2GB of NVIDIA runtime libs we never use on Fargate).
# Pinning the CPU wheel here cuts image size by ~1.8GB and build time by
# ~3-4 min vs the default.
RUN pip install --upgrade pip && \
    pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu \
        --extra-index-url https://pypi.org/simple \
        torch && \
    pip install --no-cache-dir -r requirements.txt && \
    find /usr/local/lib/python3.11 -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true && \
    find /usr/local/lib/python3.11 -type d -name tests -exec rm -rf {} + 2>/dev/null || true

# -----------------------------------------------------------------------------
# Stage 2: runtime — slim image, just python + installed site-packages + app.
# -----------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

# Only runtime deps. curl is kept for container healthchecks; git/build tools
# are dropped.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        libpq5 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python packages + any bin entry points from the builder.
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

WORKDIR /app

COPY . /app/

RUN mkdir -p /app/models /app/data /app/exports /app/logs

ENV PYTHONPATH=/app \
    MODEL_CACHE_DIR=/app/models \
    PYTHONUNBUFFERED=1 \
    AUTO_INGEST_INTERVAL_MIN=30 \
    AUTO_INGEST_MAX_PER_CYCLE=5 \
    LOCAL_MODEL_ID=Qwen/Qwen2.5-1.5B-Instruct

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
