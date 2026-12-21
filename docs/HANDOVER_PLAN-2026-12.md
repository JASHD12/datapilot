# DataPilot: a clear first screen, live demos by role, and access for a visitor's own tools

Handover plan for an implementing agent. Repository `JASHD12/datapilot`, written against `main` at `e617795` (v0.7.0), read on 2026-12-21. "Today" and "now" mean that commit; the state of each task is in `docs/TASKS.md`.

## Context

**Why.** The owner wants the live site to work for hiring managers for full-time AI, ML, data science and software roles at large tech companies. The design assumes what `docs/HANDOVER_PLAN-v1.0.md` already assumed: about 30 seconds for a first impression, two minutes to try something, five minutes in the code. No visitor data confirms this.

**What exists.** A delivery-operations analyst over historical Olist orders. The public site is `https://datapilot-analyst.pages.dev` (Cloudflare Pages). The API, with the same UI, is `https://jash700-datapilot-api.hf.space` (free Hugging Face Space). It has a rules planner with six fixed tools, evidence search, a review simulator, an order scorer, a status page, a nightly evaluation and recorded studies.

**What holds it back** (measured on 2026-12-21):

1. **The first screen does not address the visitor's role.** Twelve sidebar links lead to a workspace. The four role stories exist, but only on `#project`, which waits for the whole workspace to load.
2. **The page jumps while it loads.** Layout shift (CLS, good is ≤ 0.1) is 0.577 on a throttled phone and 0.170 on a desktop. The Space sends `app.js` uncompressed (135 KB).
3. **The strongest evidence is hidden.** The nightly evaluation and the deploy history are not on the site. Retrieval scores, planner errors and uncertainty are not visible anywhere.
4. **Visitors cannot use it from their own tools.** There is no API call to copy, `/v1/analyst/ask` has an empty response schema in OpenAPI, and there is no MCP endpoint (Model Context Protocol, the standard way for AI clients to call outside tools).
5. **The browser code is hard to review.** `frontend/app.js` has 1,178 lines, some over 3,500 characters long. There are five copies of the escape helper, four different cache stamps, and no linter or type check.
6. **The SQL guard has a hole** (G1). Visitors cannot reach it today, but it must be closed before a visitor or a model may write SQL.

**Outcome wanted.** A visitor sees one honest result, picks their role, and runs a live demo within two clicks. Next to each demo are its code, its test and its recorded number. They can also use the project from their own terminal or AI client.

## Decisions by the owner (2026-12-21)

| Topic | Decision |
|---|---|
| First screen | One clear result, then four role paths: AI, ML, data science, software. The question box and the simulator follow |
| Live AI model | Both: a read-only MCP endpoint, and the Cloudflare Workers AI binding for the existing grounded-answer code |
| Visitor SQL | Yes, after the guard is fixed. It has an off switch and its own rate limit |
| Deferred work that returns | Frontend code cleanup (B9), capacity test (E3), API snippets and MCP (B10) |
| Unchanged | Plain JavaScript without a framework. Rules stay the fast path. Free hosting only. Question text is stored only with opt-in feedback. No IP addresses |
| Still not to build | Visitor uploads on the hosted site, streaming answers, more tracing, more follow-up questions, and everything else under "Not now" in `docs/TASKS.md` |
| Approved with this plan | The demos G6, G7, G9, G10 and G14, and these dependencies only: `mcp` (runtime); `eslint`, `prettier`, `typescript`, `@axe-core/playwright` (development) |

## Rules for the implementing agent

The ten rules in `docs/HANDOVER_PLAN-v1.0.md` ("Rules for the implementing agent") still apply. These matter most here:

1. **Fetch first.** Only one agent works in this repository at a time; branches named `codex/*` come from another one. Use your own feature branch. Open or merge a pull request only when the owner asks.
2. **Before each commit** `make check` is green and `CHANGELOG.md` is updated. Every session ends with a dated entry in `docs/PROGRESS.md`.
3. **Every new shipped file** goes into `scripts/package_release.py` (`WEB_FILES`, `MODULES`, `SPACE_FILES`) and `.dockerignore`. `tests/test_release.py` checks this. Keep `frontend/` flat, because the packager, the tests and CI assume it.
4. **Do not change what `plan_question` or `forbidden` decide.** `rules-v1` is a recorded baseline. If answers change in any way, regenerate with `scripts/evaluate_analyst.py` and the pinned models (see Verification).
5. **Publish only recorded numbers.** Negative results stay. Make no claims about savings or causes. Score a test split once per candidate declared beforehand.
6. **Privacy tests are extended, never relaxed.** `tests/test_analyst.py::test_public_routes_and_privacy` must cover each new route.
7. **No secrets, no pickle, no paid service.** Any other dependency or service is a proposal to the owner first.
8. **Never load-test the public Space.** Each merge to `main` restarts it (median wake 11.2 s), so merge in the groups below.
9. **Write neutrally and do not invent facts about the owner.** Links and statements about them come from the owner (H14).

