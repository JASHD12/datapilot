# Progress

Every agent session ends with a short report here, newest first (third issue of the handover pack, [DECISIONS.md](DECISIONS.md)). Each report names the live addresses, the commits, the checks that passed, the result files, the known limits, the running costs, and the owner approvals still open. Open work is in [TASKS.md](TASKS.md).

## 2026-12-17 · F1 (a, b), F10 for `rules-v1`, F12

- **Live addresses.** API: `https://jash700-datapilot-api.hf.space`, v0.7.0, release `3cdae4ce…` (nightly live evaluation, 08:51 UTC). Site: `https://jashdeep-datapilot.pages.dev`, v0.6.0: the uptime probe opened issue #37 at 07:09 UTC because the two versions differ. Status page: the site's `#status` route, fed from the `status` branch (three probes recorded so far).
- **Commits.** #39 (third issue recorded), #40 (F1 a, b: the probe checks the site itself; counts before shares), #41 (F10: protocol 2 declared, then `rules-v1` scored under it), and the pull request that carries this report (F12: actions pinned to commit ids).
- **Checks that passed.** `make check` before each commit (368 passed, 1 skipped at the end); browser unit tests and the Playwright suite with zero CSP violations; CI and CodeQL green on #39 to #41; `evaluate_planner_hybrid.py --check`; every workflow file parses.
- **Result files.** `training/reports/hybrid-planner.json` and its site copy `frontend/analyst-hybrid.json`, schema 2, with protocol 2 rows for `rules-v1` from the committed answers. Nothing was measured live from this session.
- **Known limits.**
  - Issue #38: the nightly live evaluation found test item g051 ("Where does the data come from and under which license?") answered by the local rules but not by the live service. Not diagnosed: the live API is not reachable from this environment. A lead to check first: the Space image sets `DATAPILOT_RETRIEVAL_DIR` (`Dockerfile`), so it searches with the retrieval models, while the local comparison in `scripts/evaluate_live.py` runs without them.
  - Issue #37 stays open until H1 steps 2 to 4 deploy the site.
  - The status page shows counts only: three probes are below the 20 a share needs (F1 b).
  - F12: `deploy-web.yml` and `benchmark-wake.yml` need the owner's variables and secrets and were not run with the pins; they were checked only by `tests/test_workflow_pins.py`, so the owner's next run of each is their first real run. `deploy-api.yml` and `eval-live.yml` run with the pins on their next push or schedule.
  - The protocol 2 scores at c = 10 and c = n are lower bounds for questions judged by plan equality; mart questions are not scorable until H3.
  - Outside sources added in the third issue (GitHub's hardening guide, Hugging Face's Space pricing, the TrustSQL paper) could not be read from this environment (H8).
- **Running costs.** None started by this session.
- **Owner approvals still open.** H1 to H13 in [TASKS.md](TASKS.md). Issues #37 and #38. Pull request 36 from another session, reviewed and unchanged. Grouping Dependabot's action updates monthly (F12) is the owner's call.

## 2026-12-17 · Third issue recorded

- **Live addresses.** API: `https://jash700-datapilot-api.hf.space` (Hugging Face Space). Site: `https://jashdeep-datapilot.pages.dev`, reported to serve an older release because every **Deploy web** run so far was skipped (H1). Status page: the site's `status.html`, fed from the `status` branch.
- **Commits.** This report arrives with the pull request that records the third issue of the pack in [TASKS.md](TASKS.md) and [DECISIONS.md](DECISIONS.md). Earlier the same day: #33, #34, #35.
- **Checks that passed.** `make check` before the commit; CI on the pull request.
- **Result files.** None new. No number was measured in this session.
- **Known limits.** GitHub runs the 15-minute probe schedule about once every 12 to 24 hours here (F1). The planner report is protocol 1 only until F10 lands. Outside sources in [SOURCES.md](SOURCES.md) could not be re-checked from this environment (H8).
- **Running costs.** None started by this session: no paid service, no new account, no hosted model call.
- **Owner approvals still open.** H1 to H13, as listed in [TASKS.md](TASKS.md). Pull request 36 from another session is open and was reviewed, not changed.
