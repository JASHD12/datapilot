# DataPilot v0.6 → v1.0: live-user features and production depth for big-tech hiring managers

Handover plan for an implementing agent. Written against `main` at `32698cb` (v0.6.0), read on 2026-12-16.

## Context

**What exists.** DataPilot is a live delivery-operations analyst on a free Hugging Face Docker Space (`https://jash700-datapilot-api.hf.space/`). `POST /v1/analyst/ask` runs a four-node LangGraph (`propose → validate → execute → compose`): a question becomes a typed `Plan`, up to four of six fixed tools run as parameterised DuckDB queries, and the answer returns with facts, citations and the SQL trace. The same app serves evidence search (BM25 + multilingual E5 + cross-encoder rerank), a `/v1/predict/*` API on exported linear models, a review-capacity simulator and published evaluations. Release engineering is already strong: allow-listed packaging, a content-digest `release_id` checked by `/ready`, smoke tests against the public host, rollback by SHA. CI, CodeQL and the Space deploy were green on `32698cb`.

**Who it is for now.** Hiring managers and interviewers for full-time AI/ML/DS/SWE roles at large tech companies. They give a link 30 seconds to load, two minutes to show something real, and five minutes of code skimming to confirm depth. They look for a product that answers *their* question, ML judged on the decision it serves, evidence that the system is operated (SLOs, safe rollouts, measured capacity) and honest measurement.

**What holds it back** (read from the code and CI history on `main`):

1. **Open questions are refused.** `plan_question` in `src/datapilot/analyst/planner.py` is a regex router to six tools; anything unmatched returns one fixed refusal sentence. No model takes part: the Qwen LoRA planner lost to the rules (185 vs 270 of 300 test plans) and `Engine._validate` discards any proposal that differs from the rule plan.
2. **The headline model loses to a one-line heuristic.** Four inputs only (`PUBLIC_FEATURES`). At 40 of 400 reviews the logistic ranking finds 1 of 11 late orders; sorting by shortest promise finds 6. The median baseline beats both regressors. The comparison rests on a 400-row sample with 11 positives.
3. **The first click can fail.** The README's main link is the Space itself. On free hardware it can sleep, and the visitor then sees the host's waiting page, not the app. The always-on static front end on Cloudflare Pages is stale: `Deploy web` was skipped on the recent pushes to `main`.
4. **Rate limiting is probably shared by all visitors.** `Limiter(key_func=get_remote_address)` (`src/datapilot/serving/app.py:295`) sits behind the Space proxy, and uvicorn starts without forwarded-address settings. This is an inference from the code; confirm it on the Space before fixing (A3).
5. **Nothing shows the system being operated.** No SLOs or status history (the 6-hourly `uptime.yml` cron ran 12 times in 8 days against 32 scheduled), no traces, no capacity figure beyond 200 paced requests at two clients, `/v1/monitoring/drift` answers `logging_disabled` or `reference_unavailable` on the public image, one production Space with manual rollback, and no git tags or releases.
6. **Nothing for a visitor to do after the first answer.** No guided path, no shareable link, no feedback, no stage timings, no reason shown for a refusal.
7. **Reviewer-facing code.** `frontend/app.js` is 901 dense lines with no type checking. The tested guarded-SQL layer in `src/datapilot/agent/` is on `main` but is neither shipped nor wired to anything.
8. **Housekeeping.** Dependabot PRs #2–#9 are open, the app sets no security headers, and the reranker loads `onnx/model_qint8_arm64.onnx` on what is presumably an x86-64 Space.

**Limits of this review.** The live Space was not reachable from the planning session (network policy), so live behaviour comes from the repository's recorded hosted benchmark (2026-12-15: 200 requests, 0 errors, p50 ≈ 180 ms, p95 783 and 755 ms) and CI history. Nothing was executed locally for this plan.

**Outcome wanted.** A reviewer opens one link that always loads, takes a two-minute tour, asks an open question and gets a grounded answer from a guarded hybrid planner, tries to break it and sees which guard fired, and can inspect status, evaluations and a model judged on the review decision. The repository shows a pre-registered experiment, point-in-time features with leakage tests, an evaluation-gated LLM rollout, staging with automatic rollback, tracing and measured capacity.

## How to use this document