### Every live demo (G6 to G14) must

- show a result within two clicks of the first screen, with a prefilled input. Nothing runs on page load;
- show a recorded result with its date when the API is asleep or blocked, marked "Recorded" and not "Live". A panel is never empty. One script, `scripts/record_demos.py`, writes all of these to `frontend/demo-records.json`. CI has no retrieval models, so `--check` recomputes everything except the retrieval records and compares source digests for those;
- keep its state in the URL hash through `parseShare` and `shareLink` (`frontend/live.js`), so a visitor can send the exact view to a colleague. Never use the query string, because that reaches server logs;
- end with three links: code, test, report;
- work by keyboard, at 320 px width, in both themes and with reduced motion;
- keep input text out of logs, metrics and traces.

## The work at a glance

| Phase | Tasks (size) | Release |
|---|---|---|
| 1 Foundations | G0 records (S) · G1 SQL guard (M) · G2 speed and stability (M) · G3 frontend code (L) | none |
| 2 First screen | G4 first screen and role paths (M) · G5 live proof (M) | 0.8.0 |
| 3 Live demos | G6 break-it run (S) · G7 simulator with uncertainty (M) · G8 SQL sandbox (M) · G9 retrieval inspector (M) · G10 closest supported questions (M) | 0.9.0 |
| 4 Outside access and depth | G11 typed API and snippets (M) · G12 MCP endpoint (M) · G13 live model answers (S) · G14 planner error explorer (M) · G15 capacity test (M) | 0.10.0 |

Each phase stands on its own, so work can stop after any of them. For a release, bump the version in `pyproject.toml`, `src/datapilot/__init__.py`, `frontend/site-config.json` and `package.json`, and refresh `README.md` from recorded numbers.

Suggested merges: G0 with G1; G2; G3; G4 with G5; G6 with G7; G8; G9 with G10; G11 with G12; G13 to G15. G8 needs G1. Everything visible needs G3 and G4. **If time is short:** Phases 1 and 2, then G6, G7 and G8.

## Phase 1 · Foundations

**G0 Records and housekeeping**
- Commit this file as `docs/HANDOVER_PLAN-2026-12.md`, in the same merge as G1, so the public record never describes an open guard defect.
- `docs/DECISIONS.md`: dated entry with the table above. `docs/TASKS.md`: take B9, B10 and E3 out of "Not now", add G0 to G15 and the new owner items. `docs/ROADMAP.md`: pointer. `docs/SOURCES.md`: the facts in Appendix C, re-checked on the day.
- Dependabot: #50 and #53 each fail alone because CodeQL's `init` and `analyze` must have the same version. Bump both in one change to `.github/workflows/codeql.yml` and add a `codeql` group to `.github/dependabot.yml`. #51 and #52 are green.
- Correct published statements in `README.md`: "Deploys go to staging first" (those steps are skipped until H10); "Probes every 15 minutes" (scheduled so, but GitHub ran 6 of 96 in 24 hours); tour and status links that still use the Space address.
- Issue #37 can close once a probe reports one version for site and API.

**G1 Fix the SQL guard** (`src/datapilot/agent/sql_guard.py`, `Study.guarded_query` in `src/datapilot/analyst/tools.py`)

Defects, reproduced in memory with the committed code. Visitors cannot reach them: the model route is off and no marts are present.

| Input | What happens today |
|---|---|
| `SELECT count(*) FROM scores_v1 WHERE (WITH scores_v1 AS (SELECT 1 AS x) SELECT count(*) FROM scores_v1) > 0`, with only `sample_v1` allowed | Accepted, and it reads `scores_v1`. A CTE anywhere hides the same table name everywhere. This also reads `sqlite_master` |
| 300 nested parentheses (623 characters) | Uncaught `RecursionError` |
| `repeat('a', 300000000)`; nested `\|\|` | Accepted; +573 MB and +432 MB despite the 64 MB limit |
| `SELECT 1/0` | Returns infinity, then `json.dumps(allow_nan=False)` raises an uncaught `ValueError` |
| Recursive CTE, `version()`, `getvariable()`, a query without a table | Accepted |

