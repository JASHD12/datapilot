# Serving API

`datapilot serve-api` (or `uvicorn datapilot.serving.app:create_serving_app --factory`) starts the public-facing API. The local workbench (`datapilot serve`) mounts the same `/v1` routes.

| Route | Purpose |
|---|---|
| `GET /health`, `GET /ready` | liveness / readiness (model loaded, log writable) |
| `GET /metrics` | Prometheus metrics (requests, latency, predictions, probability distribution) |
| `GET /v1/models` | bundle version, metrics vs baselines, model card, `synthetic` flag |
| `POST /v1/predict/late-delivery` | probability, risk band, top linear reasons |
| `POST /v1/predict/delivery-days` | predicted days, top linear reasons |
| `POST /v1/predict/batch`, `/batch/csv` | bulk scoring; `X-API-Key` required when `DATAPILOT_API_KEY` is set |
| `GET /v1/monitoring/drift` | PSI of logged traffic vs the training window |

Inputs are order-time fields only; unknown fields (e.g. `delivery_days`, `review_rating`) are rejected with 422.

Environment: `DATAPILOT_MODEL_DIR` (trained bundle), `DATAPILOT_STATE_DIR`, `DATAPILOT_API_KEY`, `DATAPILOT_RATE_LIMIT` (default `60/minute`), `DATAPILOT_MAX_BODY_BYTES`, `DATAPILOT_MAX_BATCH_ROWS`, `DATAPILOT_CORS_ORIGINS`.

Without `DATAPILOT_MODEL_DIR` the API trains a bundle on the **synthetic** fixture and reports `synthetic: true` everywhere. Its outputs carry no real-world meaning. A real bundle is produced by the data-dependent pipeline (see `docs/HANDOVER_PLAN.md`, WP1.3-1.4).

Bundles record SHA-256 hashes of artifacts, verified on load. Only load bundles you created: joblib uses pickle.

## Guarded SQL (`datapilot.agent`)

`QueryRunner` executes read-only SQL over allow-listed DataFrames. Layers: sqlglot parse (single SELECT/WITH/UNION), table allow-list, no table functions or file/system functions, enforced LIMIT, DuckDB `enable_external_access=false` + locked configuration, and a timeout via interrupt. It is the safety layer for the future text-to-SQL agent; no LLM is wired yet.

## Monitoring stack

`docker compose --profile monitoring up` adds Prometheus (scrapes `/metrics`) and Grafana with a provisioned "DataPilot API" dashboard (`ops/grafana/`). `--profile mlops` adds an MLflow server.

Status: API, guard and dashboard JSON are covered by tests/validation; the Docker image and compose stack have **not** been built or run in the authoring environment (no Docker daemon).
