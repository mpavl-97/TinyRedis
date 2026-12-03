# syntax=docker/dockerfile:1
FROM python:3.13-slim AS base

WORKDIR /app
COPY main.py .

FROM base AS test

COPY pyproject.toml .
COPY tests/ tests/
RUN python -m pip install --no-cache-dir ".[dev]"
CMD ["python", "-m", "pytest", "-v"]

FROM base AS runtime

EXPOSE 6379
CMD ["python", "-u", "main.py"]