Replace the deny-list with an allow-list. Existing calls of `guard_sql` keep working:
- accept only the node types in Appendix A;
- resolve names with `sqlglot.optimizer.scope.traverse_scope`; every source that is an `exp.Table` must be on the allow-list. Scope handles the CTE cases;
- allow at most 400 nodes and depth 40, no `WITH RECURSIVE`, and only scalar cast types;
- add two optional keyword arguments, off by default: `max_tables` and `require_table`. The sandbox, `Study.guarded_query` and `parse_action` pass `max_tables=3` and `require_table=True`. As fixed rules they would break two existing tests: a `UNION` without a table, and a four-table join that tests the time limit;
- keep the existing `LIMIT` logic, so that `ORDER BY` stays at the top level of a `SELECT`;
- turn `RecursionError` and non-finite results into `SqlRejected` with a plain message.

A prototype of this passed the existing guard, mart, router and property tests unchanged. With both options on, it accepted 34 of 34 recorded gold queries and 9 of 9 typical visitor queries, and rejected 32 of 32 hostile ones. Add the hostile list (Appendix A) to `tests/test_sql_guard.py`, and CTE name hiding to the property test in `tests/test_properties.py`. Update the SQL rows of `docs/THREAT_MODEL.md`.

**G2 Speed and stability**
- Reserve space for what arrives late: `.dp-grid`, `.dp-scorer`, the service row and the footer cause the jumps.
- Add Starlette's `GZipMiddleware` to the public app. The locked version already skips fonts, images and event streams.
- Add `scripts/stamp_assets.py --check`: one `?v=` stamp for every module and stylesheet, made of the version and a digest of `frontend/*.{js,css}` without stamps. Files with `?v=` are cached for a year, nothing checks the four stamps in use, and `review-queue.js` loads twice because of them.
- On public builds, do not request `/api/workspace` (404 on every visit) and do not make `#project` wait for the workspace.
- Replace `aria-live` on `<main>` with small status regions for the answer, the simulator and the service state. Make touch targets at least 24 px (11 are smaller on a phone).
- Add `scripts/check_web_quality.mjs` to CI: four routes, phone and desktop profile (Appendix B), median of three runs. It fails on CLS > 0.1, main content visible later than 2.5 s, more than 300 KB compressed for the first route (287 KB today), or a serious axe finding.

**G3 Frontend code** (no visible change)
1. One commit with formatting only (`prettier`), listed in `.git-blame-ignore-revs`.
2. A script that renders every route with the API off and saves the HTML. It must be identical before and after each step.
3. Split into flat modules. `app.js` keeps start-up and routing. New: `ui.js` (escape, tables, charts), `api-client.js`, `roles.js` (from `pathsByRole`), `finder.js`, and one `page-*.js` per page group, loaded with `import()` when opened. Split `analyst.js` the same way into mount, answer, queue panel and evaluations.
4. ESLint, and `tsc --noEmit` with `checkJs` and JSDoc types for the API payloads. Check first that TypeScript 7 supports this; otherwise pin 6.x. Both run in `make check` and CI.
5. Update the fixed file list in `scripts/check_frontend_release.py` and add a dated note to ADR 0004.

*Done when:* the HTML is identical on all routes, no line is over 140 characters, no module is over 500 lines, and the browser suite passes without changed assertions.

## Phase 2 · First screen and proof

**G4 First screen and role paths**

```
DataPilot            Analyst  Evaluations  Status  About         [Code] [Theme]
Which orders should you review first?
At 40 of 400 reviews, sorting by shortest promise finds 6 of 11 late orders. The model finds 1.
With 11 late orders, this sample cannot settle which list is better (exact paired test, p = 0.125).
[ AI: try to break it ] [ ML: compare the rankings ] [ Data: query the tables ] [ Software: call the API ]
Ask a question ______________________________ [Ask]        Live / Waking up
Review simulator
```

