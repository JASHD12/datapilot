# DataPilot → Werkstudent AI/ML/DS portfolio: improvement and handover plan

## Context

`JASHD12/datapilot` (v0.4.0) is a careful, honest project: FastAPI + pandas/scikit-learn workbench, real Olist data (96,470 orders, 40,423 reviews), chronological validation, review NLP study, multilingual retrieval study (TF-IDF / E5 / RRF), grounded Llama 3.1 generation on Cloudflare Workers AI, 11 pytest files, static demo on Cloudflare Pages.

What holds it back for German Werkstudent hiring (ML engineer, data scientist and GenAI roles, weighted equally):
1. **Headline result is negative.** The delivery models lose to the median baseline. Recruiters skim, so the first number they see should be a model that beats a baseline.
2. **No production ML signals.** The API is local-only. There is no model registry, no versioned `/predict` serving, no monitoring or drift checks, no data validation, no lint or type checks, and the CI is blocked by the GitHub Actions billing lock.
3. **No SQL or analytics engineering.** German DS job ads almost always ask for SQL.
4. **No deep learning.** Fine-tuning a transformer is still only a roadmap item.
5. **Website.** One 116 KB hand-written `frontend/app.js` with a dense sidebar "workbench" UI. It has a lot of caveats and no 30-second recruiter path, no case-study pages and no DE/EN switch. It loads Google Fonts remotely, which is a GDPR risk in Germany (LG München 2022), and it has no Impressum or Datenschutz page.
6. **README and CV wording** are hedged. Bullets don't lead with outcomes.

Decisions taken: rebuild the frontend in **React + Vite + TypeScript**. Optimise **balanced** across ML engineering/MLOps, data science and GenAI. Add an **always-on free-tier Python backend** on Hugging Face Spaces (Docker).

Rule that is never relaxed: keep the project's integrity culture. Every published number must come from a run the agent actually performed and recorded. Limitations stay, but move to a "Limitations" section on each case study instead of sitting inline everywhere.

---

## Handover rules for the implementing agent