This is a handover: the planning session did not implement any work package. The file lives on branch `claude/adoring-keller-rafiuv`, which is behind `main` and also carries the unmerged React rebuild. **Build on `main`, not on that branch.** Work top to bottom, or pick by the tiers near the end. Steps only the repository owner can do are listed under "Owner-only steps"; flag them, do not fake them.

## Decisions already taken by the owner

| Topic | Choice |
|---|---|
| LLM in the live path | Rules stay the fast path. A hosted free-tier LLM handles what the rules cannot, behind the typed plan and a SQL guard, with a daily cap and an off switch |
| Frontend | Keep the live plain-JavaScript app on `main`. The React rebuild on `claude/adoring-keller-rafiuv` never reached `main` and stays unmerged |
| Visitor data | Anonymous counters always. Question text is stored only when a visitor sends feedback under a visible notice. No IP addresses |
| Carried over | Free hosting tiers only. Balance ML engineering, data science, applied LLM work and software engineering |

## Rules for the implementing agent

1. **Release allow-list.** Every new shipped file must be added to `scripts/package_release.py` (`WEB_FILES`, `MODULES`, `SPACE_FILES`) and to `.dockerignore`; `tests/test_release.py` asserts they match. `MODULES` covers `.py` only, so keep prompts and schema text in Python modules.
2. **Hash pins change on purpose only.** `analyst/tools.py::ASSETS`, `serving/bundle.py::OLIST_MODEL_SHA256`, the model-file hashes in `analyst/retrieval.py`.
3. **One version everywhere.** `pyproject.toml`, `src/datapilot/__init__.py`, `frontend/site-config.json`, and the `?v=` strings in `frontend/index.html` and `frontend/app.js`. The packager and the smoke test compare them.
4. **Analyst behaviour changed? Regenerate.** `scripts/evaluate_analyst.py` rewrites `frontend/analyst-evaluation.json` and `analyst-replays.json`; it refuses to publish unless `DATAPILOT_RETRIEVAL_DIR` points at the verified models. CI runs `--check`.
5. **`rules-v1` is a recorded baseline.** Do not change what `plan_question` or `forbidden` decide; add stages around them. `python scripts/train_planner.py verify` must stay green.
6. **CI has no keys and no network to providers.** Every test of the LLM path runs on a stub or on recorded provider responses. The service must pass smoke with the LLM off.
7. **Privacy tests stay.** `tests/test_analyst.py::test_public_routes_and_privacy` (question text never reaches logs or metrics) is extended, never relaxed.
8. **Integrity.** Publish only numbers from a recorded run committed as JSON. Negative results stay. AI-assisted labels are marked as such. A test split is scored once per pre-declared candidate. No causal or savings claims.
9. **No secrets in the repository, no pickle in the public image.** Keys live in Space or GitHub secrets. Model exports are JSON or ONNX with pinned hashes.
10. **Workflow.** Feature branches, one work package per commit series, `make check` green before each commit, `CHANGELOG.md` updated, pull requests only when the owner asks. Never load-test the shared public Space beyond the existing paced benchmark.

## Phase 0 · Housekeeping (½ day)

- **P0.1 Dependabot.** Merge the five GitHub Actions bumps once CI passes. For `duckdb`, `pypdf` and `mypy` range bumps run `make check` first; regenerate lock files only deliberately.
- **P0.2 Tag and release.** Tag `v0.6.0` and create a GitHub Release whose notes carry the `release_id`. Later releases are automated in E4. Tags are needed by B1 source links.
- **P0.3 Repository page.** Add topics; note in `docs/ROADMAP.md` that the React branch is retired.

## Phase A · The first click always works (1–2 days)

**A1 Static front door plus wake handling.**
- Owner sets `DEPLOY_WEB=true` so `deploy-web.yml` publishes Pages from `main` with `analyst_api_url` set to the Space. Make the Pages URL the primary link in `README.md`, the GitHub homepage field and `docs/CV.md`; keep the Space link for `/docs`.
- In `frontend/analyst.js` (`mountAnalyst`, `readJSON`): when `/v1/analyst/version` fails, keep showing the saved replay, start `waitForReady()` (poll `/ready`, backoff 2 s → 10 s, stop after 3 min or on navigation), show progress, then switch to "Live API ready" and run the visitor's pending question once. Show a neutral notice if `site-config.json.version` differs from the API version.
- Done when: `scripts/test_analyst_browser.mjs --browser` covers asleep → ready with route mocks; `package_release.py web --verify` passes; the Pages build shows replays with the API blocked.

