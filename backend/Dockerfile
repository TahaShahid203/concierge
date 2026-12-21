FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends libpq5 curl && rm -rf /var/lib/apt/lists/*
RUN pip install uv==0.5.11
WORKDIR /app
COPY requirements.in requirements-dev.in ./

FROM base AS dev
RUN uv pip install --system -r requirements-dev.in
COPY . .
RUN useradd -m app && chown -R app /app
USER app
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]

FROM base AS prod
RUN uv pip install --system -r requirements.in
COPY . .
RUN useradd -m app && chown -R app /app
USER app
HEALTHCHECK CMD curl -fsS http://localhost:8000/healthz || exit 1
CMD ["uvicorn", "config.asgi:application", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
