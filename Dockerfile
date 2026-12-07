# syntax=docker/dockerfile:1
FROM python:3.12-slim AS builder
WORKDIR /build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY pyproject.toml README.md LICENSE requirements.lock ./
COPY src ./src
RUN python -m venv /opt/venv && /opt/venv/bin/pip install -r requirements.lock && /opt/venv/bin/pip install --no-deps .

FROM python:3.12-slim AS runtime
RUN useradd --create-home --uid 10001 app
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 DATAPILOT_ROOT=/app DATAPILOT_STATE_DIR=/data
WORKDIR /app
COPY --chown=app:app frontend ./frontend
COPY --chown=app:app data ./data
RUN mkdir -p /data && chown app:app /data
# Optional trained bundle (models/champion). Without it the API trains a labelled synthetic demo bundle.
COPY --chown=app:app models ./models
USER app
EXPOSE 8000 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/health'%os.environ.get('PORT','8000'),timeout=4)"
CMD ["sh", "-c", "exec uvicorn datapilot.serving.app:create_serving_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