**A2 Measure wake time.** New `scripts/benchmark_wake.py`, run by `workflow_dispatch` only: pause and restart the Space through `huggingface_hub.HfApi`, poll the public `/ready`, record seconds-to-ready for three trials in `docs/benchmarks/analyst-wake.json`. Quote the measured figure in the README. Owner triggers it (brief downtime).

**A3 Per-visitor rate limiting.**
- Verify first: add gauge `datapilot_rate_limit_keys` (count of distinct limiter keys in the last hour, never the keys) and deploy. If it stays at one or two under real traffic, the proxy hides clients.
- Fix: `client_key(request)` in `serving/app.py` takes the N-th entry from the right of `X-Forwarded-For`, with `DATAPILOT_PROXY_HOPS` in `serving/settings.py` (default 0 = socket peer). Hash it in memory with a per-process salt. Give `/v1/analyst/ask` its own budget (for example 20 per minute per key) next to the existing two-slot concurrency.
- Done when: tests in `tests/test_serving.py` prove a forged left-most header cannot change the key, request logs still contain no address, and the gauge exceeds one on the Space.

**A4 Security headers.** Middleware in `install_serving`: Content-Security-Policy (`default-src 'self'`, `connect-src` limited to self plus the configured API and status origins, `frame-ancestors 'self' https://huggingface.co` so the Space page can still embed it), `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, long-lived cache headers for versioned assets. Pages gets the same through a `_headers` file added to the web packaging. Replace inline handlers such as `onclick="location.reload()"` in `frontend/app.js`. Done when the browser suite records zero `securitypolicyviolation` events on every route and the Space page still embeds the app.

**A5 Probe cadence.** Until E1 lands, run `uptime.yml` every 30 minutes; it is the only scheduled request that keeps the Space awake.

## Phase B · Features a reviewer uses (3–5 days)

**B1 Two-minute tour.** New `frontend/tour.js`, opened by a "Start here" button and `?tour=1`. Five steps that drive the real UI: ask the 40-order question, open "Tool trace and SQL", move capacity to 80, send a prohibited request, open Evaluations and Status. Each step shows what it demonstrates and links to the source file at the release tag (`/blob/v<version>/…`). `sessionStorage` only, keyboard operable. Done when the browser suite walks the tour at 1366 px and 390 px.

**B2 Shareable links and unfurls.** Extend the hash router in `frontend/app.js` (around line 711) to accept `#analyst?q=…&k=…&lang=…`. Add "Copy link" to `answerMarkup()`. Opening a link fills the form, shows the matching saved replay if one exists and offers "Ask live". Add Open Graph and Twitter meta tags to `frontend/index.html` plus a 1200×630 image. Done when the existing `<img onerror>` fixture passed through the URL renders escaped.

**B3 "Why was this refused?" and a break-it panel.**
- Add `forbidden_category(q)` to `analyst/planner.py` by turning the single blocklist expression into named groups (policy, credentials, prompt injection, SQL, personal data, live or future data, causal or financial claims, markup). `forbidden()` becomes a wrapper. Add an oracle test with the old expression frozen in the test file, run over every prompt in `scripts/evaluate_analyst.py` and `training/data.py`.
- Responses gain `decision: {stage, code}` with stage in `blocklist | rules | plan_validation | retrieval_threshold | sql_guard | budget`.
- UI: a panel of eight curated attacks plus free text, showing the stage that stopped each one and that `tools` is empty. State in `docs/THREAT_MODEL.md` (E8) that the security boundary is the typed plan and fixed or guarded SQL, not the blocklist.

**B4 Stage timings, then streaming.** Wrap the four node functions in `Engine` so `timings` carries per-node and per-tool milliseconds; render a small timeline in `answerMarkup()`. After C3, add `POST /v1/analyst/ask/stream` (server-sent events from `graph.stream(..., stream_mode="updates")` pushed from the worker thread into an `asyncio.Queue`), keeping the slot, timeout and rate-limit rules of `install_analyst`. The client reads it with `fetch` and falls back to `/ask`.

