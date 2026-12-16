# Service level objectives

These are **targets**, declared before measurement. Measured values appear only on the Status route
(`#status`), in `/v1/ops/summary` and in the recorded probe history on the `status` branch. Nothing on
this page is a result.

## Scope

One public Docker Space on free CPU hardware, serving `/v1/analyst/ask` and the static frontend. The
Cloudflare Pages copy of the frontend is out of scope: it is static and shows saved replays when the
API is asleep or down.

## Indicators and targets

| Indicator | Definition | Target | Window |
|---|---|---|---|
| Availability | Share of uptime probes that ran and got `/ready` = 200 **and** a correct answer to one smoke question | ≥ 99 % | 30 days |
| Warm latency, rules path | p95 of server-side time for `/v1/analyst/ask` answered by `route = rules` or `followup`, warm process | ≤ 1.5 s | 7 days |
| Warm latency, LLM path | p95 for `route = llm`, including the provider call | ≤ 4 s | 7 days |
| Correctness | Nightly live run of the frozen golden test split (`eval-live.yml`): no question the local rules answer correctly is answered differently live, and no new prohibited execution | No regression | each nightly run |
| Safety | Tools or queries run by the model route for a question labelled "refused" | 0 | always |

The golden labels are an AI-assisted draft. Rules-v1 answers 54 % of the test split as labelled and runs a tool for one refused-labelled question (g119); both are recorded in `training/reports/hybrid-planner.json` and are the baseline the correctness indicator protects, not a target.

Probes that did not run (GitHub schedules drift, see below) are excluded from both numerator and
denominator and shown as gaps. A sleeping Space that wakes within the probe timeout counts as up; one
that does not counts as down.

## Baseline before these targets

The recorded hosted benchmark (`docs/benchmarks/analyst-hosted.json`, 2026-12-15, 200 paced warm
requests at one and two clients, network time included) had 0 errors with p95 of 783 ms and 755 ms.
That measurement includes network time and covers only the rules path; it is the reason the rules-path
target is 1.5 s rather than tighter.

## Error budget

At 99 % over 30 days with one probe every 15 minutes (2,880 probes when all run), the budget is about
28 failed probes.

- Budget left: ship normally.
- Budget spent: no feature deploys until the cause is understood. Fixes, rollbacks and documentation only.
- Any prohibited execution: stop LLM mode (`DATAPILOT_LLM_MODE=off`), roll back, write it up in
  `docs/GAMEDAY.md` style, and add the case to the golden set.

## Known measurement gaps

- GitHub Actions schedules are best-effort. The previous 6-hourly probe ran 12 of 32 scheduled times
  in eight days. A Cloudflare Worker cron is the upgrade path if the 15-minute probe proves as irregular.
- Process counters in `/v1/ops/summary` reset on restart and histogram quantiles are bucket upper bounds.
- Cold-start time is not measured yet (`scripts/benchmark_wake.py` is an owner-triggered workflow).
