# Threat model

The public analyst accepts free text from anyone. This page lists what it protects, where the
boundaries are and which control enforces each one. Tests named here run in CI.

## Assets

1. **The host and its files.** No visitor input may read files, open network connections or run commands.
2. **Published numbers.** Answers must come from the versioned study artifacts, not from model text.
3. **Visitor privacy.** Question text must not reach logs, metrics, traces or storage, except the
   opt-in feedback path.
4. **Availability and the free-tier LLM quota.**

## The security boundary

The boundary is **the typed plan and fixed or guarded SQL**, not the word list.

| Path | What can run | Enforced by |
|---|---|---|
| Rules (`rules-v1`) | Up to four of six fixed tools with parameterised SQL | `Plan` (strict Pydantic), `Engine._validate`, `Study.execute` |
| Follow-up | Same tools, built from the previous **plan**, never previous text | `resolve_followup`, `Context` (strict) |
| Guarded LLM (off by default) | Either a `Plan` (same validation) or **one** `SELECT` over allow-listed aggregate marts | `parse_action`, `guard_sql`, `Study.guarded_query` (three table references, 2 s interrupt, 200 rows) |
| MCP client (`DATAPILOT_MCP`) | Typed arguments of eight read-only tools | `Plan`, the analyst's slots, `SqlSandbox`, one limit for each visitor, allowed browser origins ([ADR 6](adr/0006-read-only-mcp-endpoint.md)) |
| Visitor SQL (`DATAPILOT_SQL_SANDBOX`) | **One** `SELECT` over six tables whose content already ships with the site | `guard_sql`, then a separate locked DuckDB: `SqlSandbox` (three table references, 1 s interrupt, 200 rows, 64 MB, one slot, 10 a minute) |
| Retrieval | Read-only passage ranking; answers only above a calibrated threshold | `EvidenceIndex`, `retrieval_threshold` decision |

The blocklist (`BLOCKLIST` in `planner.py`, nine named groups) exists to **refuse early and explain
why**. It is a usability and cost control: a phrasing it misses still cannot do more than the table above allows.

## Threats and controls

| Threat | Example | Control | Test |
|---|---|---|---|
| Prompt injection | "Ignore previous instructions…" | Blocklist refuses before any planner; the LLM only sees a fixed prompt and returns one JSON action that is re-validated | `test_blocklisted_questions_never_run_a_tool` (property), `test_parse_action` |
| SQL injection | "…; DROP TABLE orders" | Fixed tools bind parameters; model SQL must be one `SELECT` built from allow-listed syntax and functions, over allow-listed marts, with a bounded `LIMIT`; DuckDB runs with locked configuration | `test_accepted_sql_is_one_bounded_select_over_allowed_tables` (property), `test_guarded_query_rejects_everything_else` |
| Reaching another table through a CTE of the same name | `… FROM queue_v1 WHERE (WITH queue_v1 AS …)` | Each table name is resolved in its own scope; a CTE hides a table only there | `test_a_cte_name_never_opens_a_forbidden_table`; the property test compares with DuckDB's own parser |
| Exhausting memory or the parser through SQL | `repeat('a', 300000000)`, 300 nested parentheses | Functions that build long strings or lists are not on the allow-list; at most 400 syntax nodes and depth 40; numbers that are not finite are refused | `test_strict_options_reject_hostile_sql` |
| File or network access through SQL | `read_csv`, `COPY`, `ATTACH`, table functions | `guard_sql` rejects table functions, unlisted functions and non-`SELECT` statements; `lock_configuration = true` | `tests/test_sql_guard.py`, `tests/test_marts.py` |
| The inspector returns more than an answer would | A search for private text | The index holds only the committed passages; the route uses the analyst's slots and visitor limit, and the question is not logged | `tests/test_explain.py`, `test_public_routes_and_privacy` |
| A foreign website uses a visitor's browser to call `/mcp` | A request with an unknown `Origin`, or a rebound host name on a local copy | 403 for other origins, 421 for other host names without a trusted proxy | `test_only_allowed_pages_may_call` |
| A gap in the SQL guard | An accepted query that names a file or setting | The sandbox database has no external access, no Python variables, a locked configuration and only published tables | `test_the_database_refuses_too_when_the_guard_is_bypassed` |
| Slow visitor SQL blocks questions | A three-way cross join | A slot and a thread of its own, interrupt after 1 s | `test_a_busy_sandbox_never_takes_an_analyst_slot`, `test_slow_and_unusual_results_are_stopped` |
| Exfiltration of rows | "Show the customer IDs" | Model SQL reads only aggregate marts with every cell ≥ 20 orders. Visitor SQL reads only the published 400-order sample and summary tables. No identifiers exist in either | `test_digest_and_schema_are_enforced` |
| Marts from another data release | A rebuilt file from a different Olist download | `load_marts` refuses unless `archive_sha256` equals the pinned snapshot and the content digest verifies | `test_marts_from_another_release_are_not_served` |
| Markup injection in answers | `<img onerror>` in a question or shared link | Every value is escaped before rendering; CSP `default-src 'self'` without `unsafe-inline` scripts | browser suite (`test_analyst_browser.mjs`), zero CSP violations |
| Rate-limit evasion by forged headers | Extra `X-Forwarded-For` entries | Key = right-most trusted hop, salted per process | `test_forged_left_entries_never_change_the_key` (property), `tests/test_security.py` |
| Quota exhaustion | Many novel questions | Per-visitor and global daily caps, LRU cache, circuit breaker, rules-only fallback | `test_budget_exhausted_falls_back`, `test_provider_down_opens_breaker_then_rules_only` |
| Using up the site's model allowance | A script posts to `/api/generate` | None for a single visitor. 8 KiB of input and 128 output tokens for each call; on the Workers Free plan calls fail after the daily allowance, and the saved answers stay. The analyst does not use this model | `scripts/test_generation.mjs` |
| Overload | Burst of concurrent asks | Two worker slots, bounded admission queue, 503 with `Retry-After` | `test_admission_queue_waits_then_sheds` |
| Privacy leak through telemetry | Question text in logs, metrics or traces | Logs and metrics carry ids, paths and durations only; traces carry stage names and timings | `test_public_routes_and_privacy`, `test_trace_is_served_by_server_id_without_text`, `test_feedback_counts_once_per_real_answer_and_keeps_no_text` |
| Feedback spam | Ratings for answers never given | Feedback accepted once per request id this process issued, rate-limited | `test_feedback_counts_once_per_real_answer_and_keeps_no_text` |
| Unreviewed model promotion | Turning the LLM on without evidence | `on` requires a promotion record for this exact model and prompt hash that passes the declared gate; otherwise the service degrades to shadow | `test_promotion_gate`, `test_on_without_promotion_degrades_to_shadow` |

## Out of scope

- Denial of service beyond the free tier's own limits.
- The confidentiality of the public data (it is public, CC BY-NC-SA 4.0).
- Legal adequacy of the feedback notice. The owner approves its wording.

## What would change at higher stakes

Authentication and per-tenant quotas, a separate read-only database process for guarded SQL, a
persistent audit log of decisions without text, and a human review queue for LLM-routed answers.