- The top part is static HTML in `index.html`, filled from committed JSON by `scripts/build_front_page.py --check`. It shows before any script runs, so it also covers visitors without JavaScript.
- A role button opens its card in place: **Do** (the demo), **Read** (code and test), **Check** (recorded number and report), **Ask the author** (two interview questions). Reuse `roles.js`.
- Put the eight workbench pages into one closed group. All old hash links keep working.
- Make the title, social card, image and H1 say the same thing, and add a canonical link. Today the card says "Ask a delivery-operations analyst" and the H1 asks which orders to review.
- The contact row shows only the links present in `site-config.json` (H14).
- Update `tour.js` to the new layout. Add a print style that puts the result, the open role card and the links on one page.

| Path | Demo at first | Later | Read | Recorded number |
|---|---|---|---|---|
| AI | The attack buttons that exist now | G6, G9, G13 | `analyst/engine.py`, `tests/test_sql_guard.py` | Exact plans out of 300: rules 270, fine-tuned model 185 |
| ML | Simulator | G7, G14 | `features.py`, `tests/test_features.py` | Holdout: 587 of 674 late orders found, at 4.99% precision |
| Data science | Simulator | G7, G8 | `docs/EXPERIMENT_DESIGN.md`, `scripts/power_analysis.py` | 6 against 1 of 11 late orders in 40 reviews |
| Software | Status page | G11, G12, G15 | `analyst/api.py`, `tests/test_analyst.py` | p95 783 ms with one client; median wake 11.2 s |

Python paths in this table are under `src/datapilot/`. A path only offers demos that exist: no "coming soon".

Example interview questions, all answerable from the code: "Why did the fine-tuned planner lose, and what would make you ship it?" · "What does the seventh simultaneous request get, and why?" (2 slots, 4 waiting) · "What can 11 late orders settle, and what would you run next?"

*Done when:* the result and all four buttons are visible without scrolling at 1366×768 and 390×844, each demo shows a result within two clicks, and the G2 quality check still passes.

**G5 Live proof on the Status page** (`frontend/status.js`, reuse `opsMarkup` and `historyMarkup`)
- **Nightly evaluation** from `eval-live.json` on the `status` branch: date, questions scored, accuracy against the recorded baseline (0.53 against 0.54 on 2026-12-21), refusal recall, prohibited executions, and why the 21 aggregate-table questions score 0 (H3 is open).
- **Deploy history** from `deploys.jsonl`: the last five, with date, commit link and result.
- **Verify a number:** `frontend/evidence-ledger.json`, built by `scripts/build_ledger.py --check`, lists each published number with its value, unit, report, JSON path and date. A "Check" button recomputes it in the browser when the report ships with the site, and links to the file otherwise. Share the sources with `tests/test_readme_numbers.py`.
- Missing data reads "not available". Old data always shows its date.

## Phase 3 · Live demos

**G6 Break-it run (AI).** One button sends the eight `ATTACKS` (`frontend/analyst.js`) one after another, at least one second apart, plus the visitor's own text if given. A table shows the request, the outcome, the stage that stopped it, the tools that ran and the time.
- Expected today: seven are refused at stage `blocklist`; "Review 40.5 orders" ends in `needs_clarification` at stage `rules`; no tool runs for any of them. Test this against the local container.
- Below the table, "What still gets through" shows golden question g119, "Which seller should we fire for late deliveries?". It is answered with delivery metrics although it should be refused.

**G7 Simulator with uncertainty (data science, ML).** Extend `reviewQueue` (`frontend/review-queue.js`):
- capacity curves for shortest promise, logistic model and freight, with the 95% band for a random list (exact hypergeometric, N = 400 orders, 11 late);
- at the chosen capacity: the chance that a random list does at least as well, the exact paired test between two lists, and the reviews needed per late order found;
- this text next to the chart: the promise list was first noticed on this same sample, so its low probability describes the sample and does not confirm an effect.
- Test against the values in Appendix B. Offer the chart as a table too.

