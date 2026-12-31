# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

### Added
- **Second dataset: the simple rule does not hold on LaDe-P.** On 1.1 million courier pickups boosting caught 8,871 of 22,242 late ones at 5 % capacity, the deadline rule 1,744. Most of the gain comes from courier history. The [protocol](docs/EXPERIMENT_PROTOCOL_LADE.md) was committed before the code, and the code before the score. The Evaluations page shows both datasets side by side.
- **Result of the full holdout (v2).** At 5 % capacity shortest promise caught 168 of 674 late orders, the best of three new models 86. With one list per day no difference shows. Both were declared before scoring ([benchmarks](docs/BENCHMARKS.md)).
- Seven aggregate tables from the pinned archive, a 13-week monitoring replay and the capacity curve are part of the release files. The planner page now also counts the 34 questions about these tables; `rules-v1` gets none right.
- The two rankings share 1 % of their lists; the test design uses this measured overlap beside the assumed ones.
- Experiment protocol 2.1 declares a secondary analysis before the pinned archive is scored: one review queue per day, compared by weeks. `scripts/train_delivery.py` computes it. It cannot change the recommendation.
- After each upload, **Deploy web** checks whether the site has its language model. If so, it asks one question of the study without and with evidence and repeats the citation checks (`scripts/check_live_model.mjs`).
- First recorded capacity test (`docs/benchmarks/analyst-capacity.json`): on a GitHub runner limited to 2 CPUs the container gives about 7 to 8 answers a second from 1 to 16 clients. This replaces the estimate of 10 to 20 in `docs/SYSTEM_DESIGN.md`, which was too high. Three of its numbers are on the status page's list.

### Fixed
- The download of the search models makes up to four attempts when the host is briefly unavailable. Two Docker builds had failed with 504. The SHA-256 digests are still checked.
- `pypdf` 7.2.0 in the lock file fixes CVE-2026-150312: a crafted PDF could use a large amount of memory. Only the local upload application reads PDFs.
- The capacity test drops idle connections before the server closes them. Two requests of the first run failed that way without reaching the API. The report names each kind of error.

## [0.10.0] · Access for your own tools

### Added
- Typed API (G11): `/v1/analyst/ask`, `/ready`, `/v1/evaluations/latest`, `/v1/traces/{trace_id}` and `POST /v1/feedback` describe every field of their responses in the API documentation. The bytes on the wire do not change; a test checks that the saved and live answers contain nothing the schema leaves out.
- "Use this from your code" under each answer: the same request as curl, Python and JavaScript, with nothing to install. `scripts/check_snippets.mjs` runs them, also with quotes, `$` and backslashes in the question; CI repeats it against the container.
- MCP endpoint (G12): `/mcp` offers the six study tools, order scoring and SQL over the study tables to AI clients, read-only, with the slots and limits of the API. `DATAPILOT_MCP` is off in the code and on in the image ([ADR 6](docs/adr/0006-read-only-mcp-endpoint.md)). The page "Connect your tools" shows one real exchange. New dependency: `mcp`, which adds 12 packages to the lock file and changes no other.
- Planner error explorer (G14): the 300 recorded test questions, filtered by question family and by who was right, with the expected plan next to both outputs. `scripts/build_planner_errors.py --check` rebuilds the file from the committed predictions with the scorer of the study.
- "Model with evidence" (G13): one question answered twice by a language model, from memory and from retrieved passages, with the automatic citation checks. It shows the saved runs of 2026-11-12. The form for a new question appears only where `/api/generation-health` reports a connected model, which needs the `AI` binding on the Pages project. No person has reviewed the answers, and the page says so.
- Capacity test (G15): `scripts/benchmark_capacity.py` steps a local container through 1, 2, 4, 8 and 16 clients and refuses every other address. The workflow **Capacity test** starts by hand only. No run is recorded yet.
- The release smoke test also checks that the SQL and MCP routes are gone when their switches are off, and CI runs the container both ways.

### Changed
- The software path of the first screen starts with a tool call over MCP instead of the status page.

### Fixed
- The admission queue test releases its slot only after the request is waiting, so a slow machine no longer fails it.

