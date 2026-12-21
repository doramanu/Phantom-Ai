# Phantom AI API: FastAPI served by uvicorn.
# Build:  docker build -t phantom-api apps/api
# Run:    docker run --env-file apps/api/.env -p 8000:8000 phantom-api

FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first, so code changes don't reinstall them (layer cache).
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app

FROM python:3.12-slim
# Run as an unprivileged user.
RUN useradd --create-home --uid 10001 phantom
WORKDIR /app
COPY --from=builder --chown=phantom:phantom /app /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
USER phantom
EXPOSE 8000
# Hosts like Render pass the port in $PORT; locally it is 8000.
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
  CMD ["sh", "-c", "python -c \"import os,urllib.request as u; u.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT','8000'), timeout=4)\""]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
