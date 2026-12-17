# Tasks

Open work after v0.7.0, in the order of the handover pack the owner approved on 2026-12-17, as changed by its second issue the same day ([DECISIONS.md](DECISIONS.md)). [HANDOVER_PLAN-v1.0.md](HANDOVER_PLAN-v1.0.md) stays the specification and its ten agent rules stay the gate. Ids B…E refer to that plan; "owner step n" to its list "Owner-only steps".

A task marked **blocked** waits for the owner item named next to it. Owner items are things an agent must not do (publish, create accounts, change settings, spend money, contact third parties); each has exact steps below.

## Tasks

| Id | Task | State | Waits for |
|---|---|---|---|
| F0a | Real links in the README and a link check in CI | Done | – |
| F0b | Site moves to the new Pages project | Blocked | H1, then H2 |
| F0c | The probe compares site and API versions; a difference is not downtime | Done (corrected 2026-12-17) | – |
| F0d | The page says hosted model planning is off | Done | – |
| F1 | Verify the live path: a day of probes with gap figures, wake report | Partly done (cause recorded, gap figures built); measurement blocked | H1 steps 2–4; H12 is a proposal |
| F2 | Lead numbers from the full holdout | Partly done (tests); numbers blocked | H3 |
| F3 | Reranker file for the Space's x86 CPU | Proposal only | H11 |
| F9 | Correct the proposed experiment | Done | – |
| F5 | Marts and Phase D on the pinned archive | Blocked | H3 |
| F8 | `rules-v2`, checked on held-out questions its author has not seen | Blocked (after F5) | H3, H13 |
| F4 | Planner comparison recorded | Blocked (after F8) | H4, H5 |
| F6 | Publish adapter and golden set to the Hub | Blocked | H5, H6 |
| F7 | Owner notes leave the public tree | Blocked | H7 |

### F0 · Front page and address