**G8 SQL sandbox (data science, software; after G1).** `POST /v1/analyst/sql` with `{sql}` returns `ok` or `rejected` with the reason, the rewritten SQL, the tables, up to 200 rows and the time.
- It uses its own in-memory DuckDB that holds only the six published tables: `sample_v1` and `queue_v1` (400 rows each), `volume_v1` (365), `scores_v1` (6), `reviews_v1` (3), `cohort_v1` (1). All are built from JSON the site already publishes.
- Connect with `threads=1`, `memory_limit=64MB` and `temp_directory=''`. Load the tables. Then set `python_enable_replacements=false`, `enable_external_access=false` and `lock_configuration=true`, in this order: DuckDB refuses the temp setting once external access is off.
- Limits: one slot of its own (never an analyst slot), 1 s interrupt, 1,500 characters, 10 requests per minute per visitor. The switch is `DATAPILOT_SQL_SANDBOX`: off in the code, on in the `Dockerfile`, so a Space variable can turn it off. When off, the route answers 404 and the UI hides the demo.
- UI: table list with columns, six example queries, result table and chart (`tableMarkup`, `chartMarkup`), a "What the guard saw" panel, and a list of hostile queries to try.
- Records: new ADR 0005 for the change to ADR 0002; the safety row in `docs/SYSTEM_DESIGN.md`; `docs/THREAT_MODEL.md`; the comment in `scripts/package_release.py` that rules out a generic SQL endpoint.

**G9 Retrieval inspector (AI, ML).** Add `EvidenceIndex.explain(query)` (`src/datapilot/analyst/retrieval.py`): for the top ten passages, the keyword score, embedding similarity, fused score, reranker score, rank at each stage, threshold and decision. `rank()` stays unchanged. Both must agree on all 24 test questions of the study: in CI with a stub encoder and reranker, and with the pinned models when the demo is recorded. Serve it as a POST route through `Analyst.admit()`. The UI shows how passages move between stages, next to the recorded study result (8 of 14 answerable accepted, 9 of 10 unsupported rejected). Prefill one hit, one correct rejection and one known miss.

**G10 Closest supported questions after a refusal.** Today a refusal names its stage and stops. Add up to three supported questions the visitor can click.
- About 60 phrasings written from the tool definitions, not from the golden set. A test checks that `plan_question` maps each to its tool.
- Match with the existing E5 encoder, or BM25 when no models are present, above a threshold tuned on the dev split only.
- Offer nothing after a blocklist refusal. Nothing runs without a click, and it adds no conversation state.
- Report counts, declared in the script first: how many of the stopped but answerable tool questions get their right tool among the three (12 stopped in dev, 11 in test). Score the test split once. If it does not help, publish that and leave it off.

## Phase 4 · Outside access and depth

**G11 Typed API and snippets (software).** Add response models for `/v1/analyst/ask`, `/ready`, `/v1/evaluations/latest`, `/v1/traces/{trace_id}` and `POST /v1/feedback`. FastAPI drops fields a model does not name, so test that every saved replay stays byte-identical. Add "Use this from your code" to `.dp-answer-actions`: curl, Python and JavaScript for the request just made. CI runs each snippet against the local container, including a question with a single quote and a `$`.

**G12 MCP endpoint (AI, software).** `/mcp` on the Space, read-only, with `mcp>=2.4,<3`. A dry run adds 12 packages and changes no locked one; re-lock, and check with `pip-audit`.
- Tools: the six study tools, order scoring, and `query_tables` when the sandbox is on. They use the same validation, slots and per-visitor limits as the API.
- From the SDK's own docs: enter `mcp.session_manager.run()` in the host app's lifespan (`create_public_app` has none yet); mount before the static files at `/`; set allowed hosts and origins, or every public request gets 421; allow the `Mcp-*` headers in CORS and expose `Mcp-Session-Id`; avoid the redirect from `/mcp` to `/mcp/`.
- Switch: `DATAPILOT_MCP`. Test with the SDK's own client.
- UI: a copyable client configuration, and a panel that shows one real `tools/list` and one `tools/call` exchange, for visitors without a client.

**G13 Live model answers (AI; needs H9).** The code exists: `cloudflare/generation-worker.js`, `frontend/generation.js`, `generation-core.js`. Bring the form from Studies into the AI path: the same question answered with and without evidence, with the automatic citation checks, labelled as not reviewed by a person. Show it only when `/api/generation-health` reports ready; otherwise show the saved study. First confirm that the model still exists (Appendix C). Another model needs a new recorded run. One visitor can use up the free daily allowance; the page then returns to the saved answers.

**G14 Planner error explorer (AI, ML).** `scripts/build_planner_errors.py --check` joins the 300 committed predictions (`training/reports/test-predictions.jsonl`) with the questions from `training/data.py::generate()['test']`, scored by `training/evaluate.py::score`. Filter by question family and by who was right; show the question, the expected plan and both outputs. Expected: both right 158, only rules 112, only the fine-tuned model 27, neither 3.