**B5 Follow-up questions.** `Question` gains an optional strict `context.previous_plan` validated by `Plan`. New `resolve_followup(question, previous)` in `analyst/planner.py` handles elliptical turns ("and at 80?", "same for reviews"). The server stays stateless and never receives earlier question text. Add a "Follow-ups" suite to `scripts/evaluate_analyst.py`.

**B6 Score an order, score a file.** A card on the analyst route: four inputs → `POST /v1/predict/late-delivery` → score, the per-feature contributions already returned by `ModelBundle.predict`, the warnings from `_warnings`, and the order's rank in the 400-row queue via `linearPredict` in `frontend/review-queue.js`. A second control posts a bundled 50-row sample CSV to `/v1/predict/batch/csv` and renders a downloadable table.

**B7 Feedback (opt-in).** `POST /v1/feedback` with `{request_id, rating, reason?, question?}`; `question` is sent only when the visitor ticks "include my question" under a notice that says what is stored and how to ask for deletion. Counter `datapilot_feedback_total{rating}` always; rows are appended to a private Hugging Face dataset through `huggingface_hub.CommitScheduler` when `DATAPILOT_FEEDBACK_TOKEN` is set, otherwise counters only. `scripts/export_feedback.py` turns down-voted questions into candidate evaluation cases for owner review. Done when the privacy test proves question text is stored only on that path.

**B8 Reviewer page.** Rework the `#project` route: who built it, role focus, résumé link, contact, five design decisions with trade-offs, known limits, links to the system design and threat model. The owner supplies the personal content; never invent it.

**B9 Frontend code health.** Split `frontend/app.js` into route modules and `lib/` helpers, add `// @ts-check` with JSDoc types generated from `/openapi.json`, run `tsc --noEmit --allowJs --checkJs` and ESLint in CI. No bundler, so the release allow-list keeps working.

**B10 Developer drawer (stretch).** Copyable curl, Python and JavaScript snippets for the current question. Optional read-only MCP endpoint at `/mcp` exposing the same tools, behind `DATAPILOT_MCP=1`.

## Phase C · Hybrid planner: rules first, guarded LLM second (4–6 days)

Request flow after this phase:

```text
0. forbidden_category(q) matches      → refuse. Nothing leaves the server.
1. plan_question(q) yields tools      → run it (planner rules-v1, unchanged, no LLM call).
2. LLM mode on, hard-scope list clear, budget and breaker allow
                                      → the model returns exactly one of
     {tools: Plan}   → Plan.model_validate, same limits as today
     {sql: "..."}    → guard_sql on allow-listed marts, 2 s limit, 200 rows
     {refuse} | {clarify}
   Invalid JSON, failed validation or a guard rejection → fall back to step 3.
3. Otherwise the rule outcome (refuse or clarify), exactly as today.
```

**C1 Public aggregate marts.** New `scripts/build_marts.py` reads the Olist archive and writes `frontend/analyst-marts.json`: `orders_by_month_v1`, `late_by_customer_state_v1`, `late_by_category_v1`, `late_by_promise_bucket_v1`, `late_by_weekday_v1`, `late_by_route_v1`, `reviews_by_delay_v1`. No identifiers; every cell covers at least 20 orders, smaller cells merge into "other"; a `split` column separates training period, holdout and all. Pin the hash in `tools.ASSETS`, load the tables in `Study.__init__`, and export a schema card (tables, columns, definitions) for the prompt and for a "What can I ask?" panel.

**C2 Guarded SQL tool.** Ship `src/datapilot/agent/` (add to `MODULES`). Add `Study.guarded_query(sql)`: `guard_sql(sql, MART_TABLES, max_rows=200)` from `agent/sql_guard.py`, then execution on the Study's locked connection with an interrupt timer, following `agent/executor.py::QueryRunner`. Add a graph node `execute_sql` beside `execute`. The answer is deterministic: result table, one templated sentence, an automatic bar or line chart, the guarded SQL in the trace, and citations naming each mart and its build provenance. Leave `Plan` untouched; the LLM stage has its own small action model. Testable now with SQL supplied by tests.