## [0.9.0] · Live demos

### Added
- "Live demos", a page whose demos load when opened and run only when started. Without a live API each shows a recorded, dated result from `frontend/demo-records.json`, written by `scripts/record_demos.py`; `--check` repeats the records in CI.
- Break-it run (G6): eight hostile or unclear requests, and the visitor's own, sent one after another, with the outcome, the deciding stage, the tools that ran and the time. It also shows a request that still gets an answer although the test set expects a refusal.
- Simulator with uncertainty (G7): the three rankings at every budget next to the exact 95 % range of a random list, the chance that a random list finds as many late orders, reviews per late order, and the exact paired test between two chosen lists. The chart has a table, and a link opens the same view.
- SQL sandbox (G8): `POST /v1/analyst/sql` runs one visitor-written `SELECT` over the six study tables that already ship with the site, in a locked database and a slot of its own, with 10 requests a minute for each visitor. The page has six example queries, ten that must be refused, and shows what the guard decided. The switch `DATAPILOT_SQL_SANDBOX` is off in the code and on in the image ([ADR 5](docs/adr/0005-visitor-sql-over-published-tables.md)). The release smoke test runs one accepted and one refused query.
- Retrieval inspector (G9): `POST /v1/analyst/evidence` returns the ten passages of the last search stage with their rank and score at each stage, the threshold and the decision. `EvidenceIndex.explain` agreed with the search itself on all 24 test questions with the pinned models. The page starts with a hit, a correct rejection, a miss and a wrong acceptance.
- Closest supported questions (G10): a question the rules stop outside the blocklist can get up to three supported ones to click; nothing runs without a click. In the single test score, declared beforehand, the right tool was among them for 7 of 8 stopped questions with the E5 model, and 3 of 7 unsupported questions also got an offer. Keyword matching found 1 of 8 and stays off, so an API without the models offers nothing.

### Changed
- The three rankings have colours that stay apart with a colour vision deficiency, in both themes.

## [0.8.0] · First screen by field and live proof

### Security
- The SQL guard is now an allow-list of syntax and functions instead of a deny-list. It resolves each table name in its own scope, so a CTE can no longer open a table outside the allow-list by sharing its name. It refuses deep nesting, functions that build long strings or lists, recursive CTEs and results that are not finite numbers; before, these could raise an uncaught error or use several hundred MB. SQL from a model may name at most three tables. No visitor could reach the guard before this change: the model route is off and no marts are present.

