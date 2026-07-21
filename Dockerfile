# syntax=docker/dockerfile:1
FROM node:22-alpine AS frontend-build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ORIGINGUARD_DB=/app/var/originguard.db \
    ORIGINGUARD_STATIC_DIR=/app/static
WORKDIR /app
RUN groupadd --system originguard && useradd --system --gid originguard originguard
COPY pyproject.toml ./
COPY src/ ./src/
RUN pip install --no-cache-dir .
COPY --from=frontend-build /build/frontend/dist/ /app/static/
RUN mkdir -p /app/var && chown -R originguard:originguard /app
USER originguard
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"]
CMD ["uvicorn", "originguard.api:app", "--host", "0.0.0.0", "--port", "8000"]