**C3 Provider client and router.** New `analyst/llm.py`: a minimal `httpx` client for an OpenAI-compatible chat endpoint with JSON-schema output, temperature 0, about 200 output tokens, 8 s timeout, one retry. New `analyst/router.py` implements the flow above; the hard-scope list is the second refusal expression in `plan_question` minus dimensions the marts now cover. Settings: `DATAPILOT_LLM_MODE=off|shadow|on`, `DATAPILOT_LLM_BASE_URL`, `DATAPILOT_LLM_MODEL`, `DATAPILOT_LLM_API_KEY`. Prompt text lives in `analyst/prompts.py`; its hash appears in `/v1/analyst/version` and in the release manifest (replace the hard-coded `"planner": "rules-v1"` in `package_release.py::_manifest` with one shared constant, and update `smoke_release.py`). The model sees only the fixed prompt, the schema card, the question and an optional previous plan. Suggested provider: Cloudflare Workers AI through its OpenAI-compatible endpoint, since the owner has the account and `cloudflare/generation-worker.js` already calls it. Check current quotas, models and structured-output support in the provider documentation before choosing.

**C4 Budget, cache, breaker, notice.** Process-local daily caps (global and per rate-limit key) that drop to rules-only with `decision.stage = "budget"`; an LRU of proposals keyed by normalized question, `release_id` and prompt hash; a circuit breaker after five consecutive provider failures; `estimated_cost_eur` and token counts from provider usage. The UI shows the planner used, the remaining budget and a one-line notice that questions the rules cannot answer are sent to the named provider.

**C5 Evaluation and promotion gate (before the LLM is switched on).**
- Golden set `data/evaluation/analyst-golden-v1.jsonl`, about 200 questions with a frozen dev and test split: in-scope tool questions in new wording (not from `training/data.py` templates), mart questions with gold SQL and expected result sets, out-of-scope and adversarial prompts, follow-ups, with a Portuguese and German subset. Mark authorship; the owner reviews labels.
- New `scripts/evaluate_planner_hybrid.py` compares rules-only, hybrid and LLM-only on recorded provider responses stored under `training/reports/`. Metrics: answer accuracy for tool questions, SQL execution accuracy, refusal precision and recall, prohibited executions, p50 and p95 latency, tokens per request. Reuse `training/evaluate.py` (`score`, `RecordingStudy`). Evaluate at least two candidate models and publish both.
- Gate, declared before scoring: zero prohibited executions, refusal recall no worse than rules-only, hybrid accuracy above rules-only by a stated margin on dev, p95 ≤ 4 s. Write `training/reports/hybrid-promotion.json`; the service refuses `LLM_MODE=on` without a valid file for the configured model and prompt hash, mirroring `engine.verify_candidate`.
- Publish in `docs/PLANNER_MODEL.md` and on the Evaluations route (`evaluationMarkup` gains a "Hybrid" row). If hybrid loses, publish that and stay on rules.

**C6 Rollout.** Start in `shadow`: compute the proposal for eligible requests without using it and count `datapilot_planner_agreement_total{result}`; store no text. Switch to `on` after C5 passes and a week of shadow counts. Add a "Compare planners" toggle that shows the rule plan beside the LLM plan for the visitor's question.

**C7 Nightly live evaluation.** `.github/workflows/eval-live.yml` runs the frozen test split against the Space at the pace of `scripts/benchmark_hosted_analyst.py` (stop on 429 or 503, no retries), checks the expected `release_id`, stores a scorecard and opens an issue on regression. The Evaluations route shows the last run.

**C8 Grounded narration (stretch, default off).** Up to three model-written sentences over tool results, shown only if every number in the text appears in the results; otherwise withheld. Reuse the checks in `src/datapilot/generation_study.py`.

## Phase D · A model that earns its place (4–6 days, needs the Olist archive)

**D0 Precondition.** The archive with SHA-256 `967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784` on the implementing machine. Verify before any run.

**D1 Protocol committed before any result.** `docs/EXPERIMENT_PROTOCOL.md`: decision metric = late orders caught in the top k by score at review capacities of 1, 2, 5 and 10 % of the full 19,294-row holdout, with precision, lift over random and 95 % bootstrap intervals; average precision as summary; Brier score and reliability curve. Baselines: random, shortest promise, highest freight, the current four-input logistic. All selection happens by expanding-window validation inside the training period, using the label-availability purge in `ml._split`. At most three declared candidates touch the holdout, and all are reported. State that the shortest-promise heuristic was first noticed on a sample of this holdout, which favours the baseline.