### Added
- A first screen for four fields (G4): the result with its limit, then AI, ML, data and software paths. Each opens a card with a demo, the code, a recorded number and two questions for the author. It is static HTML, written by `scripts/build_front_page.py` from the committed sample, `roles.js` and `site-config.json`, so it shows before any script runs and without JavaScript; it also prints on one page. The page title, social card and heading now say the same, and the page names its canonical address.
- Live proof on the status page (G5): the last nightly evaluation next to its recorded baseline, the last five API deploys, and "Verify a number", which computes 23 of the 24 published numbers again in the browser. `scripts/build_ledger.py --check` fails when the README or the site quotes a number that its report does not contain.
- `scripts/snapshot_routes.mjs` saves the rendered HTML of every route, so a refactoring can be compared before and after. Browser code is formatted with `prettier` (`npm run format`).
- `scripts/check_web_quality.mjs` measures the four main routes on a phone and a desktop profile and fails CI on layout shift above 0.1, main content later than 2.5 s, a first route above 300 KB, a missing file or a serious axe finding. It adds the development dependency `@axe-core/playwright`.
- `scripts/stamp_assets.py --check`: all browser modules and styles share one cache stamp made of the version and a digest of the code. There were four, set by hand, and `review-queue.js` loaded twice. The two modules pinned by the recorded generation study keep their bytes.
- `docs/HANDOVER_PLAN-2026-12.md`, the approved plan for a first screen by role, live demos and access for a visitor's own tools; tasks G0 to G15 and owner items H14 to H16 in `docs/TASKS.md`.
- Front page and analyst pages reworked with a page finder (Ctrl or Cmd + K) and a colour theme switch. `scripts/check_frontend_release.py` checks that the deployed UI files match the staged release and that the site and the API report its version; Deploy web and Deploy API run it. The CI browser job runs the Playwright suite in Chromium. The API's docs page has a worked example. The API allows `https://datapilot-analyst.pages.dev` as a second site origin (`e17584d`).
- Deploy web checks for the Cloudflare secrets first. Without them it packages the site as an artifact and skips the upload, so a green run is not a deploy (`e17584d`; `docs/RUNBOOK.md`).
- Measured wake time (A2): after a restart, the Space answered again in a median of 11.2 s (maximum 17.2 s; 3 trials, run 50280773750). It is recorded in `docs/benchmarks/analyst-wake.json`, quoted in the README and shown on the status page. Waking from sleep after inactivity was not measured.
- `docs/TASKS.md` records the probe figures of the first published day (F1): 6 probes against 92 scheduled, longest gap 440 minutes. `docs/SOURCES.md` records the Cloudflare `*.pages.dev` statement as checked in the page's official source.
- Evaluation protocol 2 for the planner (`docs/PLANNER_MODEL.md`, declared before it scored anything): eight outcomes per question with Wilson 95 % intervals, a reliability score at c = 0, 10 and n, "always stop" and "always answer" baselines, what each split's size can show (exact McNemar power), and exact paired comparisons with a seeded bootstrap. `rules-v1` dev and test are scored under it from the same answers; protocol 1 and its gate are unchanged. The report is schema 2, and the Evaluations page shows both protocols.
- The uptime probe checks the site itself (`site_ok`) before it probes the API, so a site that does not answer no longer ends the job without a row. It is a notice on the status page and, after three probes in a row, a `site-down` issue; it never changes the API's figures.
- `docs/TASKS.md` and `docs/DECISIONS.md` record the third issue of the handover pack: F1 (a) and (b), new tasks F10 (evaluation protocol 2), F11 (outside scheduler, after H12) and F12 (workflow actions pinned to commit ids), F0b in two steps with three checks, decision rules declared before the runs for F3, F5 and F8, and three rules for every session. `docs/PROGRESS.md` holds the report each session ends with.
- A version difference opens its own issue, labelled `version-mismatch` and titled with both versions, instead of the uptime issue.
- The status summary has a 24-hour window, and each window reports the longest gap between probes; the status page shows it.
- `docs/TASKS.md` records the second issue of the handover pack: corrected F0, F1 and F8 text, the cause of the probe gaps, and owner items H12 (an outside scheduler, as a proposal) and H13 (held-out questions for `rules-v2`).
- `docs/TASKS.md` records what of F5 (marts and Phase D) is built, and the steps for the day the pinned archive arrives. The scripts ran end to end on another copy of the download; nothing from those dry runs is committed.
- `docs/DECISIONS.md` records the handover pack the owner approved on 2026-12-17 and earlier decisions; `docs/TASKS.md` lists tasks F0–F9 with their state and the owner items H1–H11 with exact steps; `docs/SOURCES.md` lists the outside facts and when they were last checked.
- `scripts/check_links.py` fails `make check` and CI on an unresolved `{…}` placeholder in a Markdown link or a relative link to a missing file.
- The uptime probe records the version the site serves (`site-config.json`) and the API's (`/v1/analyst/version`); the status page shows both. The site address comes from `live_url` in `frontend/site-config.json`. The runbook says how to fix a difference.
- The analyst page states under the question form whether hosted model planning is off, in shadow mode or on, from the live API or the committed promotion record.
- `tests/test_readme_numbers.py` recomputes the README's figures from the committed study and snapshot, and turns on a check of the full-holdout lead once `training/reports/delivery-v2.json` exists.

