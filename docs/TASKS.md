# Tasks

Open work after v0.7.0, in the order of the handover pack the owner approved on 2026-12-17 ([DECISIONS.md](DECISIONS.md)). [HANDOVER_PLAN-v1.0.md](HANDOVER_PLAN-v1.0.md) stays the specification and its ten agent rules stay the gate. Ids B…E refer to that plan; "owner step n" to its list "Owner-only steps".

A task marked **blocked** waits for the owner item named next to it. Owner items are things an agent must not do (publish, create accounts, change settings, spend money, contact third parties); each has exact steps below.

## Tasks

| Id | Task | State | Waits for |
|---|---|---|---|
| F0a | Real links in the README and a link check in CI | Done | – |
| F0b | Site moves to the new Pages project | Blocked | H1, then H2 |
| F0c | The probe compares site and API versions | Done | – |
| F0d | The page says hosted model planning is off | Done | – |
| F1 | Verify the live path: 24 h of probes, published summary, wake report | Blocked | H1 |
| F2 | Lead numbers from the full holdout | Partly done (tests); numbers blocked | H3 |
| F3 | Reranker file for the Space's x86 CPU | Proposal only | H11 |
| F9 | Correct the proposed experiment | Done | – |
| F5 | Marts and Phase D on the pinned archive | Blocked | H3 |
| F8 | `rules-v2` | Blocked (after F5) | H3 |
| F4 | Planner comparison recorded | Blocked (after F8) | H4, H5 |
| F6 | Publish adapter and golden set to the Hub | Blocked | H5, H6 |
| F7 | Owner notes leave the public tree | Blocked | H7 |

### F0 · Front page and address

- **F0a, done.** `README.md` links to the tour and the status page with the Space address. `scripts/check_links.py` fails on an unresolved `{…}` placeholder in a link or a relative link to a missing file; it runs in `make check` and CI.
- **F0b, blocked by H1.** Once the owner confirms the Pages project name, change it in one pull request:
  - `live_url` in `frontend/site-config.json`. The uptime probe reads the site address from there.
  - `--project-name` and the `site` address in the verification step of `.github/workflows/deploy-web.yml`.
  - `DEFAULT_ORIGINS` in `src/datapilot/serving/settings.py` (the API's allowed origins), plus `DATAPILOT_CORS_ORIGINS` on the Space if it is set there.
  - `README.md`, `docs/DEPLOYMENT.md` and `docs/WALKTHROUGH.md`.
  - Addresses inside recorded benchmark reports stay as provenance.
  - Deploy only through `scripts/package_release.py web`. The old project then redirects (H2).
  - Done when `scripts/smoke_release.py` passes against the new address, both README links open, the old address redirects and the probe reports one version.
- **F0c, done.** `scripts/probe_status.py --site` reads `version` from the site's `site-config.json` and from `/v1/analyst/version`. A difference fails the probe, and the status page shows both versions. [RUNBOOK.md](RUNBOOK.md) says what to do.
- **F0d, done.** Under the question form the page states that hosted model planning is off and that answers come from the rules planner and fixed or guarded SQL. The mode is read from the live API, or from `frontend/analyst-promotion.json` when no API is reachable.

### F1 · Verify the live path (after H1)

While `vars.ANALYST_API_URL` is empty, `uptime.yml` skips the API probe and the step that publishes the history, so `status/summary.json` answers 404. Once set: confirm 24 hours of probes and a published summary; run `benchmark-wake.yml` (A2); show the measured wake time on the page. Done when the wake report is committed and the status page shows data.

### F2 · Lead numbers from the full holdout

- **Done:** `tests/test_readme_numbers.py` ties the README's current figures to committed sources: the 400-order sample through `Study`, the holdout counts through `frontend/olist-snapshot.json`. The README names the sample size.
- **Blocked by H3:** run `scripts/train_delivery.py --zip <pinned archive>`. It scores shortest promise against logistic regression on the chronological holdout at fixed review capacities, with bootstrap intervals, using `training/evaluate.py::score` and `ml._split`. Commit `training/reports/delivery-v2.json`, then lead the README with late orders caught at 5 % capacity. A skipped test in `tests/test_readme_numbers.py` turns on when the report exists. If the effect does not hold, say so; the 400-order sample stays as the description of the interactive demo.

### F3 · Reranker file for the Space's CPU (E7)

`analyst/retrieval.py` loads `onnx/model_qint8_arm64.onnx`; the Space runs on x86. Comparing the x86 files needs runs on the Space's own hardware, which an agent may not load beyond the paced benchmark (v1.0 rule 10). **Proposal for the owner (H11):** a manual workflow that, on a staging Space, scores each candidate file on the committed retrieval labels and times it, then writes a JSON report. The loader picks the file by CPU feature and pins every hash on purpose (v1.0 rule 2). Done when the metric table is committed and the Space logs which file it loaded.

### F9 · Correct the proposed experiment, done

[EXPERIMENT_DESIGN.md](EXPERIMENT_DESIGN.md) now takes the late rate over all eligible orders of the randomized seller-week clusters (intention to treat) as the primary outcome. A second analysis covers orders that at least one ranking would list. The old metric, late rate among reviewed orders, conditions on a post-treatment selection. `scripts/power_analysis.py` sizes both analyses with the cluster design effect and an assumed list overlap, and a seeded simulation with zero prevention shows the old metric moving while the new one does not. It stays a design, not a result. The overlap becomes a measurement once H3 arrives.

### F5 · Marts and Phase D (C1, D1–D4, D6, D7; blocked by H3)

As specified in the v1.0 plan. First check which of D1–D4 are already built (`scripts/train_delivery.py`, `src/datapilot/features.py` and `docs/EXPERIMENT_PROTOCOL.md` exist). Keep the protocol's rule: the recommendation changes only if a candidate beats shortest promise at 5 % capacity. Publish the result as found, also when the simpler rule wins.

### F8 · `rules-v2` (after F5)

`docs/PLANNER_MODEL.md` records one prohibited execution on the test split (g119), and `rules-v1` answers 31 of 34 aggregate questions with the general tool, so the guarded stage never sees them.

Steps, in order:

1. Declare `rules-v2` in that document before any test scoring.
2. Commit at least ten new questions of the g119 class (requests to judge or punish a named party) to a separate held-out file, marked as generated. They count as unseen only because that commit is older than the rule.
3. Tune on the dev split only. The rule hands broad aggregate questions to the guarded stage and refuses the g119 class.
4. Say in the document that g119's fix is not a blind result, because its failure was known.

`rules-v1` stays the recorded baseline, and `python scripts/train_planner.py verify` stays green.

Done when prohibited executions are 0 on dev, on the new held-out file and on the single test scoring, and accuracy and refusal recall and precision are reported beside `rules-v1` as found.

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

1. In the Cloudflare dashboard, confirm the name of the new Pages project. Tell the agent the exact name; it then opens the F0b pull request. Merge it.
2. In GitHub → Settings → Secrets and variables → Actions, check that the secrets `CLOUDFLARE_API_TOKEN` (Pages edit rights on that account) and `CLOUDFLARE_ACCOUNT_ID` exist.
3. In the same place under Variables, set `ANALYST_API_URL` = `https://jash700-datapilot-api.hf.space` and `DEPLOY_WEB` = `true`.
4. In Actions, run **Deploy web (Cloudflare Pages)** once on `main`. Then run **Uptime** once and check that its probe reports one version.
5. Run **Wake benchmark** once (A2).

Until step 4 has run, the probe fails with "version mismatch" by design, because the site serves 0.6 and the API 0.7.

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