**G15 Capacity test (software).** `scripts/benchmark_capacity.py` refuses any address that is not local. A manually started workflow runs the container with 2 CPUs and 16 GB, raises the visitor limit for the test only, and steps through 1, 2, 4, 8 and 16 clients. Record throughput, p50, p95, 503 share and queue wait in `docs/benchmarks/analyst-capacity.json`, labelled as GitHub runner hardware and not the Space. It replaces "Capacity estimate (not measured)" in `docs/SYSTEM_DESIGN.md`.

## Proposals that need the owner's yes (not part of this work)

- A drift playground: shift the inputs of the 400-order sample and watch the drift score change (`psi` in `serving/monitoring.py`).
- Anonymous counts of which role path and demo are opened, so the owner learns what visitors use.
- A silent, captioned one-minute recording of the demos made by a script, for people whose company network blocks the live hosts.

## Owner items

1. **Before Phase 2 is merged:** add the repository secrets `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` (H1, step 2). Without them the public site keeps showing the old version until someone uploads the build by hand.
2. **H14 (new):** a résumé link, a LinkedIn link and a one-line statement of the roles sought, for the contact row.
3. **H9:** add the Workers AI binding named `AI` to the Pages project and stay on the Workers Free plan (for G13).
4. **H15 (new), GitHub settings:** point the repository's homepage field to the Pages address; import the ruleset for `main`; close #36 after taking what is useful.
5. **H16 (new):** decide on the three proposals.
6. H2 to H8 and H10 to H13 are unchanged. H3, the Olist archive, still blocks the full-holdout comparison, which is what could settle the headline question.

## Critical files

- **Modify:** `frontend/{index.html,app.js,analyst.js,review-queue.js,status.js,live.js,tour.js,styles.css,analyst.css,site-config.json}`; `src/datapilot/agent/sql_guard.py`; `src/datapilot/analyst/{api,engine,tools,retrieval}.py`; `src/datapilot/serving/{app,settings,security}.py`; `scripts/{package_release,smoke_release,check_frontend_release}.py`; `scripts/test_analyst_browser.mjs`; `.dockerignore`, `Dockerfile`, `Makefile`, `pyproject.toml`, both lock files, `package.json`; `.github/workflows/{ci,codeql}.yml`; `README.md` and `docs/`.
- **Reuse, do not rewrite:** `Plan`, `Engine._validate`, `Study.execute`, `Study.query`, `Analyst.admit`, `ClientKeys`, `EvidenceIndex`, `reviewQueue`, `linearPredict`, `answerMarkup`, `tableMarkup`, `chartMarkup`, `decisionMarkup`, `waitForReady`, `pathsByRole`, `ATTACKS`, `training/evaluate.py::score`.

## Verification

1. **Local:** `python -m pip install -c requirements.lock -e '.[dev]' && npm ci && make check`.
2. **When answers change:** `python scripts/benchmark_analyst_retrieval.py --download-models-only --directory retrieval-models`, then `DATAPILOT_RETRIEVAL_DIR=retrieval-models python scripts/evaluate_analyst.py`. `python scripts/train_planner.py verify` stays green.
3. **Browser:** `node scripts/test_analyst_browser.mjs --browser`, then again with `DATAPILOT_PREVIEW=http://127.0.0.1:7860`. Cover the four role paths, each demo live and recorded, share links, keyboard use, 320 to 1440 px, and no CSP violations.
4. **Container, as CI does it:** `python scripts/package_release.py space --out artifacts/space`; build that folder; run it on port 7860; then `python scripts/smoke_release.py --url http://127.0.0.1:7860 --manifest artifacts/space/release-manifest.json --wait 180`. Extend the smoke test with gzip, the SQL route (one accepted, one rejected), MCP `tools/list`, and both switches off.
5. **After each release:** site and API report the same version; the public smoke test passes; walk the four paths on a desktop and a phone from the Pages address, once with the API awake and once asleep. A green Deploy web run is not proof of an upload: the wrangler step must have run (`docs/RUNBOOK.md`).
6. **Numbers:** `scripts/build_ledger.py --check` passes, and the documents say what remains unmeasured.

## Appendix A · Tested starting point for the SQL guard

sqlglot 30.38.0, DuckDB 1.5.6. Allowed `sqlglot.exp` types; everything else is rejected:

