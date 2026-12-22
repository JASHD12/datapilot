# syntax=docker/dockerfile:1
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS builder
WORKDIR /input
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.lock requirements-semantic.lock ./
RUN python -m venv /opt/venv && /opt/venv/bin/python -m pip install -r requirements-semantic.lock && /opt/venv/bin/python -m pip check
# Both a root checkout and a staged Space are reduced to the same explicit file list.
COPY . .
RUN python scripts/package_release.py space --out /release

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 app && mkdir -p /app/artifacts /home/app/state \
    && chown app:app /app/artifacts /home/app/state
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /release/ /app/
ENV PATH="/opt/venv/bin:$PATH" HOME=/home/app PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PORT=7860 DATAPILOT_ROOT=/app DATAPILOT_STATE_DIR=/home/app/state DATAPILOT_LOG_PREDICTIONS=0 \
    DATAPILOT_RETRIEVAL_DIR=/app/artifacts DATAPILOT_RELEASE_MANIFEST=/app/release-manifest.json \
    DATAPILOT_PROXY_HOPS=1 DATAPILOT_SQL_SANDBOX=1 DATAPILOT_MCP=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false
WORKDIR /app
USER app
# The downloader accepts only the pinned E5 and cross-encoder files with matching SHA-256 digests.
RUN python scripts/benchmark_analyst_retrieval.py --download-models-only
EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
  CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/ready'%os.environ['PORT'],timeout=4)"
CMD ["sh", "-c", "exec uvicorn datapilot.analyst.api:create_public_app --factory --host 0.0.0.0 --port ${PORT:-7860}"]