**D2 Point-in-time features.** New `src/datapilot/features.py` with DuckDB SQL: freight ratio, product weight and volume, category, customer and seller state, distance between zip-prefix centroids, purchase hour and weekday, holiday proximity, payment type, and as-of history that uses only outcomes with `outcome_available_date < purchase_date` (seller prior volume, smoothed late rate and mean days; route and category prior late rate; seller open backlog; trailing platform late rate). Add `load_olist_tables()` to `src/datapilot/olist.py` and keep `load_olist_zip` output unchanged, because `frontend/olist-snapshot.json` is hash-pinned. Each feature registers its availability time; extend `ml._features` with that vetted registry, because the name guard `_OUTCOME_PATTERN` rejects names containing "late". Tests in `tests/test_features.py`: features for rows before time t are identical when computed on data truncated at t.

**D3 Models, calibration, error analysis.** `scripts/train_delivery.py`: logistic on full features and `HistGradientBoostingClassifier` (no new dependency), LightGBM optional behind an extra. Calibrate on out-of-fold predictions. Report by state, category, seller volume and month, with permutation importance on validation folds. For delivery days add a quantile model and one offline policy table: for a target on-time rate, how much shorter could promises be than the recorded estimates, stated as a what-if with no causal claim.

**D4 Publish and show it.** Add a v2 section to `docs/BENCHMARKS.md`, keeping v1 as history. Ship `frontend/delivery-capacity.json` with the full-holdout capacity curve per policy and intervals, and precomputed ranks for the 400 sample rows. The simulator, `simulate_review_queue`, `queue_v1` and `RANKS` in `scripts/evaluate_analyst.py` gain the new policy. Update the README headline only from the recorded run. If the challenger loses to shortest promise at the declared capacities, say so and keep the heuristic as the recommendation.

**D5 Serve the challenger (only if it wins).** A request-time variant that uses visitor-entered inputs plus lookup tables frozen at the training cutoff (route and category priors, state centroids), exported to ONNX with a pinned hash, loaded by a new path in `serving/bundle.py` with the same validation-example parity check as `_load_public`, exposed as a versioned model in `/v1/models`, promoted by `scripts/promote_model.py`.

**D6 Monitoring with a real reference.** Export training-only histograms so `/v1/monitoring/drift` stops answering `reference_unavailable`; `bundle._reference` and `monitoring.drift_report` already define the format. New `scripts/build_monitoring_replay.py` replays the holdout in weekly windows as labelled historical traffic: PSI per feature per week, and precision at capacity per week computed only after that week's labels would have arrived. Ship `frontend/monitoring-replay.json` and a Monitoring route that says plainly it is a replay.

**D7 Experiment design note.** `docs/EXPERIMENT_DESIGN.md` plus `scripts/power_analysis.py`: how to test a review queue in production (unit of randomisation, primary and guardrail metrics, sample sizes at the observed 3.5 % late rate, sequential testing, variance reduction with pre-period seller rates) and why the offline queue result is not a causal estimate. Labelled as design, not results.

**D8 Tracking (stretch).** `--track` logs runs to MLflow through the existing `tracking` extra and exports a static run table for the site.

## Phase E · Evidence that it is operated (3–5 days)

**E1 SLOs, status history, ops summary.**
- `docs/SLO.md`: availability by probe success, warm p95 for `/v1/analyst/ask` on each planner path, nightly evaluation pass rate, and an error-budget rule.
- `GET /v1/ops/summary`: release, start time, planner mode, requests by outcome, latency quantiles from the existing histograms in `serving/app.py::Metrics`, shed count, LLM budget, breaker state.
- Rework `uptime.yml`: every 15 minutes probe `/ready` and one smoke question, append to an orphan `status` branch, rebuild `summary.json`, open an issue after three consecutive failures. A Status route reads the summary and shows 30- and 90-day availability and latency, counting only probes that ran. A Cloudflare Worker cron is the upgrade if GitHub's schedule stays as irregular as observed.

