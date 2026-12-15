# Prediction and analyst API

`datapilot serve-api` exposes the versioned API and interactive docs. The public Docker image starts `datapilot.analyst.api:create_public_app`, which also serves the approved static frontend. The single-user `datapilot serve` command binds the workbench to loopback and additionally allows local uploads and model training. Never expose the local workbench as the public application. See [deployment and rollback](DEPLOYMENT.md).

## Try a prediction

Run `datapilot serve-api --host 127.0.0.1` from an editable checkout and use another terminal.

```sh
curl -fsS http://127.0.0.1:7860/v1/predict/late-delivery \
  -H 'Content-Type: application/json' \
  -d '{"order_value":59.99,"freight_value":7.39,"promised_days":24.237465277777776,"items_count":1}'
```

The pinned reference returns approximately `0.4494998060`. The legacy response key `late_probability` is an uncalibrated balanced logistic score. Its bands are illustrative. Ridge estimates may extrapolate to invalid negative durations. A warning accompanies such an output to preserve browser/API parity.

The default mode loads the browser's exact balanced logistic and ridge exports and verifies a SHA-256 digest covering both models, the dataset fingerprint and source archive digest. Missing or altered artifacts stop startup. The four order-time inputs are item price total excluding freight in BRL, freight in BRL, promised duration in days and a positive integer item count. The Olist endpoints reject missing values, unused distance or category fields, and outcome data. Single and batch responses identify the source, bundle version and synthetic status. The checked-in test replays the complete 400-row sampled holdout against the four-term formula.

## Endpoints

| Route | Behavior |
|---|---|
| `GET /health` | Liveness only |
| `GET /ready` | Requires both delivery models and the analyst. When logging is on it also checks a rolled-back database write. A deployed image includes the release ID. |
| `GET /metrics` | Prometheus request, latency, prediction, score and analyst counters |
| `GET /v1/models` | Reference version, feature list, holdout metrics, provenance, limitations and drift reference availability |
| `POST /v1/predict/late-delivery`, `/v1/predict/delivery-days` | Single prediction and leading linear contributions, in log-odds or days |
| `POST /v1/predict/batch`, `/v1/predict/batch/csv` | JSON `orders` array or multipart `file` using the same schema. Returns both scores per row. Requires `X-API-Key` when configured. |
| `GET /v1/monitoring/drift` | Choose `model=late_delivery` or `delivery_days` and `channel=single` or `batch`. Uses the active bundle and synthetic status only. |
| `POST /v1/analyst/ask` | A bounded question and optional language, routed only to typed tools for the public study |
| `GET /v1/analyst/version`, `/v1/analyst/examples` | Runtime planner, retrieval method, limits and example questions |
| `GET /v1/evaluations/latest` | Published automatic evaluation report |

## Model and monitoring settings

- Keep `DATAPILOT_MODEL_MODE=olist` for the public export. Explicit `synthetic` mode creates a demonstration bundle in the serving state directory. The analyst always answers from the published Olist study. Fixture scores carry no real-world meaning.
- A configured `DATAPILOT_MODEL_DIR` takes precedence. Only load a locally produced, trusted joblib directory. Hash checks detect changes and cannot make untrusted pickle files safe. `datapilot train-demo --out models/demo` creates a synthetic example.
- `DATAPILOT_LOG_PREDICTIONS=0` disables per-order logging and reports `logging_disabled` in the public image. With local logging on, SQLite records the active features and scores under `DATAPILOT_STATE_DIR`. The default Olist export has no training histograms, so drift reports `reference_unavailable`. Older bundles with only a shared all-row reference also have no usable histogram.
- Newly trained bundles compute a separate reference per task from post-purge training rows. The last 5,000 matching events are compared using the population stability index (PSI), with a 30-event minimum. Single requests, batch rows, fixture traffic, other bundle versions and unlabelled legacy rows are kept separate. PSI indicates distribution shift. It does not measure model accuracy.
- `DATAPILOT_RATE_LIMIT` defaults to 60 requests per minute per route and remote address in this process. `DATAPILOT_MAX_BATCH_ROWS` defaults to 1,000. `DATAPILOT_MAX_BODY_BYTES` defaults to 1,000,000 bytes for versioned POST requests including streamed bodies and multipart overhead. Local dataset and document routes enforce their own file limits.
- `DATAPILOT_API_KEY` protects batch endpoints only. Do not distribute it to browsers. `DATAPILOT_CORS_ORIGINS` sets the exact allowed browser origins. CORS does not authenticate callers.

The development command `docker compose --profile monitoring up` adds Prometheus and a provisioned Grafana dashboard on loopback. The optional `mlops` profile adds an MLflow server. These are local services. Their presence does not establish hosted monitoring or experiment tracking.
