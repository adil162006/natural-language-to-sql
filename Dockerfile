# Build the application with the same Python version declared in pyproject.toml.
FROM ghcr.io/astral-sh/uv:python3.14-bookworm-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    CHECKPOINT_DB_PATH=/var/data/checkpoints.sqlite

WORKDIR /app

# Install third-party packages first so source changes don't invalidate this layer.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev --no-editable

ENV PATH="/app/.venv/bin:$PATH"

# Render supplies PORT; this default also makes local `docker run` work.
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn --app-dir /app/src main:app --host 0.0.0.0 --port ${PORT:-10000} --proxy-headers --forwarded-allow-ips='*'"]
