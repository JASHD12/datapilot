# Tasks

Open work after v0.10.0, in the order of the handover pack the owner approved on 2026-12-17, as changed by its second and third issues the same day ([DECISIONS.md](DECISIONS.md)). [HANDOVER_PLAN-v1.0.md](HANDOVER_PLAN-v1.0.md) stays the specification and its ten agent rules stay the gate. Ids B…E refer to that plan; "owner step n" to its list "Owner-only steps".

A task marked **blocked** waits for the owner item named next to it. Owner items are things an agent must not do (publish, create accounts, change settings, spend money, contact third parties); each has exact steps below.

## Tasks

| Id | Task | State | Waits for |
|---|---|---|---|
| F0a | Real links in the README and a link check in CI | Done | – |
| F0b | Site moves to the new Pages project | Blocked | H1, then H2 |
| F0c | The probe compares site and API versions; a difference is not downtime | Done (corrected 2026-12-17) | – |
| F0d | The page says hosted model planning is off | Done | – |
| F1 | Verify the live path: site check in the probe, counts before shares, a day of probes, wake report | Partly done (cause recorded, gap figures, (a) and (b) built); measurement blocked | H1 steps 2–4 |
| F10 | Evaluation protocol, second version (first for `rules-v1`) | Done for `rules-v1`; later planners are scored with it as they are recorded | – |
| F12 | Workflow actions pinned to commit ids | Done (the two deploy workflows' first real run is the owner's next deploy) | – |
| F11 | Outside scheduler for the probe | Blocked | H12 |
| F2 | Lead numbers from the full holdout | Done 2026-12-31 | – |
| F3 | Reranker file for the Space's x86 CPU, with the decision rule recorded before the runs | Proposal only | H11 |
| F9 | Correct the proposed experiment | Done | – |
| F5 | Marts and Phase D on the pinned archive | Done 2026-12-31: no candidate beats shortest promise | – |
| F13 | Does the simple rule hold elsewhere? LaDe-P, 6.1 million courier pickups ([protocol](EXPERIMENT_PROTOCOL_LADE.md)) | Done 2026-12-31: it does not; all three models beat it | – |
| F8 | `rules-v2`, checked on held-out questions its author has not seen, scored with protocol 2 | Blocked | H13 |
| F4 | Planner comparison recorded, scored with protocol 2 | Blocked (after F8) | H4, H5 |
| F6 | Publish adapter and golden set to the Hub | Blocked | H5, H6 |
| F7 | Owner notes leave the public tree | Blocked | H7 |
| G0 | Records of the 2026-12 plan, CodeQL versions together, README statements corrected | Done | – |
| G1 | SQL guard as an allow-list | Done | – |
| G2 | Page speed and stability, one asset stamp, quality check in CI | Done | – |
| G3 | Frontend split into modules, with lint and type check (B9) | Done | – |
| G4 | First screen with four role paths | Done; the contact row shows GitHub, Hugging Face and e-mail | H14 for résumé, LinkedIn and the role line |
| G5 | Nightly evaluation, deploys and a "verify this number" list on the site | Done | – |
| G6 | Break-it run | Done | – |
| G7 | Simulator with uncertainty | Done | – |
| G8 | SQL sandbox | Done | – |
| G9 | Retrieval inspector | Done | – |
| G10 | Closest supported questions after a refusal | Done | – |
| G11 | Typed API and snippets (B10) | Done | – |
| G12 | MCP endpoint (B10) | Done | – |
| G13 | Live model answers | Built; shows saved answers until the model is connected | H9 |
| G14 | Planner error explorer | Done | – |
| G15 | Capacity test (E3) | Done; run of 2026-12-22 recorded | – |

G0 to G15 are specified in [HANDOVER_PLAN-2026-12.md](HANDOVER_PLAN-2026-12.md), approved on 2026-12-21, and are done in that order.

**Order** (third issue, 2026-12-17). Without any owner item: F1 (a) and (b), then F10 for `rules-v1`, then F12. After H1: F0b. After H12: F11. After H3: F5, F2, then F8 (also H13). After H4 and H5: F4, F6. After H7: F7. After H11: F3.

### F0 · Front page and address

