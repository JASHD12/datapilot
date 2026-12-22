# Decisions

A dated log of decisions the owner took, newest first. Each entry says what was decided and why, and links the change that carried it out. Architecture decisions with longer reasoning live in [`adr/`](adr/). Open work that follows from these decisions is in [TASKS.md](TASKS.md).

## 2026-12-21 · Live demos by role, and what returns from "Not now"

The owner approved [HANDOVER_PLAN-2026-12.md](HANDOVER_PLAN-2026-12.md) and asked for it to be carried out. Its tasks are G0 to G15 in [TASKS.md](TASKS.md).

| Topic | Decision |
|---|---|
| First screen | One clear result, then four role paths: AI, ML, data science, software. The question box and the simulator follow |
| Live AI model | Both: a read-only MCP endpoint, and the Cloudflare Workers AI binding for the existing grounded-answer code (H9) |
| Visitor SQL | Yes, after the SQL guard is an allow-list (G1). It gets an off switch and its own rate limit (G8), and an ADR that changes [ADR 0002](adr/0002-aggregate-marts-and-guarded-sql.md) |
| Back from "Not now" | Frontend code cleanup (B9), capacity test (E3), API snippets and MCP (B10) |
| Dependencies | `mcp` at run time; `eslint`, `prettier`, `typescript` and `@axe-core/playwright` for development. Any other is a proposal first |
| Unchanged | Plain JavaScript without a framework, rules as the fast path, free hosting only, question text stored only with opt-in feedback, no IP addresses, and the rest of "Not now" and "Not to build" |

**SQL guard.** While planning, the guard was found to accept a query that reads a table outside its allow-list, through a CTE of the same name. No visitor could reach it: the model route is off and no marts are present. G1 fixes it before any other task.

## 2026-12-18 · The agent does the owner steps it can reach

On 2026-12-18 the owner told the agent to do whatever it can on their behalf. Through this environment's GitHub access the agent can start workflows and change issues. It cannot read or set Actions secrets, variables or environments, and it has no Cloudflare or Hugging Face access. So:

- The agent closed issue #38 with a comment that gives the passing run.
- It started **Uptime** once by hand.
- It re-checked the Cloudflare row of [SOURCES.md](SOURCES.md) in the page's official source on GitHub, because the page's host is not reachable from this environment.
- It recorded the probe figures of the first published day under F1 in [TASKS.md](TASKS.md).

Starting **Wake benchmark** was held for the owner's confirmation, because it restarts the production Space three times. Setting `DEPLOY_WEB` (H1 step 3) stays with the owner. The H8 text in TASKS was changed in place to list the two sources still unchecked.

## 2026-12-17 · Third issue of the handover pack (revision 4 and its addendum)

The planning session sent revision 4 of the pack and, later the same day, an addendum; the owner chose to record both and to carry out the tasks that need no owner item. The recorded text in [TASKS.md](TASKS.md) was changed in place; this entry says what changed and why.

**Three more rules for every session**, joining those of the earlier issues:

- End every session with a short report in [PROGRESS.md](PROGRESS.md): live addresses, commits, checks that passed, result files, known limits, running costs, and the owner approvals still open.
- Text that leaves the repository under the owner's name (an issue, a comment, a post, an abstract, a note to a maintainer) is drafted as a fact sheet; the owner writes the final wording. Each draft carries one line on how the tool was built, for the owner to keep or reword. No specification proposal is drafted as a pull request, and no draft asks for stars or votes.
- Hugging Face: no session proposes to delete, duplicate, transfer or re-create an existing Space or dataset. A re-creation can fail: Hugging Face's documentation says Gradio and Docker Spaces need a paid plan to create (checked 2026-12-17; the relayed start date, July 2026, is not on the page; [SOURCES.md](SOURCES.md)).

**What changed in the tasks:**

- **F1 (a), (b): before F0b, no owner item.** The uptime job ended at the site check when the site did not answer, so no row was written; the site check moves into the probe as `site_ok`. A share of two probes read as "100%"; counts now come first.
- **Presentation rule for availability shares, recorded before the change (F1 b).** A window shows "X of Y probes answered; Z were scheduled". It shows a share only when it holds at least 20 probes and at least half of the probes the committed cron asked for in it (every 15 minutes since 2026-12-16 18:56 UTC, so 96 a day; every 6 hours before); otherwise it says "not enough probes yet". Twenty keeps a single failure from moving the share by more than 5 points; half of the schedule keeps a share from describing a window that was mostly not observed.
- **F10, new: evaluation protocol 2** with eight outcomes (the addendum added "answered although a clarification was expected"), Wilson intervals, a reliability score at c = 0, 10 and n, two baselines, and paired tests for comparisons. Protocol 1, its report and its gate stay as recorded.
- **F12, new: workflow actions pinned to commit ids.** Conflict recorded for the owner: the pack asks to propose `.github/dependabot.yml` for `github-actions` as its own commit, but the file already exists and covers `github-actions` weekly, so nothing is added. Trade-off: a commit id cannot be moved like a tag, but Dependabot raises no vulnerability alert for an action pinned by commit id, so the weekly version updates are what keep the pins current. Grouping them monthly stays an owner decision. The pack named six workflow files; there are seven (`codeql.yml` was not listed), and all are pinned.
- **F11, new: outside scheduler**, a design for H12; built only after the owner approves it.
- **F0b in two steps with three checks.** `scripts/smoke_release.py` tests the API only, so it cannot show that a new site answers. The old address stays the public link until the checks pass at the new one.
- **F3:** the decision rule and its thresholds (nDCG@10 falls by no more than 0.005; warm p95 improves by at least 10 %) are recorded before the runs, and the owner approves them with H11.
- **F5:** a secondary analysis (review queues per day) is declared before the pinned archive is scored. The primary comparison and the decision rule do not change.
- **F8:** H13 asks for 30 refusals and 30 harmless look-alikes; every count is printed with its Wilson bound; a limit for refused look-alikes (proposal 3 of 30) is declared before the rule is written; scored with protocol 2.
- **F4:** scored with protocol 2; candidate models to read first; model revision and prompt hash with every row; a small adversarial set; one sentence on what public leaderboards measure.
- **Order:** F1 (a) and (b), F10 for `rules-v1`, F12; after H1 F0b; after H12 F11; after H3 F5, F2, F8 (with H13); after H4 and H5 F4, F6; after H7 F7; after H11 F3.
- **No task:** the engine-level guards a review asked for exist (`agent/executor.py`, `agent/sql_guard.py`, [THREAT_MODEL.md](THREAT_MODEL.md)).

**Pull request 36.** Another session opened [#36](https://github.com/JASHD12/datapilot/pull/36) (README and changelog) while this issue was recorded, which the pack's rule of one agent per repository does not foresee. The owner asked for a review of it, not to stop it; it is left unchanged.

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