- Work on branch `claude/adoring-keller-rafiuv`. Do one work package (WP) per commit series, keep the order below, and tick each WP's acceptance criteria before moving on.
- Reuse existing code and don't rewrite it: `src/datapilot/ml.py` (`_features`, `_preprocessor`, `_split`, `run_classification`, `run_regression`, `run_forecast`), `olist.py` (adapter), `store.py` (`RunStore`, `fingerprint`), `knowledge.py`, `retrieval_study.py`, `review_study.py`, `generation_study.py`, `public_demo.py`, and the frontend modules `browser-training.js`, `semantic-search.js` and `generation-core.js`, plus all `frontend/*.json` artifacts.
- Keep the existing checks passing: `pytest`, `scripts/build_*.py --check`, `scripts/check_research.py`, `npm run test:browser`.
- **Owner-only steps** (flag them, don't fake them): Kaggle download of the Olist zip (or a Kaggle token through the credential tool), Cloudflare/HF/API tokens, human review of generated answers and retrieval labels, Impressum personal details, the CV PDF, and resolving the GitHub Actions billing lock (public repos get free Actions minutes).
- Don't put any model identifiers or secrets in commits. Add new deps to `pyproject.toml` extras and regenerate `requirements*.lock`.

---

## Phase 0: Engineering foundation (≈1 day)

**WP0.1 Code quality tooling**
- Add `ruff` (lint + format), `mypy` (strict on `src/datapilot/serving/` and new modules, lenient elsewhere), `pre-commit`, `pytest-cov`. Configure them in `pyproject.toml`.
- Add a `Makefile` with these targets: `install`, `lint`, `typecheck`, `test`, `serve`, `pipeline`, `web-dev`, `web-build`, `docker`.
- Acceptance: `make lint typecheck test` passes. Coverage is reported, with a target of ≥80% on new code.

**WP0.2 CI/CD rework** (`.github/workflows/`)
- `ci.yml`: Python 3.11/3.12 matrix, ruff, mypy, pytest with coverage, the existing artifact checks, node browser tests, web `npm ci && lint && typecheck && vitest && build`, and `docker build`.
- `deploy-web.yml`: on `main`, run `wrangler pages deploy` (secret `CLOUDFLARE_API_TOKEN`) to replace the manual Direct Upload described in `docs/DEPLOYMENT.md`.
- `deploy-api.yml`: on `main`, push to the HF Space (secret `HF_TOKEN`).
- `uptime.yml`: a cron that pings `/health` and the site.
- Add Dependabot and CodeQL.
- Note in the PR that the Actions billing lock must be cleared by the owner.

**WP0.3 Repo presentation**: issue/PR templates, `CONTRIBUTING.md`, `CHANGELOG.md` (Keep a Changelog), badges (CI, coverage, license, live demo, API status), and GitHub topics.

## Phase 1: ML that wins plus production serving (ML engineering/MLOps core, ≈4–5 days)

**WP1.1 Data validation**: add `pandera` schemas for raw and prepared Olist frames in `src/datapilot/schemas.py`. Call them in `olist.py` and in the upload path in `api.py`.

**WP1.2 SQL / analytics layer (DS signal)**
- New `analytics/` directory with a **dbt-duckdb** project: `staging` → `intermediate` → `marts` (`fct_orders`, `dim_sellers`, `dim_customers`, `mart_delivery_kpis`, `mart_review_kpis`).
- Point-in-time feature SQL (seller historical late rate, using only orders delivered before the purchase timestamp). Add dbt tests (unique, not_null, relationships) and dbt docs.
- `olist.py` gets a `load_from_duckdb()` path.
- Acceptance: `dbt build` passes and the marts feed WP1.3.

**WP1.3 Feature engineering + gradient boosting (fix the headline)**
- New features: seller–customer haversine distance (from Olist `geolocation`), product weight/volume, freight ratio, the gap between the seller's promised estimate and the purchase date, Brazilian holiday and weekday calendar, seller and category point-in-time history, and customer-state × seller-state pair.
- Add LightGBM (and optionally CatBoost) to `ml.py` next to the existing estimators. Tune with Optuna using `TimeSeriesSplit` inside the training window only. Calibrate the late-delivery probabilities (isotonic) and add SHAP global and local explanations.
- **Evaluation integrity**: declare a new frozen final test period before tuning, record it in `docs/BENCHMARKS.md`, and keep the old negative results as history.
- Report MAE vs the median baseline, PR-AUC/F1 vs the majority baseline, calibration (Brier), and a cost-based threshold.
- Acceptance: results come from an actual run and are logged in MLflow. If the model still doesn't beat the baseline, publish that honestly and add a residual-analysis section.

**WP1.4 Experiment tracking + registry**: use the existing `tracking` extra (MLflow). Log params, metrics, artifacts, the data fingerprint (`store.fingerprint`) and the dataset version. Register `late_delivery` and `delivery_days` models with `champion`/`challenger` aliases. Promote with `scripts/promote_model.py`, using a metric gate against the current champion. Export the champion to the **ONNX** format (skl2onnx/onnxmltools) for serving and the browser.

**WP1.5 Pipeline orchestration**: add a `dvc.yaml` with the stages ingest → dbt build → features → train → evaluate → export (raw data stays out of git and a local DVC cache is fine). Add the `datapilot pipeline` CLI command to `cli.py` as a wrapper.

**WP1.6 Production serving API** (new `src/datapilot/serving/`)
- Versioned routes `POST /v1/predict/late-delivery`, `POST /v1/predict/delivery-days` and `POST /v1/predict/batch` (CSV/JSON, capped), plus `GET /v1/models` (version, metrics, training-data window, model card). Pydantic request/response schemas with examples, and SHAP top-k reasons in each response.
- Loads the ONNX champion via onnxruntime at startup.
- Operations: `/health` and `/ready`, structured JSON logging with request IDs, Prometheus `/metrics` (`prometheus-fastapi-instrumentator`), rate limiting (`slowapi`), API-key auth on write/upload routes, CORS allow-list for the Pages domain, and request size limits.
- Keep the existing workbench routes in `api.py` working by mounting the new router.
- Tests: contract tests and a load smoke test (`locust` file, recorded p50/p95 latency into `docs/BENCHMARKS.md`).

**WP1.7 Monitoring and drift**: log predictions (features + output, no PII) to SQLite or DuckDB through `RunStore`. Add a `scripts/drift_report.py` that compares a recent window against the training window with **Evidently** (or PSI/KS), producing an HTML report and a JSON summary. Add a `GET /v1/monitoring/drift` endpoint that serves the latest summary, plus a scheduled workflow that regenerates it from a simulated "production" replay of a later Olist period.

**WP1.8 Containerisation**: multi-stage `Dockerfile` (uv or pip-wheel builder, slim runtime, non-root user, `HEALTHCHECK`, model artifacts baked in from a GitHub Release asset). Update `compose.yaml` with api + mlflow + prometheus + grafana (a provisioned dashboard JSON in `ops/grafana/`).

**WP1.9 Deploy backend**: a Hugging Face Space (Docker SDK, port 7860) running the serving API. Add `space/README.md` metadata, cold-start handling in the frontend, and a fallback to in-browser ONNX/coefficients when the API is asleep.

## Phase 2: Deep learning + GenAI (≈4 days)

**WP2.1 Transformer fine-tuning (PyTorch/HF)**: fine-tune `xlm-roberta-base` (or `distilbert-base-multilingual-cased`) for Portuguese review rating groups. Use the chronological splits from `review_study.py`. Training runs in a Kaggle or Colab notebook (`notebooks/finetune_reviews.ipynb`) plus `src/datapilot/dl/train_reviews.py`, logged to MLflow. Compare against TF-IDF (macro-F1 0.6475) with bootstrap CIs, reusing the code in `review_study.py`. Export to ONNX (quantised int8), serve at `/v1/predict/review-sentiment`, and push the model card to the HF Hub. Requires owner GPU access (Kaggle free tier).

**WP2.2 Text-to-SQL "chat with your data" agent**
- New `src/datapilot/agent/`. A tool-calling LLM queries the DuckDB marts from WP1.2. Guardrails: `sqlglot` parse + SELECT-only + table allow-list + LIMIT injection + timeout + read-only DuckDB connection. It returns SQL, a result table and a chart spec.
- Provider-agnostic: Workers AI Llama on the free tier by default, an optional key for a stronger model. Reuse the citation/abstention patterns from `generation_study.py`.
- Eval set: 30 owner-reviewed questions with gold SQL. Metrics are execution accuracy, refusal correctness and latency, published in `docs/AGENT_STUDY.md`.

**WP2.3 RAG productionisation**: promote the hybrid RRF retrieval (already evaluated in `retrieval_study.py`) into the serving API as `/v1/ask`. Add an optional multilingual cross-encoder reranker evaluated against the declared baselines. Add LLM-as-judge faithfulness and answer-relevance scoring alongside the pending human review. Add prompt/version tracking and token/cost/latency logging.

**WP2.4 MCP server**: `src/datapilot/mcp_server.py` exposing `predict_late_delivery`, `query_marts` (guarded SQL), `search_evidence` and `get_model_card` as MCP tools. Document it in the README.

## Phase 3: Website rebuild in React + Vite + TS (≈4–5 days)

**WP3.1 Scaffold** a new `web/` directory: Vite + React 19 + TypeScript strict, React Router, TanStack Query, Tailwind + shadcn/ui, Recharts (or ECharts), `@fontsource` self-hosted fonts (**no Google Fonts CDN**), i18n with `react-i18next` (**EN + DE**), ESLint and Prettier, Vitest, Playwright, and Lighthouse CI (targets ≥90 for perf, a11y, best-practices and SEO). Keep `frontend/` until parity, then archive it under `legacy/`.

**WP3.2 Information architecture** (recruiter-first):
- `/` **Home**: a hero with one sentence on who the owner is and what they build, a "Werkstudent, available from …" badge, and 3 KPI cards (real numbers from WP1.3/2.1/2.2). Then a "What I built" grid of 4 case-study cards, a tech-stack strip, and CTAs for CV (PDF), GitHub, LinkedIn and the API docs.
- `/projects/delivery-prediction`, `/projects/review-nlp`, `/projects/rag-and-agent`, `/projects/mlops`: case-study template with problem → data → approach → results (charts) → architecture diagram → **Limitations** (collapsible) → code links.
- `/playground`: live tabs for predict a delivery (form → API, with fallback to the browser model), review sentiment, ask the data (text-to-SQL agent), evidence search, and browser training (port `browser-training.js` as a typed Web Worker).
- `/experiments`: MLflow-style run table and model cards from exported JSON.
- `/monitoring`: drift summary and API status (pulls `/v1/monitoring/drift`, `/metrics` summary).
- `/about`: short bio, skills matrix, DE/EN language levels, contact.
- `/impressum` and `/datenschutz`: templates for the owner to complete. Use cookieless Cloudflare Web Analytics only.

**WP3.3 Port logic**: wrap `browser-training.js`, `semantic-search.js` and `generation-core.js` as TS modules with `.d.ts` types (or convert them). Reuse the existing JSON artifacts through a typed `web/src/data/` loader with zod validation. Keep the Cloudflare `_worker.js` generation route (`scripts/build_generation_worker.mjs`) working with the new `dist`.

**WP3.4 Design and quality**: a clean light/dark theme, responsive down to 360 px, keyboard and screen-reader pass, OG/Twitter cards, `sitemap.xml`, JSON-LD `Person` + `SoftwareSourceCode`, and a 404 page. Add Playwright e2e for each route and each playground tab, including the API-down fallback.

## Phase 4: Docs and career packaging (≈1 day)

- **README rewrite**: a 30-second summary at the top (GIF demo, live links, a results table vs baselines, an architecture diagram of web → API → models/MLflow/DuckDB/LLM). Then quickstart (`make` / `docker compose up`), project structure, and a "Limitations & integrity" section with links to the existing study docs.
- Update `docs/ARCHITECTURE.md` (new Mermaid diagram), `docs/DEPLOYMENT.md` (CI/CD-based deployment), `docs/ROADMAP.md` (mark the done items) and `docs/WALKTHROUGH.md` (new interview exercises for serving, drift, dbt and the agent).
- Add model cards (`docs/model_cards/*.md`) and a data card update.
- **`docs/CV.md`**: EN + DE bullet sets written in an action + method + measured result form, filled only with recorded numbers. Add an ATS keyword list for German ads: Python, SQL, pandas, scikit-learn, PyTorch, Hugging Face, LightGBM, MLflow, DVC, dbt, DuckDB, FastAPI, Docker, CI/CD, GitHub Actions, LLM/RAG, agents, MCP, monitoring, DSGVO/GDPR.
- Owner checklist: pin the repo, GitHub profile README, LinkedIn "Featured" link, a 2-minute Loom walkthrough, and the Kaggle notebook link.

---

## Critical files

- Modify: `src/datapilot/ml.py`, `olist.py`, `api.py`, `cli.py`, `store.py`, `pyproject.toml`, `Dockerfile`, `compose.yaml`, `.github/workflows/*`, `README.md`, `docs/*.md`
- New: `src/datapilot/{schemas.py,serving/,dl/,agent/,mcp_server.py}`, `analytics/` (dbt), `dvc.yaml`, `ops/grafana/`, `space/`, `notebooks/`, `web/`, `scripts/{promote_model.py,drift_report.py}`

## Suggested order and dependencies

P0 → WP1.1 → WP1.2 → WP1.3 → WP1.4 → WP1.6 → WP1.8/1.9 → WP1.7 → WP2.2 (needs WP1.2) → WP2.3 → WP2.1 (needs owner GPU) → WP2.4 → P3 (can start in parallel after P0, using the existing JSON artifacts, then wire in the APIs) → P4.
If time is short, the minimum high-impact set is WP0.1–0.2, WP1.2, WP1.3, WP1.4, WP1.6, WP1.9, WP2.2, WP3.1–3.2 and the README/CV rewrite.

## Verification

- `make lint typecheck test` passes. Coverage ≥80% on new modules. The existing `scripts/build_*.py --check`, `scripts/check_research.py` and `npm run test:browser` still pass.
- `dbt build` is green and `dvc repro` runs end to end from the Olist zip, producing MLflow runs and a registered champion.
- `docker compose up` brings up the API (`/docs`, `/health`, `/metrics`, `/v1/predict/*` returning valid predictions plus reasons), MLflow and Grafana with the dashboard populated after a locust run.
- `scripts/drift_report.py` produces an HTML report and a JSON summary, and `/v1/monitoring/drift` serves it.
- Agent eval script prints execution accuracy on the 30-question set. Malicious SQL (DROP, multi-statement, unlisted tables) is rejected in tests.
- `cd web && npm run build && npx playwright test` passes. Lighthouse CI ≥90. No requests to `fonts.googleapis.com` (checked in an e2e test). DE/EN toggle works. The playground falls back gracefully when the API is down.
- After deploy, the Pages URL and the HF Space URL are both live, and the uptime workflow is green.
- Every number in the README, CV and website traces back to a recorded MLflow run or a JSON artifact.

---

## Progress log

- **Phase 0 done** (tooling, CI/CD, repo hygiene).
- **Data-free parts of Phase 1 done**: WP1.1 (pandera contracts on uploads; Olist adapter not yet wired), WP1.6 (serving API on synthetic bundle; ONNX/SHAP pending real model), WP1.7 (PSI drift on logged traffic; Evidently report pending), WP1.8 (Dockerfile + compose + Grafana written, not built), guarded SQL layer (WP2.2 foundation). See `docs/SERVING.md`.
- **Blocked on the Olist archive**: WP1.2 dbt marts, WP1.3 features/LightGBM/frozen test period, WP1.4 MLflow registry + ONNX export, WP1.5 DVC, drift replay, real bundle for the Space.
- **Not verified**: Docker build, compose stack, Hugging Face deployment, GitHub Actions runs.
- **Website (WP3.1-3.4, first cut) done**: `web/` React + Vite + TS, 4 case studies, playground, EN/DE, legal templates, legacy workbench kept at `/workbench/`. Verified with vitest (7 tests) and a Playwright run against the built site and live API (all routes, DE switch, API-down state, no external hosts, no mobile overflow). **Not done**: Tailwind/shadcn (plain CSS used instead), experiments and monitoring pages, in-browser model fallback, Lighthouse CI, Playwright suite in the repo, sitemap/OG image polish. **Owner actions**: fill `web/src/site.ts` (availability, LinkedIn, email, CV), complete the Impressum/Datenschutz placeholders, set `VITE_API_URL` once the API is hosted.