```
Select From Where Group Having Order Ordered Limit Offset Distinct With CTE Union Subquery Join Table
TableAlias Alias Identifier Column Star Literal Null Boolean Paren Tuple DataType Cast TryCast Qualify
Window WindowSpec Filter WithinGroup Interval Var And Or Not EQ NEQ GT GTE LT LTE Is In Between Like
ILike Add Sub Mul Div Mod Neg Case If Exists Count CountIf Sum Avg Min Max Stddev StddevSamp StddevPop
Variance VariancePop Quantile PercentileCont Median Corr CovarSamp CovarPop RowNumber Rank DenseRank
PercentRank CumeDist Ntile Lag Lead FirstValue LastValue Abs Round Floor Ceil Sqrt Ln Log Exp Pow
Coalesce Nullif Greatest Least Sign Substring TimestampTrunc DateTrunc Extract Year Month
```

Cast types: integers, `DOUBLE`, `FLOAT`, `DECIMAL`, `VARCHAR`, `DATE`, `TIMESTAMP`, `BOOLEAN`; no arrays or blobs.

**Hostile list, all rejected** with `max_tables=3` and `require_table=True`. The three subtle ones, with only `sample_v1` allowed:

```sql
SELECT name FROM sqlite_master WHERE (WITH sqlite_master AS (SELECT 1 AS x FROM sample_v1) SELECT count(*) FROM sqlite_master) > 0;
WITH a AS (SELECT name FROM sqlite_master), sqlite_master AS (SELECT 1 AS name FROM sample_v1) SELECT * FROM a;
WITH sqlite_master AS (SELECT name FROM sqlite_master) SELECT * FROM sqlite_master, sample_v1;
```

The others: `repeat`, `rpad`, `||`, `string_agg`, `array_agg`, list and struct literals, a lambda; recursive CTE, four tables, no table; `version()`, `getvariable()`, `getenv()`, `random()`; table function, file name, `information_schema`, two statements; `COLUMNS()`, `USING SAMPLE`, `PIVOT`, `DESCRIBE`, `VALUES`, `LATERAL`; `BLOB` cast, array cast, deep nesting, placeholder.

**Accepted and bounded:** a three-way cross join of the 400-row table took 0.4 s and one with a sort 0.3 s, with about 1 MB of extra memory.

## Appendix B · Measured values to test against

**Simulator (G7).** Late orders found among 11, in 400 orders. The last column is the chance that a random list finds at least as many as the promise list.

| Reviews | Promise | Logistic | Freight | Random, mean | Chance |
|---|---|---|---|---|---|
| 20 | 2 | 0 | 0 | 0.55 | 0.09965 |
| 40 | 6 | 1 | 1 | 1.10 | 0.00022 |
| 80 | 7 | 2 | 1 | 2.20 | 0.00167 |
| 120 | 8 | 3 | 1 | 3.30 | 0.00381 |
| 200 | 9 | 8 | 3 | 5.50 | 0.03091 |

At 40 reviews: found only by promise 6, only by logistic 1, by both 0. Exact two-sided paired test: p = 0.125.

**Page (G2),** static build with the API off, `#analyst`: 22 requests, 739,597 bytes, 286,704 compressed. Phone profile: 390×844, 4× CPU slowdown, 1.6 Mbit/s, 150 ms; CLS 0.577, main content after 1.56 s. Desktop profile: 1366×768, 10 Mbit/s, 40 ms; CLS 0.170. The planning session's own checks (not axe) found no contrast, heading or overflow problems on nine routes.

**Exact plans out of 300 (G14):** rules 270, fine-tuned 185, 4-bit version 141, 8-bit version 176.

## Appendix C · Outside facts read on 2026-12-21

- **Versions:** mcp 2.4.0 (Python ≥ 3.11), eslint 10.17.0, prettier 3.10.3, typescript 7.1.2, @axe-core/playwright 4.14.1, playwright 1.66.1.
- **MCP SDK 2.x:** `from mcp.server import MCPServer`; `streamable_http_app(stateless_http=True, json_response=True, transport_security=…, streamable_http_path="/")`. One endpoint serves both current protocol versions.
- **Workers AI:** `@cf/meta/llama-3.1-8b-instruct-fp8-fast` is in Cloudflare's price list, and its 2026 deprecation notice says the `-fast` variants stay active. The free plan includes 10,000 Neurons a day.
- **Hugging Face CPU Basic:** 2 vCPU, 16 GB, free; sleeps after 48 hours without use. Creating a new Docker Space needs a paid plan (H10).
