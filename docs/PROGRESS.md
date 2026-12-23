# Progress

Every agent session ends with a short report here, newest first (third issue of the handover pack, [DECISIONS.md](DECISIONS.md)). Each report names the live addresses, the commits, the checks that passed, the result files, the known limits, the running costs, and the owner approvals still open. Open work is in [TASKS.md](TASKS.md).

## 2026-12-23 · Live model answers are on

- **Live addresses.** Site `https://datapilot-analyst.pages.dev` and API `https://jash700-datapilot-api.hf.space`: both v0.10.0, from `fe33a3c`.
- **Commits.** Pull request #58, merged as `fe33a3c`.
- **What happened.** The owner added the binding `AI` on the Workers Free plan. **Deploy web** run 51333170404 asked the model one question twice. The answer without evidence was blocked, because it names no source; the answer with evidence was accepted. **Deploy API** run 51333170406 succeeded.
- **Known limits.** The Pages address was not opened in a browser from here. One question is a check that the path works, not a measurement of quality. The recorded study is unchanged.
- **Running costs.** None on the Workers Free plan.
- **Owner approvals still open.** H14, H15, H16, and the others in [TASKS.md](TASKS.md). Pull requests #36, #51 and #52.

## 2026-12-23 · Check for live model answers

- **What was built.** `scripts/check_live_model.mjs` and a step in **Deploy web** that runs it after the upload. The sentences about the missing secrets are corrected. The site, the Worker and the behaviour of the API are unchanged.
- **Checks that passed.** `make check`, and the new check in `scripts/test_generation.mjs` against the real Worker code: no model, a model that answers, an exhausted allowance, and altered replies.
- **Model download.** Hugging Face answered 504 in three Docker builds of this pull request, all on runners in the western US. The three builds on runners elsewhere passed. The download now makes up to four attempts, which helps with a short interruption: in the third failed build all four attempts, over about five minutes, got a 504. The pinned digests are still checked.
- **Security update.** `pypdf` 6.21.4 → 7.2.0 (CVE-2026-150312), found by the `supply-chain` check. The changed lock file redeploys the API with the merge.
- **Known limits.** No live answer has been seen yet: the binding `AI` was not confirmed when this was written. A single visitor can use up the daily allowance.
- **Running costs.** None on the Workers Free plan. With the binding, each web deploy makes two model calls.
- **Owner approvals still open.** H9: add the binding. H14, H15, H16, and pull requests #36, #51 and #52.

## 2026-12-22 · The public site is on 0.10.0

- **Live addresses.** Site `https://datapilot-analyst.pages.dev` and API `https://jash700-datapilot-api.hf.space`: both v0.10.0, from `3a96086`.
- **What happened.** The owner added the two Cloudflare secrets (H1 step 2). **Deploy web** run 51120553483 is the first in which the workflow uploaded the site itself. Later merges that change the site now publish it without a manual upload.
- **Checks that passed.** In that run, the comparison of the served files with the build, on both addresses. **Uptime** run 51121038997 at 17:19 UTC: one version for site and API. Issue #56 is closed.
- **Commits.** None on `main`. This report waits on the branch `claude/adoring-keller-rafiuv` for the next pull request.
- **Known limits.** The Pages address was not opened in a browser from here, because this environment cannot reach it.
- **Running costs.** None.
- **Owner approvals still open.** H9, H14, H15, H16, and the others in [TASKS.md](TASKS.md). Pull requests #36, #51 and #52.

## 2026-12-22 · Release 0.10.0 and the capacity test

- **Live addresses.** API `https://jash700-datapilot-api.hf.space`: v0.10.0. Site `https://datapilot-analyst.pages.dev`: still v0.7.0, because the Cloudflare secrets are missing. The owner chose to merge without them; issue #56 records the difference.
- **Commits.** Pull request #55, merged as `9e221e4` with a merge commit, so that the formatting commit in `.git-blame-ignore-revs` stays on `main`. The deploy created the tag and release `v0.10.0`.
- **Checks that passed.** Deploy API run 50931357084. From here: the smoke test and the code snippets against the public API, and in a browser on the Space address the four role paths, the search, planner and model demos, at 1366 and 390 px, without errors. Uptime run 50933366257.
- **Result files.** `docs/benchmarks/analyst-capacity.json` (run 50933362680).
- **Failures on the way.** The first capacity run (50931432589) was not used: two requests failed in the client, not in the API. The defect was reproduced and fixed before the second run. Both runs show the same throughput, about 7 to 9 answers a second.
- **Known limits.**
  - Deploy web packaged the site but did not upload it. The Pages address was not opened from here, because this environment cannot reach it.
  - The report's steps were copied from the run's log, because the environment cannot download workflow artifacts.
  - Capacity was measured once, on a GitHub runner. The Space was not load-tested.