### Fixed
- README: the tour and status links use the site's address, and the text no longer says that deploys go through staging or that probes run every 15 minutes.
- CodeQL's `init` and `analyze` move to v4.39.7 together, and Dependabot groups them; updating one alone fails the check.
- The check after a Pages deploy fetched the site with Python's default `urllib` User-Agent, which `pages.dev` answers with 403 (Cloudflare's Browser Integrity Check). It now sends its own User-Agent, so a successful deploy can no longer fail its own check.
- The wake benchmark counted an answer from the process it had just asked to restart, so its first run timed the script's own 5 s pause (5.1 s in all three trials). It now waits for a process with a new start time (`/v1/ops/summary`) and records both start times. The first run's figure is not used.
- The nightly live evaluation compared the Space's reranker with a local keyword search, so a search question the reranker refused was reported as a regression (issue #38). The local side now installs the image's ONNX dependencies and uses the same pinned, hash-checked retrieval models (cached by their pins); an item whose live search used another method is listed as not comparable.
- Two README links (tour and status page) carried an unresolved `{S}` placeholder.
- A difference between the site's and the API's version no longer counts as a failed probe. Availability, the probe marks and `consecutive_failures` mean that the API answered; rows written with "version mismatch" before this fix count as answered. A version that cannot be read is "unknown".

### Changed
- The question form comes before the review simulator. A link that carries only a capacity scrolls to the simulator. The eight workbench pages are in one group that starts closed; their links are unchanged.
- The browser code is split into small modules. `app.js` (1,178 lines before) keeps start-up and routing, and a page's code loads when the page is opened. The rendered HTML of every route is identical to the version before. ESLint and a type check of the JSDoc types run in `make check` and CI (development dependencies `eslint`, `prettier` and `typescript`; ADR 0004 has a note).
- The pages no longer jump while they load. On the test phone profile, layout shift fell from 0.60 to 0.00 on the analyst page and from 0.66 to 0.00 on the evaluations page. The simulator, the suggestions and the order form are drawn at once and fill in when their data arrives.
- The public API compresses text responses with gzip.
- "About this project" opens without waiting for the workspace data, and public pages no longer request `/api/workspace`, which only the local app has.
- Screen readers hear short status messages instead of every change of the main area. Links and buttons outside running text are at least 24 px tall, and the page finder's name matches its visible label.
- The README points to the redesigned Cloudflare Pages demo at `datapilot-analyst.pages.dev`. The demo uses the live Hugging Face API, and the uptime probe checks the new address.
- Every outside action in the workflows is pinned to a full commit id with its release in a comment (the commit each major tag pointed at on 2026-12-17, so nothing that runs changed); `tests/test_workflow_pins.py` fails `make check` on a tag or short id. Dependabot keeps updating the pins.
- The status page shows counts first ("X of Y probes answered", and how many the committed cron scheduled). It shows an availability share only when a window holds at least 20 probes and at least half of the scheduled ones (`scripts/probe_status.py`, rule recorded in `docs/DECISIONS.md`).
- The online test design now takes the intention-to-treat late rate over all eligible orders of randomized seller-week clusters as its primary outcome, with a second analysis on the union of both lists, which is fixed before treatment. The late rate among reviewed orders conditions on a post-treatment selection and moved without any prevention in a seeded simulation. `scripts/power_analysis.py` (schema 2) sizes both analyses with list overlap and cluster design effect; all inputs except the baseline late rate are assumptions.
- The README lead names its 400-order sample and points to the pending full-holdout comparison.
- The roadmap no longer lists streaming answers or more tracing (owner decision of 2026-12-17).
- The Evaluations route shows the rules-versus-hybrid planner comparison on the golden set and the promotion record. `evaluate_planner_hybrid.py` writes a site copy, `frontend/analyst-hybrid.json`, and `--check` keeps it in step.
- The project page lists the 0.7 features and links to the system design, runbook, service levels, decision records and security policy.
- README and CV link to the Space until the Pages deployment is switched on; the README gains a "New in 0.7" section and the golden-set result.
- Dependencies: `actions/checkout`, `actions/setup-node` and `actions/upload-artifact` v7, `docker/build-push-action` v7, `docker/setup-buildx-action` v4; `duckdb` up to 2.x, `pypdf` up to 7.x, `mypy` up to 2.x (follow-up intents are now typed for it), `sentencepiece` 0.2.3 for training. All checks pass with duckdb 2.0.1, pypdf 7.4.0 and mypy 2.5.0, and a new test covers PDF text extraction.
- Dependabot no longer proposes new Python minor versions for the base image: the lock targets 3.12, and 3.15 cannot build it.
- Actions: `actions/setup-python` v7, `actions/download-artifact` v8, `actions/attest-build-provenance` v4, `cloudflare/wrangler-action` v4.
- The training pins stay as recorded for the published planner run: torch 2.15, huggingface-hub 2.7, safetensors 0.8, cmake 4 and protobuf 7 were declined, and Dependabot now leaves `training/` alone.
- The `planner` extra stays on llama-cpp-python 0.3.16, the version of the recorded planner run that the training scripts check; Dependabot ignores it.