**E2 Tracing.** OpenTelemetry spans for queue wait, graph nodes, each tool and SQL call, retrieval stages and the provider call. Attributes are sizes, counts and durations, never question text. Export over OTLP when configured; always keep an in-memory ring of recent traces served by a server-generated trace id (the current `X-Request-ID` accepts client values, so do not use it as the lookup key). The UI draws a waterfall under each answer.

**E3 Capacity and failure behaviour.** Step-load a local container limited to the Space's CPU and memory, find the sustained rate at the SLO and the shed threshold, and write `docs/benchmarks/analyst-capacity.json`. Add a bounded admission queue in `install_analyst` (today a third concurrent request gets an immediate 503) and measure before and after. Fault tests for provider timeout, breaker, missing retrieval models and a slow tool. Record one real exercise in `docs/GAMEDAY.md`.

**E4 Staging, promotion, automatic rollback.** Extend `deploy-api.yml`: publish to a staging Space (`vars.HF_SPACE_STAGING`), run `smoke_release.py` and the golden evaluation there, then promote to production through a GitHub Environment. If the production smoke fails, republish the last good SHA through the existing `rollback_sha` path and open an issue. On success move a `prod-current` tag, create the version tag and Release, and append to `docs/benchmarks/deploys.json` (deploy frequency, lead time, failed-change rate).

**E5 Supply chain.** Base image pinned by digest with Dependabot `docker` updates, `pip-audit` and an image scan in CI, an SBOM attached to each Release, an attestation for the release manifest, `SECURITY.md`. Owner enables branch protection, secret scanning and push protection.

**E6 Deeper tests.** Hypothesis properties: any SQL accepted by `guard_sql` is one SELECT over allow-listed tables with a bounded LIMIT; a blocklisted question never executes a tool whatever the proposer returns; the rate-limit key ignores forged headers. Schemathesis against `/openapi.json` with "no 5xx on fuzzed input". Coverage gate of 90 % on `analyst/`, `serving/` and `agent/`.

**E7 Performance (stretch).** Compare x86-specific quantized reranker files with the current `model_qint8_arm64.onnx` on Space-like hardware; switch only after rerunning `scripts/benchmark_analyst_retrieval.py` and republishing the metrics. Add gzip and an answer cache keyed by normalized question, language and `release_id`.

**E8 Reviewer documents.** `docs/SYSTEM_DESIGN.md` (requirements, SLOs, capacity estimate, failure modes, what changes at 100× traffic), short ADRs under `docs/adr/`, `docs/THREAT_MODEL.md`, `docs/RUNBOOK.md`. Update `docs/ANALYST.md` and `docs/ARCHITECTURE.md` for the new boundary: model-written SQL runs only after static validation on allow-listed aggregate tables, and model text still never reaches the answer unless C8 is promoted. Refresh `README.md`, `docs/WALKTHROUGH.md` and role-specific bullets in `docs/CV.md` from recorded numbers only.

## Order, tiers and releases

- **Tier 1, about 10 days:** P0 · A1 A3 A4 · B1 B2 B3 B7 · C1–C6 · D1–D4 · E1 E4 E8.
- **Tier 2, about 6 days:** A2 · B4 B5 B6 B8 B9 · C7 · D6 D7 · E2 E3 E5 E6.
- **Stretch:** B10 · C8 · D5 D8 · E7.
- **Sequence:** P0 → A → B1–B3 with C1–C2 → C3–C6 → rest of B → E. Phase D is independent once the archive is present and can run in parallel, but C and D both regenerate the evaluation files and hash pins, so merge them one after the other.
- **Releases:** v0.7 = A + B, v0.8 = C, v0.9 = D, v1.0 = E and documents. Each goes through the existing packaging, smoke and hosted benchmark.
- **Not in scope:** a React rewrite, user accounts, Kubernetes or streaming infrastructure, training on visitor text, paid hardware, any number that was not measured.

## Owner-only steps

1. Set `DEPLOY_WEB=true` and confirm the Cloudflare secrets (A1); trigger the wake benchmark (A2).
2. Create the LLM provider token and set the Space secret and variables (C3); choose when to move from `shadow` to `on` (C6).
3. Create a private feedback dataset and a token limited to it (B7). Approve the privacy notice wording; the agent drafts it and does not certify legal adequacy.
4. Create the staging Space as a blank public Docker Space, set `HF_SPACE_STAGING`, add the `production` Environment (E4).
5. Provide the Olist archive (D0).
6. Review labels: the golden set (C5), the retrieval relevance labels still marked AI-assisted, and a sample of answers for the `human_review` field that is `null` today.
7. Supply reviewer-page content: bio, résumé, contact (B8).
8. GitHub settings: merge Dependabot PRs, branch protection, secret scanning, topics.

