# --- builder: installs the locked dependencies ---
FROM python:3.12-slim AS builder

COPY --from=astral/uv:0.10.9 /uv /bin/uv

# Compile bytecode for a faster start; copy files because the cache is another filesystem;
# always use the Python from the base image
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

WORKDIR /app
# Only the dependency files: this layer stays cached until one of them changes
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev

# --- model: a separate stage, downloaded again only when the script changes ---
FROM python:3.12-slim AS model

COPY scripts/download_model.py ./
RUN python download_model.py /models/bge-m3

# --- runtime: no uv, no build cache, no root ---
FROM python:3.12-slim AS runtime

RUN useradd --system --no-create-home app

WORKDIR /app
COPY --from=builder /app/.venv ./.venv
COPY --from=model /models /models
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

ENV PATH="/app/.venv/bin:$PATH" \
    EMBEDDING_MODEL_DIR=/models/bge-m3 \
    ORT_DISABLE_TELEMETRY=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ENVIRONMENT=production \
    BACKEND_HOST=0.0.0.0 \
    BACKEND_PORT=8000

USER app
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=8s --start-period=15s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=7)"]

CMD ["python", "-m", "app"]
