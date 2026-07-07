# Runs both the API and the ingest worker (override CMD for the worker).
FROM python:3.13-slim

WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml ./
COPY app ./app
RUN uv pip install --system --no-cache .

EXPOSE 8081
# Worker:  python -m app.workers.ingest_worker
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8081"]