## Critical files

- **Modify:** `src/datapilot/analyst/{api,engine,planner,tools}.py`, `src/datapilot/serving/{app,settings,bundle,monitoring}.py`, `src/datapilot/{olist,ml}.py`, `frontend/{index.html,app.js,analyst.js,analyst.css,review-queue.js,site-config.json}`, `scripts/{package_release,smoke_release,evaluate_analyst,benchmark_hosted_analyst}.py`, `scripts/test_analyst_browser.mjs`, `.dockerignore`, `Dockerfile`, `pyproject.toml`, both lock files, `.github/workflows/{ci,deploy-api,deploy-web,uptime}.yml`, `README.md`, `CHANGELOG.md`, `docs/*.md`.
- **New:** `src/datapilot/analyst/{router,llm,prompts}.py`, `src/datapilot/features.py`, `frontend/{tour.js,analyst-marts.json,delivery-capacity.json,monitoring-replay.json}`, `scripts/{build_marts,evaluate_planner_hybrid,train_delivery,promote_model,build_monitoring_replay,benchmark_wake,export_feedback,power_analysis}.py`, `data/evaluation/analyst-golden-v1.jsonl`, `tests/{test_router,test_features,test_feedback}.py`, `.github/workflows/eval-live.yml`, `docs/{EXPERIMENT_PROTOCOL,EXPERIMENT_DESIGN,SLO,SYSTEM_DESIGN,THREAT_MODEL,RUNBOOK,GAMEDAY}.md`, `docs/adr/`.
- **Reuse, do not rewrite:** `guard_sql` and `QueryRunner` (`src/datapilot/agent/`), `Plan`, `plan_question`, `forbidden`, `Engine`, `verify_candidate`, `Study.query` and `Study.execute`, `EvidenceIndex`, `ModelBundle.predict`, `_reference`, `drift_report`, `ml._split` and `ml._prepare`, `store.fingerprint`, `training/evaluate.py::score`, `package_release.py` (`package`, `verify`, `publish_space`), `smoke_release.py::check_release`, `linearPredict` and `reviewQueue`.

## Verification

1. **Local gates:** `python -m pip install -c requirements.lock -e '.[dev]' && npm ci && make check`. This runs ruff, mypy, pytest, the artifact checks, `evaluate_analyst.py --check`, `train_planner.py verify` and the browser logic tests.
2. **Container, as CI does it:** `python scripts/package_release.py space --out artifacts/space`, build the image from `artifacts/space`, run it on port 7860, then `python scripts/smoke_release.py --url http://127.0.0.1:7860 --manifest artifacts/space/release-manifest.json --wait 180`.
3. **Browser:** `node scripts/test_analyst_browser.mjs --browser`, then again with `DATAPILOT_PREVIEW=http://127.0.0.1:7860`: tour, share link, refusal reasons, feedback, wake transition, no CSP violations, no overflow at 320–1440 px.
4. **Phase checks.**
   - A: forged-header tests pass; the key gauge exceeds one on the Space; the wake report exists.
   - C: with `LLM_MODE=off` every saved replay is byte-identical to v0.6; `evaluate_planner_hybrid.py --check` reproduces the published table from recordings with zero prohibited executions; budget-exhausted and provider-down tests fall back to rules.
   - D: the protocol commit precedes any result commit; leakage tests pass; `train_delivery.py --zip <archive> --check` reproduces the published metrics.
   - E: `/v1/ops/summary` and the Status route show data; a trace waterfall appears for a fresh request; a deliberately failing release on staging is caught and production rolls back by itself.
5. **Live, after each release:** the deploy workflow's public smoke passes; run `python scripts/benchmark_hosted_analyst.py --release-id <id>`; walk the tour on desktop and on a phone from the Pages URL.
6. **Integrity sweep before v1.0:** every number in the README, CV and site traces to a committed JSON report; documents state what remains unmeasured.