- **Running costs.** None.
- **Owner approvals still open.** The two Cloudflare secrets, then **Deploy web** on `main`. The rest as in the report below. Dependabot closed #50 and #53 itself.

## 2026-12-21 · Live demos by role: G0 to G15, versions 0.8.0, 0.9.0 and 0.10.0

- **Live addresses.** Unchanged and still v0.7.0: site `https://datapilot-analyst.pages.dev`, API `https://jash700-datapilot-api.hf.space`. Nothing here is deployed or merged.
- **Commits.** On the branch `claude/adoring-keller-rafiuv`, from `315d67b` on. No pull request is open.
- **What was built** ([HANDOVER_PLAN-2026-12.md](HANDOVER_PLAN-2026-12.md), details in the [changelog](../CHANGELOG.md)):
  - 0.8.0: SQL guard as an allow-list, page speed and stability, browser code in modules, first screen with four role paths, live proof on the status page.
  - 0.9.0: break-it run, simulator with uncertainty, SQL sandbox, retrieval inspector, closest supported questions.
  - 0.10.0: typed API with snippets, MCP endpoint, planner error explorer, model answers with and without evidence, capacity test.
- **Checks that passed.** Everything in `make check`; the Python suite on 3.11 with the newest allowed packages and on 3.12 with the locked ones; the browser suite on fixtures and on a local API; page quality on five routes; the smoke test on the packaged Space, with the switches on and off. The container itself was built by CI only, because this environment has no Docker daemon.
- **Result files.** `frontend/demo-records.json`, `frontend/planner-errors.json`, `frontend/evidence-ledger.json`, `frontend/analyst-suggestions.json`, and `frontend/analyst-evaluation.json` for each version.
- **Failures on the way.** CI failed on 2026-12-21 for three pushes in the Python 3.11 job: a newer sqlglot words the refusal of deep nesting differently. The guard now gives one reason for it.
- **Known limits.**
  - The capacity test has no recorded run. Its workflow can be started once it is on `main`.
  - The model demo shows saved answers from 2026-11-12, which no person has reviewed, until H9.
  - Closest supported questions were scored on eight stopped test questions. Labels are an AI-assisted draft.
  - Whether visitors use the role paths is not measured (H16).
  - `frontend/delivery-route.svg` is no longer used by any page. It still ships; removing it is left to the owner.
- **Running costs.** None. The environment used for this work may now also reach `us.aws.cdn.hf.co`, for the pinned retrieval models.
- **Owner approvals still open.** The two Cloudflare secrets before the merge (H1 step 2), H9, H14, H15, H16, and H2 to H8 and H10 to H13 as listed in [TASKS.md](TASKS.md). Dependabot #51 and #52.

## 2026-12-21 · Cloudflare Pages launch