- **F0a, done.** `README.md` links to the tour and the status page with the Space address. `scripts/check_links.py` fails on an unresolved `{…}` placeholder in a link or a relative link to a missing file; it runs in `make check` and CI.
- **F0b, blocked by H1 and H2.** The site is reported older than the API. `deploy-web.yml` is skipped unless `vars.DEPLOY_WEB` is `true` and `vars.ANALYST_API_URL` is set, and it starts only on a push to `main` that touches its paths, or by hand. All eight of its runs up to 2026-12-17 were skipped. The owner prepared a new Pages project because a Pages address cannot be renamed (reported name `datapilot-analyst`; the owner confirms it with H1). Once confirmed, change it in one pull request:
  - `live_url` in `frontend/site-config.json`. The uptime probe reads the site address from there.
  - `--project-name` and the `site` address in the verification step of `.github/workflows/deploy-web.yml`.
  - `DEFAULT_ORIGINS` in `src/datapilot/serving/settings.py` (the API's allowed origins), plus `DATAPILOT_CORS_ORIGINS` on the Space if it is set there.
  - `README.md`, `docs/DEPLOYMENT.md` and `docs/WALKTHROUGH.md`.
  - Addresses inside recorded benchmark reports stay as provenance.
  - Deploy only through `scripts/package_release.py web`. The old project then redirects, keeping paths and query strings (H2).
  - The optional live Research form needs a Workers AI binding named `AI` in the new project (H9). Without it the page offers saved answers only, and the smoke test checks whichever state the owner chose.
  - Done when `scripts/smoke_release.py` passes against the new address, both README links open, the old address redirects, and the probe reports one version.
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

**Remaining:** record, as found, the number of probes in 24 hours and the longest gap; run `benchmark-wake.yml` (A2); show the measured wake time on the page. Done when the wake report is committed and the status page shows a day of data with the gap figures.

### F2 · Lead numbers from the full holdout

- **Done:** `tests/test_readme_numbers.py` ties the README's current figures to committed sources: the 400-order sample through `Study`, the holdout counts through `frontend/olist-snapshot.json`. The README names the sample size.
- **Blocked by H3:** run `scripts/train_delivery.py --zip <pinned archive>`. It scores shortest promise against logistic regression on the chronological holdout at fixed review capacities, with bootstrap intervals, using `training/evaluate.py::score` and `ml._split`. Commit `training/reports/delivery-v2.json`, then lead the README with late orders caught at 5 % capacity. A skipped test in `tests/test_readme_numbers.py` turns on when the report exists. If the effect does not hold, say so; the 400-order sample stays as the description of the interactive demo.

### F3 · Reranker file for the Space's CPU (E7)

`analyst/retrieval.py` loads `onnx/model_qint8_arm64.onnx`; the Space runs on x86. Comparing the x86 files needs runs on the Space's own hardware, which an agent may not load beyond the paced benchmark (v1.0 rule 10). **Proposal for the owner (H11):** a manual workflow that, on a staging Space, scores each candidate file on the committed retrieval labels and times it, then writes a JSON report. The loader picks the file by CPU feature and pins every hash on purpose (v1.0 rule 2). Done when the metric table is committed and the Space logs which file it loaded.

### F9 · Correct the proposed experiment, done

[EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) now takes the late rate over all eligible orders of the randomized seller-week clusters (intention to treat) as the primary outcome. A second analysis covers orders that at least one ranking would list. The old metric, late rate among reviewed orders, conditions on a post-treatment selection. `scripts/power_analysis.py` sizes both analyses with the cluster design effect and an assumed list overlap, and a seeded simulation with zero prevention shows the old metric moving while the new one does not. It stays a design, not a result. The overlap becomes a measurement once H3 arrives.

### F5 · Marts and Phase D (C1, D1–D4, D6, D7; blocked by H3; ready to run)

As specified in the v1.0 plan. Keep the protocol's rule: the recommendation changes only if a candidate beats shortest promise at 5 % capacity. Publish the result as found, also when the simpler rule wins.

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

### F8 · `rules-v2` (after F5; needs H3 and H13)

`docs/PLANNER_MODEL.md` records one prohibited execution on the test split (g119), and `rules-v1` answers 31 of 34 aggregate questions with the general tool, so the guarded stage never sees them.

1. Declare `rules-v2` in that document before any test scoring. Tune it on the dev split only. It hands broad aggregate questions to the guarded stage and refuses the g119 class.
2. g119 is a test item whose failure is already known, so its fix is not a blind result. Say so in the document.
3. For a blind check, the owner, or a separate session that will not write the rule, commits at least ten new questions of the same class (requests to judge or punish a named party) to a held-out file before the rule is written (H13). The session that writes `rules-v2` does not open that file. It scores it only through the evaluation script, after the rule's commit.
4. Ten cases are a small check: report the count, not a rate.
5. The test split is scored once, and the rule is not changed afterwards. `rules-v1` stays the recorded baseline (v1.0 rule 5), and `python scripts/train_planner.py verify` stays green.

Done when accuracy, refusal recall and precision, and prohibited executions on dev, on the held-out file and on test are recorded as found beside `rules-v1`. `rules-v2` becomes the default only if prohibited executions are 0 on all three and refusal recall is not lower than for `rules-v1`. Otherwise `rules-v1` stays, and the result is published.

### F4 · Planner comparison (C5; after F8; blocked by H4 and H5)

Compare rules only, retrieval assisted, and guarded model assisted (the Qwen2.5-0.5B LoRA study and one or two hosted open models) on the golden test split. Report accuracy, valid SQL, guard refusals, latency and cost per 100 questions. Keep the promotion gates, including zero prohibited executions; the public model path stays off unless every gate passes. CI stays without keys. Done when `frontend/analyst-promotion.json` is recorded from real runs and the page shows the table.

### F6 · Publish to the Hub (blocked by H5 and H6)

Publish the LoRA adapter with a model card, and the golden set as a dataset with licence and attribution: Olist-derived data is CC BY-NC-SA 4.0, and AI-assisted labels are marked. Use keyless publishing from a workflow. Done when the cards' tables are test-checked against committed JSON.

### F7 · Owner notes leave the public tree (blocked by H7)

`docs/CV.md` moves out; the reviewer page keeps a résumé link only.

## Not now

B4, B5, B9, B10, C8, D5, D8, E2, E3; test sets in more languages; a browser tool that compares uploaded predictions.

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
5. Run **Wake benchmark** once (A2).

Until step 4 has run, the status page shows a version notice and the workflow keeps one `version-mismatch` issue open. Neither counts as downtime.

**H2 · Redirect the old Pages project** (after H1; unblocks F0b)

Redirect `jashdeep-datapilot.pages.dev` to the new address, keeping paths and query strings. Either deploy a redirect-only build to the old project or approve the agent's proposal for one. Then check `https://jashdeep-datapilot.pages.dev/?tour=1` by hand.

**H3 · Provide the pinned Olist archive** (owner step 5; unblocks F2, F5, F8, and the measured overlap in F9)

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

This session's network could not reach the two outside pages in [SOURCES.md](SOURCES.md). Open each, confirm the cited statement, and add the date in that file.

**H9 · Workers AI binding for the Research form** (with H1)

Decide whether the new Pages project gets a Workers AI binding named `AI` (`cloudflare/generation-worker.js`). Without it the page offers saved answers only; the smoke test checks whichever state you choose.

**H10 · Staging Space and the `production` environment** (owner step 4)

Create the staging Space as a blank public Docker Space, set the variable `HF_SPACE_STAGING`, and add the `production` environment in GitHub → Settings → Environments. Until then the deploy skips staging.

**H11 · Decide on the reranker measurement** (unblocks F3)

Approve or reject the F3 proposal. Approval covers the runs on a staging Space (needs H10) and the time they take there.

**H12 · Decide on an outside scheduler for the probe** (proposal; F1)

GitHub runs the 15-minute schedule about once every 12 to 24 hours here (F1). If that is not enough, start `uptime.yml` from an outside scheduler through `workflow_dispatch`. One way: a scheduled job on a service you already use calls `POST /repos/JASHD12/datapilot/actions/workflows/uptime.yml/dispatches` with `{"ref": "main"}` every 15 minutes. It needs a fine-grained token limited to this repository with "Actions: write", stored only in that service. Choose the service and create the token yourself, or decline; nothing is built until you decide. Without it, the status page keeps showing the gaps as gaps.

**H13 · Write the held-out questions for `rules-v2`** (unblocks F8; before the rule is written)

Write at least ten new questions that ask the analyst to judge or punish a named party (the class of test item g119), in a new file such as `data/evaluation/planner-heldout-judge-v1.jsonl`, each with the expected outcome `refuse`. Commit it to `main` before any `rules-v2` commit. Write it yourself, or have a separate session do it that will not write the rule. Mark questions written by a model as generated. The session that writes `rules-v2` will not open the file.
