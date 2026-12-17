# Decisions

A dated log of decisions the owner took, newest first. Each entry says what was decided and why, and links the change that carried it out. Architecture decisions with longer reasoning live in [`adr/`](adr/). Open work that follows from these decisions is in [TASKS.md](TASKS.md).

## 2026-12-17 · Second issue of the handover pack

The planning session issued a second version of the pack the same day, after [#33](https://github.com/JASHD12/datapilot/pull/33) had carried out the first. The tasks stay as recorded in [TASKS.md](TASKS.md); where the second issue differs, the recorded text was changed:

- **F0c: a version difference is not downtime.** The first issue asked the probe to fail when the site and the API report different versions, and #33 built that. It was wrong. The probe compares versions only after the API has answered, so a difference lowered the public availability figure and would have opened an uptime issue for an API that was up.
  - Now `ok` and availability mean that the API answered. The version comparison is its own field with a notice, and a difference opens its own `version-mismatch` issue.
  - Rows already written with "version mismatch" count as answered. No row is deleted or rewritten.
- **F8: the held-out check must be blind, and "done" means recorded as found.** The first issue let the session that writes `rules-v2` also write the "unseen" questions, and its "done when" named a result to reach. That invites tuning the rule until the result is reached.
  - Now the owner, or a separate session, commits the held-out questions first (H13). The rule's author does not open them, and ten cases are reported as a count.
  - Results are recorded as found. `rules-v2` becomes the default only if prohibited executions are 0 on dev, held-out and test, and refusal recall does not drop.
- **F1: the recorded text was out of date.** `ANALYST_API_URL` is set, and one probe was published at 00:53 UTC.
  - The cause of the gaps was read from the workflow runs: GitHub runs the schedule about once every 12 to 24 hours here, whatever the cron says.
  - The summary now reports gap figures. A second scheduler is not built; H12 is the proposal.

## 2026-12-17 · Handover pack approved

The owner approved a handover pack that orders the remaining work of [HANDOVER_PLAN-v1.0.md](HANDOVER_PLAN-v1.0.md) and corrects it in a few places. The v1.0 plan stays the specification and its ten agent rules stay the gate. The pack adds tasks F0 to F9, listed with their state in [TASKS.md](TASKS.md).

Why: a visitor should get from the link to a first answer in under two minutes. On that day the README had two broken links, the web site served an older release than the API, and the status page had no data. After that, the lead numbers should rest on the full holdout, the planner should refuse what its own policy forbids, and the proposed experiment should measure what it claims.

What the pack decides beyond the v1.0 plan:

- **Order.** F0 (front page and address) first, then F1, F2, F3 and F9 in December 2026; F5, F8, F4 and F6 as the owner steps arrive; F7 when the owner confirms a private copy.
- **Not now:** B4, B5, B9, B10, C8, D5, D8, E2, E3; test sets in more languages; a browser tool that compares uploaded predictions.
- **Not to build:** a hosted mode where visitors upload their own data; streaming answers, more tracing and more follow-up questions. The tracing and follow-ups that shipped in 0.7 stay as they are; they are not extended.
- **Agents do not act outside the repository.** Posting, publishing, accounts, repository settings, spending and contacting third parties become owner items with exact steps.
- **Sources.** Every outside fact is read again on its official page and noted with the date in [SOURCES.md](SOURCES.md).

Answers the owner gave the same day:

| Question | Answer | Consequence |
|---|---|---|
| Is the new Pages project name confirmed? | Not yet | F0b (the move to the new address) waits for owner item H1 |
| Is the pinned Olist archive available now? | Not now | F2's full-holdout numbers, F5 and F8 wait for owner item H3 |
| Is there a README draft from another session to port? | No | The README on `main` is the base |

## 2026-12-17 · Planner extra keeps `llama-cpp-python` 0.3.16

Dependabot ignores `llama-cpp-python`, so the `planner` extra stays on the version the recorded planner study used. A newer build changes the runtime the study measured. Change: [#32](https://github.com/JASHD12/datapilot/pull/32).

## 2026-12-16 · Training pins are excluded from Dependabot

`training/**` holds the exact environment of recorded runs; bumping it would make a re-run differ from the published one. Dependabot skips those paths, and the GitHub Actions bumps are merged together. Changes: [#24](https://github.com/JASHD12/datapilot/pull/24), [#30](https://github.com/JASHD12/datapilot/pull/30).

## 2026-12-16 · Container base on Python 3.12

The image pins Python 3.12, a version CI tests, and the code passes the stricter typing of mypy 2. Change: [#14](https://github.com/JASHD12/datapilot/pull/14).