- [The new demo](https://datapilot-analyst.pages.dev/) serves v0.7.0. Chrome sent the 40-order example to the live Hugging Face API and displayed its answer. The deployed manifest, site configuration, nine frontend assets and API version matched the release checks.
- The verified dashboard upload used the existing Pages project. Automated Pages deploys still need both Cloudflare repository secrets. The optional Research generator shows saved examples. The previous address remains available.
- The README, interview walkthrough, deployment workflow and uptime probe point to the verified address. No paid resources were added.

## 2026-12-20 · State check and records

- **Live addresses.** API: `https://jash700-datapilot-api.hf.space`, v0.7.0. Site: `https://jashdeep-datapilot.pages.dev`, still v0.6.0 (last probe 16:04 UTC), so issue #37 stays open.
- **Commits.**
  - `e17584d`, pushed to `main` from the owner's account without a pull request:
    - front page and analyst pages reworked, with a page finder and a colour theme switch;
    - `scripts/check_frontend_release.py`, which compares the deployed UI files and versions with the staged release, called from Deploy web and Deploy API;
    - the CI browser job runs the Playwright suite in Chromium;
    - the API docs page has a worked example;
    - the API allows `https://datapilot-analyst.pages.dev` as a second site origin.
  - CI and CodeQL passed on it. The pull request that carries this report records it in `CHANGELOG.md`, [TASKS.md](TASKS.md) (H1) and [RUNBOOK.md](RUNBOOK.md).
- **Checks that passed.** `make check` before the commit; CI on the pull request.
- **Result files.** None new.
- **Known limits.**
  - The Deploy web run after `e17584d` (50661133029) ended with success without deploying, because the Cloudflare secrets are still empty. The workflow now skips the upload in that case.
  - `main` has no ruleset yet; the owner has the import file.
  - `e17584d` went to `main` without a pull request, so it skipped the pull request checks and the changelog rule. It passed CI on the push.
- **Running costs.** None.
- **Owner approvals still open.**
  - The two Cloudflare repository secrets (H1 step 2), then Deploy web.
  - Importing the `main` ruleset.
  - Confirming whether `datapilot-analyst` is the new Pages project (H1 step 1, F0b).
  - H2 to H13 as listed in [TASKS.md](TASKS.md); PR 36; Dependabot grouping; the workflow lockfile.

## 2026-12-18 · Owner steps within the agent's reach

- **Live addresses.** API: `https://jash700-datapilot-api.hf.space`, v0.7.0, release `8e5cac19…`. Site: `https://jashdeep-datapilot.pages.dev`, still v0.6.0, so issue #37 stays open. Status page: the site's `#status` route, fed from the `status` branch.
- **Commits.** #44 recorded the passing live evaluation. The pull request that carries this report records the F1 figures, one source check and this session's owner steps ([DECISIONS.md](DECISIONS.md), 2026-12-18).
- **Owner steps done by the agent.** Issue #38 was closed with a comment giving run 50186297199. **Uptime** was run once by hand (run 50188495031, success: site and API answered, versions still differ).
- **Checks that passed.** `make check` before the commit; CI on the pull request.
- **Result files.** None new. The F1 figures were read from the `status` branch: 6 probes in the first day against 92 scheduled; the longest gap was 440 minutes.
- **Known limits.**
  - The environment's GitHub access refuses Actions secrets, variables and environments, so H1 steps 2 and 3 (check the Cloudflare secrets, set `DEPLOY_WEB`) remain with the owner.
  - **Wake benchmark** was not started: it restarts the production Space and waits for the owner's confirmation.
  - The comment on #38 was posted under the owner's account. It is marked as generated, and it was posted under the owner's general authorization rather than drafted for them.
  - Two sources remain for H8.
- **Wake benchmark.** Run once with the owner's permission (run 50194996731, success). Each trial recorded 5.1 s, but the old process was still answering: the live process started at 00:45:40 UTC, after the script had counted it as ready. The figure is not used. The script was fixed to wait for a process with a new start time. The owner allowed a second run (50280773750) with the fixed script. Each trial was answered by a new process: median 11.2 s, maximum 17.2 s, 3 trials, no timeouts. The result is committed in `docs/benchmarks/analyst-wake.json`, quoted in the README and shown on the status page. An Uptime run after it confirmed the API answers.
- **Deploy web.** The owner set `DEPLOY_WEB`, and the agent started **Deploy web** (run 50286886442). It failed at the Cloudflare step because the token secret is missing; both `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` reached the step empty. The site still serves 0.6.0, and #37 stays open. The check after the deploy is fixed for the 403 that `pages.dev` gives Python's default User-Agent.
- **Running costs.** None.
- **Owner approvals still open.** H1 step 2 (the two Cloudflare secrets), then step 4 again; H1 step 1 (step 5 done), H2 to H7, H8 (two sources), H9 to H13. Pull request 36. Dependabot grouping and the workflow lockfile.

## 2026-12-17 · F1 (a, b), F10 for `rules-v1`, F12

- **Live addresses.** API: `https://jash700-datapilot-api.hf.space`, v0.7.0, release `3cdae4ce…` (nightly live evaluation, 08:51 UTC). Site: `https://jashdeep-datapilot.pages.dev`, v0.6.0: the uptime probe opened issue #37 at 07:09 UTC because the two versions differ. Status page: the site's `#status` route, fed from the `status` branch (three probes recorded so far). The API's release changed to `838766c0…` after #41 deployed.
- **Commits.** #39 (third issue recorded), #40 (F1 a, b: the probe checks the site itself; counts before shares), #41 (F10: protocol 2 declared, then `rules-v1` scored under it), and the pull request that carries this report (F12: actions pinned to commit ids).
- **Checks that passed.** `make check` before each commit (368 passed, 1 skipped at the end); browser unit tests and the Playwright suite with zero CSP violations; CI and CodeQL green on #39 to #41; `evaluate_planner_hybrid.py --check`; every workflow file parses.
- **Result files.** `training/reports/hybrid-planner.json` and its site copy `frontend/analyst-hybrid.json`, schema 2, with protocol 2 rows for `rules-v1` from the committed answers. Nothing was measured live from this session.
- **Known limits.**
  - Issue #38: the nightly live evaluation found test item g051 ("Where does the data come from and under which license?") answered by the local rules but not by the live service. Cause, read with one request to the live API on 2026-12-17 (release `838766c0…`): the rules plan a search and the live service refuses at stage `retrieval_threshold` (`below_threshold`). The Space image sets `DATAPILOT_RETRIEVAL_DIR` (`Dockerfile`), so it searches with the retrieval models and their abstention threshold; the local comparison in `scripts/evaluate_live.py` searches without them and answers. So the check compares two configurations for search questions. Fixed afterwards at the owner's request: the nightly check now runs its local side with the same pinned models, and lists an item searched by another method as not comparable. The threshold was not changed (it was chosen on dev questions); the wrong refusal of g051 is recorded under F3. The owner ran the fixed check by hand (run 50186297199, 2026-12-17 23:46 UTC, release `8e5cac19…`): the models downloaded and passed their hash check, `local_search_method` is `rerank`, nothing is listed as not comparable, no regression, 100 items scored, accuracy 0.53. #38 can be closed.
  - Issue #37 stays open until H1 steps 2 to 4 deploy the site.
  - The status page shows counts only: three probes are below the 20 a share needs (F1 b).
  - F12: `deploy-web.yml` and `benchmark-wake.yml` need the owner's variables and secrets and were not run with the pins; they were checked only by `tests/test_workflow_pins.py`, so the owner's next run of each is their first real run. `deploy-api.yml` and `eval-live.yml` run with the pins on their next push or schedule.
  - The protocol 2 scores at c = 10 and c = n are lower bounds for questions judged by plan equality; mart questions are not scorable until H3.
  - The three outside sources added in the third issue were checked on their pages (the owner allowed the hosts in a new `datapilot` environment); see [SOURCES.md](SOURCES.md). GitHub's guide now names workflow dependency lockfiles as stronger than commit pins: a proposal, not built. The two sources of the first issue remain for H8.
- **Running costs.** None started by this session.
- **Owner approvals still open.** H1 to H13 in [TASKS.md](TASKS.md). Issues #37 and #38. Pull request 36 from another session, reviewed and unchanged. Grouping Dependabot's action updates monthly, and adopting a workflow dependency lockfile (F12), are the owner's calls. Issue #38 can be closed: the fixed check passed.

## 2026-12-17 · Third issue recorded

- **Live addresses.** API: `https://jash700-datapilot-api.hf.space` (Hugging Face Space). Site: `https://jashdeep-datapilot.pages.dev`, reported to serve an older release because every **Deploy web** run so far was skipped (H1). Status page: the site's `status.html`, fed from the `status` branch.
- **Commits.** This report arrives with the pull request that records the third issue of the pack in [TASKS.md](TASKS.md) and [DECISIONS.md](DECISIONS.md). Earlier the same day: #33, #34, #35.
- **Checks that passed.** `make check` before the commit; CI on the pull request.
- **Result files.** None new. No number was measured in this session.
- **Known limits.** GitHub runs the 15-minute probe schedule about once every 12 to 24 hours here (F1). The planner report is protocol 1 only until F10 lands. Outside sources in [SOURCES.md](SOURCES.md) could not be re-checked from this environment (H8).
- **Running costs.** None started by this session: no paid service, no new account, no hosted model call.
- **Owner approvals still open.** H1 to H13, as listed in [TASKS.md](TASKS.md). Pull request 36 from another session is open and was reviewed, not changed.