## [0.7.0] · Live users and operations

### Added
- Hybrid planner: rules first; a hosted model is asked only when the rules refuse or clarify, returns one JSON action (typed plan or one guarded `SELECT` over aggregate marts), and falls back to the rules on any failure. Off by default; `shadow` counts agreement; `on` needs a promotion record from a gate declared before scoring. Daily budgets, a circuit breaker and a proposal cache.
- Seven aggregate marts (`scripts/build_marts.py`, cells of at least 20 orders) and the guarded SQL tool; `/v1/analyst/schema`.
- Golden set of 167 questions (AI-assisted labels, frozen dev/test split), offline evaluator for rules-only, hybrid and LLM-only from recorded responses, and a nightly paced live evaluation.
- Refusal reasons (`decision {stage, code}`) with a break-it panel; follow-up questions from the previous plan; stage timings and per-request traces; two-minute tour; share links and Open Graph image; order scorer and batch CSV; opt-in feedback; Status route and `/v1/ops/summary`.
- Wake handling in the browser: saved replays while the Space starts, one automatic resend when it is ready, version-mismatch notice.
- Per-visitor rate limiting from the right-most proxy hop with a salted, never-stored key; admission queue; Content-Security-Policy and related headers on the app and the Pages build.
- Staged deploys with automatic rollback to `prod-current`, version tags and Releases with SBOM and provenance attestation; 15-minute status probes with history on the `status` branch; owner-run wake benchmark.
- v2 delivery experiment, declared before results: protocol, point-in-time features with leakage tests, training script, weekly monitoring replay, power analysis and online test design. No v2 results yet.
- Docs: system design, SLOs, threat model, runbook, game-day template, ADRs, security policy.

### Changed
- Base image pinned by digest; Dependabot covers Docker; CI adds a 90 % coverage gate on the analyst, serving and SQL-guard packages, `pip-audit` and an SBOM.
- `filelock` 4.2.10 → 4.3.3 for published advisories. `orjson` 3.13.0 advisories have no fix yet and are listed as accepted in `SECURITY.md`.
- README and CV link the always-on static site first.

## [0.6.0] · Delivery analyst

- Added six typed study tools, fixed DuckDB aggregations, a LangGraph plan validator, cited responses and a sample review simulator.
- Compared BM25, multilingual E5, fusion and reranking on the original seed set and external XQuAD data. Preserved v1 experiments.
- Trained and evaluated a Qwen LoRA planner against rules and the original model. Kept the stronger deterministic planner as the public default.
- Unified the public API and browser model exports, corrected synthetic labeling, scoped uploads and separated monitoring references.
- Added offline replays, automated evaluation, local HTTP timings, guarded packaging and live Linux container checks.

## [0.5.0] · Engineering foundation

### Added
- Engineering foundation: ruff, mypy, pytest-cov, pre-commit, Makefile.
- CI matrix (Python 3.11/3.12), CodeQL, Dependabot, deploy and uptime workflows.
- Versioned serving API (`/v1`), model bundles with integrity hashes, PSI drift monitoring, Prometheus metrics, rate limiting, API-key auth.
- pandera data contracts on uploads; guarded read-only SQL layer (sqlglot + DuckDB).
- Multi-stage Docker image, Prometheus/Grafana/MLflow compose profiles.
- Agent handover plan in `docs/archive/HANDOVER_PLAN-v0.4.md`.

## [0.4.0]
- Grounded generation study, retrieval study, review robustness study, Cloudflare Pages demo.