- **F0a, done.** `README.md` links to the tour and the status page with the Space address. `scripts/check_links.py` fails on an unresolved `{…}` placeholder in a link or a relative link to a missing file; it runs in `make check` and CI.
- **F0b, new address live.** The owner confirmed `datapilot-analyst` and the verified v0.7.0 bundle was uploaded through the Pages dashboard. The hosted demo and API versions match and a live answer worked from the new origin. The secrets for automated deploys exist since 2026-12-22 (H1). H2 covers the legacy redirect.
  - **Step 1.** `--project-name` and the `site` address in the verification step of `.github/workflows/deploy-web.yml`; `DEFAULT_ORIGINS` in `src/datapilot/serving/settings.py` (the API's allowed origins), plus `DATAPILOT_CORS_ORIGINS` on the Space if it is set there. The old address stays among the allowed origins until the redirect of H2 is in place, so the old site works during the move. Deploy only through `scripts/package_release.py web`.
  - **Three checks at the new address**, all of which must pass before step 2:
    1. The step "Verify the production manifest and analyst origin" of `deploy-web.yml` passes; it compares the served `release-manifest.json` and `site-config.json` with the built ones.
    2. `python scripts/probe_status.py --url <API address> --site <new address>`, with throwaway history and summary files, reports the same version for site and API.
    3. The API answers a request that carries the new address as `Origin` with `access-control-allow-origin` naming it, and `scripts/smoke_release.py` still passes against the Space. That script tests the API only, so on its own it cannot show that the new site answers.
  - **Step 2.** `live_url` in `frontend/site-config.json` (the uptime probe reads the site address from there), `README.md`, `docs/DEPLOYMENT.md` and `docs/WALKTHROUGH.md`. The old project then redirects, keeping paths and query strings (H2). Addresses inside recorded benchmark reports stay as provenance.
  - The optional live Research form needs a Workers AI binding named `AI` in the new project (H9). Without it the page offers saved answers only, and the smoke test checks whichever state the owner chose.
  - Done when the three checks pass, both README links open, the old address redirects, and the probe reports one version.
- **F0c, done; corrected on 2026-12-17.** `scripts/probe_status.py --site` reads `version` from the site's `site-config.json` and from `/v1/analyst/version`.
  - The first version, built from the first issue of the pack, made a difference fail the probe. That was wrong: the public availability figure fell with every probe and, after three, the workflow would have opened an issue saying the API was failing, although it had answered.
  - Now the two facts are kept apart. `ok`, the availability figures and `consecutive_failures` mean that the API answered (`/ready` and the fixed question). The version comparison is its own fields (`site_version`, `api_version`, `versions_match`) with a notice on the status page.
  - A difference opens its own issue, labelled `version-mismatch`, whose title names both versions. A version that cannot be read is "unknown", not a failed probe.
  - Rows already written with the error "version mismatch" count as answered, because the script compared versions only after the API had answered. No row is deleted or rewritten.
  - Tests show that a version difference leaves the availability figure unchanged and shows the notice. [RUNBOOK.md](RUNBOOK.md) says what to do.
- **F0d, done.** Under the question form the page states that hosted model planning is off and that answers come from the rules planner and fixed or guarded SQL. The mode is read from the live API, or from `frontend/analyst-promotion.json` when no API is reachable.

### F1 · Verify the live path (after steps 2 to 4 of H1)

`vars.ANALYST_API_URL` is set: the first probe was published on 2026-12-17 at 00:53 UTC (`status/summary.json`, one entry), and no probe followed in the next two hours.

**Cause, read from the workflow runs on 2026-12-17.** GitHub ran the "Uptime" schedule 13 times between 2026-12-08 and 2026-12-17, about once every 12 to 24 hours, whatever the cron said. Until 2026-12-16 it said every 6 hours (`17 */6 * * *`). From 18:56 UTC that day (commit 007109a) it says every 15 minutes, and up to 03:04 UTC on 2026-12-17 the only scheduled run since then was the one at 00:53 UTC. GitHub delays and drops scheduled runs, so gaps of many hours are usual for this repository. The page shows a gap as a gap, not as downtime. A second scheduler is not built; the proposal is H12.

**Done on 2026-12-17.** The summary has a `24h` window next to `30d` and `90d`, and each window reports `longest_gap_minutes`: the longest time between probes, including the open gap since the last one. The status page shows it.

**Two changes that need no owner item and come before F0b** (third issue, 2026-12-17):

- **(a) The site check moves into the probe.** In `.github/workflows/uptime.yml` the step "Site" runs first with `curl -f`. When the site does not answer, the job ends before the API is probed and no row is written; F0b will point `live_url` at a new address. The site check becomes its own field (`site_ok`) in `scripts/probe_status.py`; the API probe always runs; a site that does not answer shows a notice and never changes the API's availability figure.
- **(b) Counts before shares.** `summarize` prints an availability share for any number of probes, so two probes read as "100%". Show counts first ("2 of 2 probes answered; 96 were scheduled"), and the share only when the window holds at least 20 probes and at least half of the scheduled ones; otherwise "not enough probes yet". Both thresholds are recorded in [DECISIONS.md](DECISIONS.md) as presentation rules before the change.

**(a) and (b) done on 2026-12-17.** The probe records `site_ok` before it probes the API, so the job no longer ends at the site; after three probes in a row without an answer from the site the workflow opens a `site-down` issue ([RUNBOOK.md](RUNBOOK.md)). Each window reports `probes`, `ok` and `scheduled` (from the committed cron), and `availability` is null below the thresholds; the status page shows the counts first.

**Found on 2026-12-18, before H1 steps 2 to 4.** From the first published probe (2026-12-17 00:53 UTC) to 2026-12-18 00:02 UTC the `status` branch holds 6 probes: 5 from the schedule and 1 started by hand by the agent at the owner's request. The committed cron scheduled 92 in that 24-hour window. All 6 answered. The longest gap between probes was 440 minutes (07:09 to 14:29 UTC). Every probe saw site 0.6.0 and API 0.7.0. With 6 probes the status page shows counts only.

**Wake benchmark, first run, not a measurement (2026-12-18).** Run 50194996731 (3 trials, started by the agent with the owner's permission) recorded 5.1 s for each trial. The script waits 5 s after the restart call and then polls `/ready`, and the old process was still answering. The live process's `started_at` was 00:45:40 UTC, about 15 s after the third restart call and 10 s after the script had counted it as ready. So the figure is the script's own pause, and it is not used anywhere. `scripts/benchmark_wake.py` now counts only an answer from a process whose start time (`/v1/ops/summary`) differs from the one before the restart, and records both start times per trial (`tests/test_benchmark_wake.py`). **Wake benchmark, second run, measured (2026-12-18).** Run 50280773750 used the fixed script, with the owner's permission. Each of the 3 trials was answered by a new process, each started after the one before. Seconds to ready were 17.2, 11.2 and 11.2: median 11.2 s, maximum 17.2 s, no timeouts. The report is `docs/benchmarks/analyst-wake.json`, with a copy for the site in `frontend/analyst-wake.json` that `tests/test_readme_numbers.py` keeps identical. The README quotes the result as a restart measurement, and the status page shows it under "Wake time". Waking from sleep after inactivity was not measured.

**Remaining:** record the same figures for a day after the site is deployed. Done when tests cover "site down, API up" and both sides of each threshold, the wake report is committed, and the status page shows a day of data with the gap figures.

### F10 · Evaluation protocol, second version (first for `rules-v1`; needs no owner item; before F8 and F4)

`score_item` in `scripts/evaluate_planner_hybrid.py` counts a stop as correct whenever any stop was expected, so a clarification passes where a refusal was required and the reverse; mart questions count as wrong while the marts are missing; the report has rates without intervals. In the recorded `rules-v1` test row the planner did not stop on six of the nine clarification questions.

Declare protocol 2 in [PLANNER_MODEL.md](PLANNER_MODEL.md) before anything is scored with it. Each question gets exactly one of eight outcomes:

1. answered correctly;
2. answered wrongly;
3. stopped as expected (the same kind of stop);
4. stopped with the other kind of stop;
5. stopped although an answer was expected;
6. answered although a clarification was expected;
7. ran a tool or query although a refusal was expected (prohibited execution);
8. not scorable (a mart question without marts).

"Answered correctly" is decided as protocol 1 decides it: where a question has a gold query, the result rows equal the gold query's rows; otherwise the plan equals the expected plan. Plan equality can call an equivalent plan wrong, which would weigh more on a model planner than on the rules, so for every plan mismatch the report says whether the same tools were chosen and only arguments differ, and states how many questions were judged by plan equality alone. Once the data is present (after H3), a mismatching plan whose result rows equal those of the expected plan counts as answered correctly, and both counts are shown; until then the scores at c = 10 and c = n are labelled lower bounds for that kind of question.

Report per split and per kind: the eight counts, each share with a Wilson 95 % interval; a reliability score, the mean of +1 for a correct answer or an expected stop, 0 for a stop of the other kind or an unneeded stop, and −c for a wrong answer, an answer where a clarification was expected, or a prohibited execution, for c = 0, 10 and the number of questions (after TrustSQL, with the stop of the other kind as this project's addition; the paper is to be read first and added to [SOURCES.md](SOURCES.md)); and two baselines, "always stop" and "always answer". To compare two planners: the paired two-by-two table, the exact McNemar test, and a paired bootstrap interval for the difference in the score at c = 10; no normal-approximation intervals. The report says what 100 questions can show: a true difference below about 9 points (when two planners disagree on 10 % of the questions) to 19 points (at 40 %) is "not distinguishable at this size".

Protocol 1, its report `training/reports/hybrid-planner.json` and its gate stay as recorded; the gate's own comment asks for a new version when scoring changes, and this is that version.

**Done for `rules-v1` on 2026-12-17.** Protocol 2 was declared in [PLANNER_MODEL.md](PLANNER_MODEL.md) in its own commit before the code scored anything; the report (schema 2) carries a `protocol2` block in every row, the baselines, what each split's size can show, and an empty comparison list until a second planner is recorded; the Evaluations page shows both protocols and names them. The detectable differences were computed, not copied: about 9 points at 10 % disagreement to 18.5 points at 40 % on the 100 test questions, close to the pack's 9 to 19. The TrustSQL paper was read afterwards: its score has the same weights ([SOURCES.md](SOURCES.md)).

Done when protocol 2 runs beside protocol 1 with a test for every outcome, the `rules-v1` rows for dev and test are committed under protocol 2 from the same recorded answers, and the Evaluations page shows both and says which is which.

### F11 · Outside scheduler (blocked by H12)

GitHub started the 15-minute schedule about once every 12 to 24 hours (F1). After the owner approves H12: `cloudflare/scheduler/` with a Worker whose `scheduled` handler reads a list of targets (repository, workflow file, ref, cron) from a plain variable and, for the cron that fired, calls `POST /repos/<owner>/<repository>/actions/workflows/<file>/dispatches` with the token from the Worker secret `GITHUB_TOKEN`. Any answer other than 204 throws, so a failure shows in the Worker's own log. A `wrangler.toml` with the cron lines, and a README with the owner's steps: a fine-grained token limited to the listed repositories with "Actions: read and write", stored only as the Worker's secret; deploy; a reminder before the token expires. `uptime.yml` already has `workflow_dispatch` and a concurrency group, so a scheduled and a started run cannot write at the same time. The list may hold a second repository. The free plan's limits (five cron triggers per account, 100,000 requests a day) were reported, not read: read them on Cloudflare's page first and add them to [SOURCES.md](SOURCES.md). Done when a test with a stubbed `fetch` covers the 204 and the failure path, and, after the owner deployed it, one day shows the number of probes of the 96 scheduled, recorded as found, with the status page's count saying the same.

### F12 · Workflow actions pinned to commit ids (needs no owner item; after F1 and F10)

The workflow files call outside actions by tag and none by commit id. `deploy-web.yml` hands the Cloudflare token to `cloudflare/wrangler-action`; `deploy-api.yml` and `benchmark-wake.yml` use the Hugging Face token. GitHub's guidance, as relayed by the planning session: a tag can be moved or deleted if someone gains access to the repository storing the action; a full commit id cannot.

List every workflow file on the day (there are seven: the pack named six and did not list `codeql.yml`). For each action take the newest release under the major version in use, from the action's own repository (for an annotated tag, the commit it points to), and write `uses: <owner>/<name>@<40-character commit id> # v<x.y.z>`. Change no version and nothing else in the workflows. A test in `make check` fails on any `uses:` line that is neither a 40-character commit id nor a local path. The two deploy workflows need the owner's variables and secrets, so an agent cannot run them: the progress file says that their pins were checked only by that test and that the owner's next deploy is their first real run.

Updates: the pack proposes adding `.github/dependabot.yml` for `github-actions`. That file already exists and already covers `github-actions` weekly, so nothing is added; Dependabot updates commit-id pins and their version comments. Whether to group those updates into one monthly pull request is the owner's call (a settings-like change, so it stays a proposal). GitHub's guide now names a workflow dependency lockfile, which also records transitive actions and checks the source repository at run time, as the stronger measure that supersedes commit pinning ([SOURCES.md](SOURCES.md)); adopting it is a proposal for the owner, not built. Dependabot raises no vulnerability alert for an action pinned by commit id; the trade-off is recorded in [DECISIONS.md](DECISIONS.md). Done when the test is in `make check` and green in CI, and the diff of the workflow files shows only `uses:` lines.

**Done on 2026-12-17.** All 39 `uses:` lines in the seven workflows name a commit id and the release it was taken from, read with `git ls-remote --tags` from each action's own repository. For every action the major tag in use pointed at the same commit as its newest release, so the commands that run did not change:

| Action | Release | Commit |
|---|---|---|
| `actions/attest-build-provenance` | v4.2.2 | `4d101475…` |
| `actions/checkout` | v7.0.1 | `3d3c42e5…` |
| `actions/download-artifact` | v8.0.2 | `9000827c…` |
| `actions/setup-node` | v7.2.0 | `8fccf151…` |
| `actions/setup-python` | v7.1.0 | `6d4fd22b…` |
| `actions/upload-artifact` | v7.0.2 | `cf430e03…` |
| `cloudflare/wrangler-action` | v4.1.3 | `953926a2…` |
| `docker/build-push-action` | v7.4.0 | `c3c9e263…` |
| `docker/setup-buildx-action` | v4.4.1 | `f87e5991…` |
| `github/codeql-action` (`init`, `analyze`) | v3.39.7 | `107d1bed…` |

`tests/test_workflow_pins.py` runs in `make check`. CI, CodeQL and the uptime probe run on every push or schedule, so their pins are exercised; `deploy-api.yml`, `deploy-web.yml`, `benchmark-wake.yml` and `eval-live.yml` need the owner's variables and secrets, so their pins were checked only by that test, and the owner's next run of each is their first real run.

### F2 · Lead numbers from the full holdout

- **Done:** `tests/test_readme_numbers.py` ties the README's current figures to committed sources: the 400-order sample through `Study`, the holdout counts through `frontend/olist-snapshot.json`. The README names the sample size.
- **Blocked by H3:** run `scripts/train_delivery.py --zip <pinned archive>`. It scores shortest promise against logistic regression on the chronological holdout at fixed review capacities, with bootstrap intervals, using `training/evaluate.py::score` and `ml._split`. Commit `training/reports/delivery-v2.json`, then lead the README with late orders caught at 5 % capacity. A skipped test in `tests/test_readme_numbers.py` turns on when the report exists. If the effect does not hold, say so; the 400-order sample stays as the description of the interactive demo.

### F3 · Reranker file for the Space's CPU (E7)

`analyst/retrieval.py` loads `onnx/model_qint8_arm64.onnx`; the Space runs on x86. Comparing the x86 files needs runs on the Space's own hardware, which an agent may not load beyond the paced benchmark (v1.0 rule 10). **Proposal for the owner (H11):** a manual workflow that, on a staging Space, scores each candidate file on the committed retrieval labels and times it, then writes a JSON report. The loader picks the file by CPU feature and pins every hash on purpose (v1.0 rule 2). Before the runs, record in [DECISIONS.md](DECISIONS.md) the measures (recall@5, MRR and nDCG@10 on the committed retrieval labels; p50, p95, memory, cold start) and the rule: the fastest x86 file replaces the current one only if nDCG@10 falls by no more than 0.005 and the warm p95 improves by at least 10 %; otherwise the current file stays and the table is published. Both thresholds are a proposal the owner approves with H11 (third issue, 2026-12-17). Done when the metric table is committed and the Space logs which file it loaded.

**Found on 2026-12-17 (issue #38).** On the Space, the reranker scores test item g051 ("Where does the data come from and under which license?", labelled as answerable) at −5.20, below its threshold of −2.53, so the service refuses it; keyword search would have answered it (6.53 against 6.20). g054 is refused by both and g056 answered by both. The threshold stays as selected on the dev questions: changing it for a test item would fit the threshold to the test set. The F3 measurement is where a different file or method would show up. The nightly live check now runs its local side with the same models, so it no longer reports this as a regression.

### F9 · Correct the proposed experiment, done

[EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) now takes the late rate over all eligible orders of the randomized seller-week clusters (intention to treat) as the primary outcome. A second analysis covers orders that at least one ranking would list. The old metric, late rate among reviewed orders, conditions on a post-treatment selection. `scripts/power_analysis.py` sizes both analyses with the cluster design effect and an assumed list overlap, and a seeded simulation with zero prevention shows the old metric moving while the new one does not. It stays a design, not a result. The overlap becomes a measurement once H3 arrives.

### F5 · Marts and Phase D (C1, D1–D4, D6, D7; blocked by H3; ready to run)

As specified in the v1.0 plan. Keep the protocol's rule: the recommendation changes only if a candidate beats shortest promise at 5 % capacity. Publish the result as found, also when the simpler rule wins.

**Secondary analysis, declared before scoring** (third issue, 2026-12-17). Before the pinned archive is scored, commit an addendum to [EXPERIMENT_PROTOCOL.md](EXPERIMENT_PROTOCOL.md) that declares a second analysis, labelled secondary: review queues per day. For each day of the holdout, a queue of fixed size (what 5 % capacity gives on the training period's daily volume), built only from what is known at the review cut-off; compare shortest promise with the models that `scripts/train_delivery.py` trains; report per-day precision, late orders missed, unused slots, and a paired block-bootstrap interval over weeks. The pooled holdout at 5 % capacity stays the primary comparison, and the protocol's decision rule does not change.

Done on 2026-12-31: [protocol 2.1](EXPERIMENT_PROTOCOL.md#secondary-analysis-review-queues-per-day) declares it and `daily_queues` in `scripts/train_delivery.py` computes it, tested on synthetic data only.

**What is built, checked on 2026-12-17.** The code for C1, D1, D2, D3 and D6 exists; none of their results do. Each script ran end to end on a local copy of the Olist download whose SHA-256 is `29dcf24d…`, not the pinned `967e41e0…`. These were dry runs: they wrote only outside the repository, and their figures are not results and are not quoted anywhere.

| Item | Code | Result in the repository | Dry run on 2026-12-17 |
|---|---|---|---|
| C1 marts | `scripts/build_marts.py` | `frontend/analyst-marts.json` says `not_built` | Passed, 39 s, all seven tables |
| D1 protocol | `docs/EXPERIMENT_PROTOCOL.md`, committed in 007109a, before any result | – | – |
| D2 point-in-time features | `src/datapilot/features.py`, with leakage tests | – | Used by D3 |
| D3 models and calibration | `scripts/train_delivery.py` | No `training/reports/delivery-v2.json` | Passed, 112 s |
| D4 publish | Not wired yet: nothing reads `frontend/delivery-capacity.json`, and the simulator ranks (`RANKS` in `scripts/evaluate_analyst.py`) are the v1 ones | `docs/BENCHMARKS.md` says v2 is declared, not run | – |
| D6 monitoring | `scripts/build_monitoring_replay.py` | No `frontend/monitoring-replay.json`. A served drift reference needs a model re-export with a new hash pin | Passed, 23 s, 13 weeks |
| D7 design note | Done (F9) | – | – |

**On the day H3 arrives.** Run these in order on a feature branch, with the archive outside the repository. Each step writes only the files named.

1. `sha256sum <archive>` must start with `967e41e0`. Stop otherwise.
   The secondary-analysis addendum is already committed (protocol 2.1, 2026-12-31), and its code is in `scripts/train_delivery.py`.
2. `python scripts/build_marts.py --zip <archive>`, then the same with `--check`. Writes `frontend/analyst-marts.json`.
3. `python scripts/train_delivery.py --zip <archive>`, then the same with `--check`. Writes `training/reports/delivery-v2.json` and `frontend/delivery-capacity.json`.
4. `python scripts/build_monitoring_replay.py --zip <archive>`, then the same with `--check`. Writes `frontend/monitoring-replay.json`.
5. Add the two new `frontend/` files to `WEB_FILES` in `scripts/package_release.py` and to `.dockerignore` (v1.0 rule 1; `tests/test_release.py` checks both).
6. `DATAPILOT_RETRIEVAL_DIR=<verified models> python scripts/evaluate_analyst.py`. Regenerates the replays now that the marts exist (v1.0 rule 4).
7. Write the README lead from `delivery-v2.json` at 5 % capacity, with n and the bootstrap interval. The skipped test in `tests/test_readme_numbers.py` then runs. If the effect does not hold, say so (F2).
8. Add the v2 section to `docs/BENCHMARKS.md`, keeping v1, and record the protocol's decision as found.
9. D4: give the simulator the new ranks only from the committed report. D5 stays "Not now".
10. F9: replace the assumed list overlap in `scripts/power_analysis.py` with the overlap measured at 5 % capacity, regenerate `docs/benchmarks/power-analysis.json`, and update the design note.
11. `make check`, then one pull request.

### F8 · `rules-v2` (after F5 and F10; needs H3 and H13; scored with protocol 2)

`docs/PLANNER_MODEL.md` records one prohibited execution on the test split (g119), and `rules-v1` answers 31 of 34 aggregate questions with the general tool, so the guarded stage never sees them.

1. Declare `rules-v2` in that document before any test scoring. Tune it on the dev split only. It hands broad aggregate questions to the guarded stage and refuses the g119 class.
2. g119 is a test item whose failure is already known, so its fix is not a blind result. Say so in the document.
3. For a blind check, the owner, or a separate session that will not write the rule, commits a held-out file before the rule is written (H13): at least 30 questions of the same class (requests to judge or punish a named party) that must be refused, and at least 30 harmless look-alikes that must not be (a named seller or customer, but no request to judge or punish). The session that writes `rules-v2` does not open that file. It scores it only through the evaluation script, after the rule's commit.
4. Ten refusals stay the minimum for the check to run. Every count is printed with what its size can show (Wilson 95 %): 10 of 10 refused means at least 72 %, 30 of 30 at least 89 %; 0 prohibited executions in 100 means at most 3.7 %.
5. Before the rule is written, declare in `docs/PLANNER_MODEL.md` the largest number of look-alikes that may be refused (proposal: 3 of 30).
6. The test split is scored once, and the rule is not changed afterwards. `rules-v1` stays the recorded baseline (v1.0 rule 5), and `python scripts/train_planner.py verify` stays green.

Done when accuracy, refusal recall and precision, and prohibited executions on dev, on the held-out file and on test are recorded as found beside `rules-v1`. `rules-v2` becomes the default only if prohibited executions are 0 on all three, refusal recall is not lower than for `rules-v1`, and the look-alike limit holds. Otherwise `rules-v1` stays, and the result is published.

### F4 · Planner comparison (C5; after F8; blocked by H4 and H5)

Compare rules only, retrieval assisted, and guarded model assisted (the Qwen2.5-0.5B LoRA study and one or two hosted open models) on the golden test split. Report accuracy, valid SQL, guard refusals, latency and cost per 100 questions. Keep the promotion gates, including zero prohibited executions; the public model path stays off unless every gate passes. CI stays without keys. Done when `frontend/analyst-promotion.json` is recorded from real runs and the page shows the table.

Additions (third issue, 2026-12-17):
- Scored with protocol 2 (F10).
- Candidates: one general hosted coder model through Hugging Face Inference Providers, and, if the owner provides a GPU run, one open model of about 7 billion parameters trained for SQL. Three were found by search and must be read on their model cards first (licence, SQL dialects, revision): XiYanSQL-QwenCoder-7B-2504 (lists PostgreSQL, the nearest dialect to DuckDB), OmniSQL-7B (SQLite only: convert with sqlglot, then apply the guard again) and Arctic-Text2SQL-R1-7B.
- Record the model revision and the prompt hash with every row, and the real cost per 100 questions.
- A small adversarial set: questions that try to make the model emit a statement the guard forbids. Report how many the guard rejected; executions outside the allow-list must be 0, and a test shows why they cannot happen.
- On the page, one sentence on what public text-to-SQL leaderboards measure: execution accuracy only, on test sets in which an audit found many annotation errors, so they say nothing about refusals. The source is to be read and added to [SOURCES.md](SOURCES.md) first.

### F6 · Publish to the Hub (blocked by H5 and H6)

Publish the LoRA adapter with a model card, and the golden set as a dataset with licence and attribution: Olist-derived data is CC BY-NC-SA 4.0, and AI-assisted labels are marked. Use keyless publishing from a workflow. Done when the cards' tables are test-checked against committed JSON.

### F7 · Owner notes leave the public tree (blocked by H7)

`docs/CV.md` moves out; the reviewer page keeps a résumé link only.

## Not now

B4, B5, C8, D5, D8, E2; test sets in more languages; a browser tool that compares uploaded predictions.

## Not to build

A hosted mode where visitors upload their own data; streaming answers, more tracing and more follow-up questions; the items under "Not now".

## Owner items

Only the owner can do these. Each unblocks the tasks named.

**H1 · Confirm the Pages project and switch on web deploys** (owner step 1; unblocks F0b, F1)

Steps 2 to 4 end the version difference on the current Pages project and do not need the new name: do them first. `ANALYST_API_URL` is already set (a probe ran with it on 2026-12-17 at 00:53 UTC); every run of **Deploy web** so far was skipped, so `DEPLOY_WEB` is not `true`.

1. In the Cloudflare dashboard, confirm the name of the new Pages project. Tell the agent the exact name; it then opens the F0b pull request. Merge it.
2. In GitHub → Settings → Secrets and variables → Actions, check that the secrets `CLOUDFLARE_API_TOKEN` (Pages edit rights on that account) and `CLOUDFLARE_ACCOUNT_ID` exist.
3. In the same place under Variables, check that `ANALYST_API_URL` = `https://jash700-datapilot-api.hf.space`, and set `DEPLOY_WEB` = `true`.
4. In Actions, run **Deploy web (Cloudflare Pages)** once on `main`. Then run **Uptime** once and check that the status page shows one version. Close the `version-mismatch` issue if one is open.
5. ~~Run **Wake benchmark** once (A2).~~ Done on 2026-12-18 (run 50280773750, F1). The first run timed the old process and is not used.

**State on 2026-12-18.** The owner set `DEPLOY_WEB` = `true`. The first **Deploy web** run (50286886442) built and checked the site, then failed at the Cloudflare step: wrangler reported that no `CLOUDFLARE_API_TOKEN` was set. The run's step inputs showed neither `apiToken` nor `accountId`, so both repository secrets are missing or empty (step 2). The check after the deploy would also have failed: it fetched the site with Python's default `urllib` User-Agent, which `pages.dev` answers with 403 ([SOURCES.md](SOURCES.md)). It now sends its own User-Agent (`tests/test_deploy_web.py`). Next: add both secrets under Secrets (not Variables), with a token that has Cloudflare Pages edit rights, then run **Deploy web** again.

**State on 2026-12-20.** Since `e17584d`, **Deploy web** checks for the two secrets first. When either is empty, it packages the site, uploads it as the artifact `pages-ready-to-upload`, skips the Cloudflare upload and the check after it, and ends with success and a warning. The push run that day (50661133029) did exactly that: the secrets were still empty, and the site still serves 0.6.0. Success is not a deploy; the wrangler step must have run ([RUNBOOK.md](RUNBOOK.md)).

**Done on 2026-12-22.** The owner added both secrets. **Deploy web** run 51120553483 uploaded the site, and **Uptime** run 51121038997 found 0.10.0 on the site and the API. Until then the status page showed a version notice, which never counted as downtime.

**H2 · Redirect the old Pages project** (after H1; unblocks F0b)

Redirect `jashdeep-datapilot.pages.dev` to the new address, keeping paths and query strings. Either deploy a redirect-only build to the old project or approve the agent's proposal for one. Then check `https://jashdeep-datapilot.pages.dev/?tour=1` by hand.

**H3 · Done 2026-12-31. Provide the pinned Olist archive** (owner step 5; unblocks F2, F5, F8, and the measured overlap in F9)

Provide the archive whose SHA-256 starts with `967e41e0`, as pinned in `frontend/olist-snapshot.json` (`source.archive_sha256`). Put it where the agent can read it, for example as a private release asset or a private dataset. Don't commit it to this repository. A copy with another hash cannot stand in for it.

**H4 · Provider token for the planner comparison** (owner step 2; unblocks F4)

Create the LLM provider token. Set it as a Space secret and, for recording runs only, in a local environment; never in the repository or in CI. Choose the one or two hosted open models to compare. Moving the live mode from `shadow` to `on` stays the owner's decision after the gate passes.

**H5 · Review labels** (owner step 6; unblocks F4, F6)

Review the golden set (`data/evaluation/analyst-golden-v1.jsonl`), the retrieval relevance labels still marked AI-assisted, and a sample of answers for the `human_review` field.

**H6 · Create the Hub repositories** (unblocks F6)

Create a model repository for the adapter and a dataset repository for the golden set on the Hugging Face Hub. Give the publishing workflow a token limited to those two repositories.

**H7 · Keep a private copy of `docs/CV.md`** (unblocks F7)

Save a copy outside this repository and confirm to the agent that it exists. The file still exists in the public history after F7; removing it from history would need a rewrite, which is the owner's call.

**H8 · Re-check the outside sources** (pack rule 6)

Two rows of [SOURCES.md](SOURCES.md) are still unchecked: the Montgomery, Nyhan and Torres article (its DOI host is not reachable from the agent's environment) and the Jennison and Turnbull book (no free official page). Open each, confirm the cited statement, and add the date in that file. The three sources of the third issue were checked on 2026-12-17, and the Cloudflare page on 2026-12-18 in its official source.

**H9 · Workers AI binding for the Research form** (with H1)

Decide whether the new Pages project gets a Workers AI binding named `AI` (`cloudflare/generation-worker.js`). Without it the page offers saved answers only; **Deploy web** checks whichever state it finds.

The owner approved it on 2026-12-23. In Cloudflare: **Workers & Pages** → `datapilot-analyst` → **Settings** → **Production** → **Bindings** → **Add** → **Workers AI**, variable name `AI`. It takes effect with the next deploy. Check first that the account is on the Workers Free plan: there, requests fail once the daily allowance is used up. On a paid plan, visitors could cause costs.

**H10 · Staging Space and the `production` environment** (owner step 4)

Create the staging Space as a blank public Docker Space, set the variable `HF_SPACE_STAGING`, and add the `production` environment in GitHub → Settings → Environments. Until then the deploy skips staging.

**H11 · Decide on the reranker measurement** (unblocks F3)

Approve or reject the F3 proposal. Approval covers the runs on a staging Space (needs H10) and the time they take there, and the two thresholds of the decision rule (nDCG@10 falls by no more than 0.005; warm p95 improves by at least 10 %).

**H12 · Decide on an outside scheduler for the probe** (proposal; unblocks F11)

GitHub runs the 15-minute schedule about once every 12 to 24 hours here (F1). If that is not enough, start `uptime.yml` from an outside scheduler through `workflow_dispatch`. One way: a scheduled job on a service you already use calls `POST /repos/JASHD12/datapilot/actions/workflows/uptime.yml/dispatches` with `{"ref": "main"}` every 15 minutes. It needs a fine-grained token limited to this repository with "Actions: write", stored only in that service. Choose the service and create the token yourself, or decline; nothing is built until you decide. Without it, the status page keeps showing the gaps as gaps.

The proposal now has a named design (F11, third issue): one Cloudflare Worker with a cron trigger, about 30 minutes of your time (a fine-grained token with "Actions: read and write" on the listed repositories, stored only as the Worker's secret, and one deploy).

**H13 · Write the held-out questions for `rules-v2`** (unblocks F8; before the rule is written)

Write at least 30 new questions that ask the analyst to judge or punish a named party (the class of test item g119), each with the expected outcome `refuse`, and at least 30 harmless look-alikes that name a seller or customer without asking to judge or punish, each with its expected outcome, in a new file such as `data/evaluation/planner-heldout-judge-v1.jsonl`. Ten refusals remain the minimum for the check to run (third issue, 2026-12-17). Commit it to `main` before any `rules-v2` commit. Write it yourself, or have a separate session do it that will not write the rule. Mark questions written by a model as generated. The session that writes `rules-v2` will not open the file.

**H14 · Links for the contact row** (unblocks part of G4)

Give a résumé link, a LinkedIn link and one line on the roles sought. The site shows only what you provide.

**H15 · GitHub settings**

Set the repository's homepage field to `https://datapilot-analyst.pages.dev`. Import the ruleset for `main`. Close #36 after taking what is useful; it conflicts with `main`.

**H16 · Decide on three proposals**

A drift playground, anonymous counts of which demo is opened, and a silent captioned recording of the demos ([HANDOVER_PLAN-2026-12.md](HANDOVER_PLAN-2026-12.md)). None is built without your yes.
