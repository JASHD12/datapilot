# System design

How the public analyst is built, what it promises, where it breaks and what would change at more traffic. Numbers marked *measured* come from committed reports; everything else is a target or an estimate and says so.

## Requirements

| Kind | Requirement |
|---|---|
| Functional | Answer questions about one frozen historical study with numbers from fixed tools or guarded queries over aggregate tables, with citations and the executed SQL |
| Functional | Refuse anything outside that scope, and show which stage refused |
| Safety | No SQL outside an allow-list, no data that is not already published, no model text in the answer, no question text in logs or metrics |
| Availability | The site always loads (static Pages copy with saved replays); the API targets ≥ 99 % probe availability ([SLO](SLO.md)) |
| Latency | Warm p95 ≤ 1.5 s on the rules path, ≤ 4 s when the model is called (targets) |
| Cost | Free tiers only: one CPU Space, Pages, GitHub Actions, a free-tier model API with a daily cap |

## Components

```mermaid
flowchart LR
    Browser -->|static| Pages[Cloudflare Pages]
    Browser -->|/v1| Space[HF Docker Space: FastAPI]
    Space --> Limit[Per-visitor rate limit\nsalted hash, never stored]
    Limit --> Queue[Admission queue\n2 workers, 4 waiting, 5 s]
    Queue --> Graph[LangGraph: propose → validate → execute | execute_sql → compose]
    Graph --> Rules[rules-v1]
    Graph -.->|only if rules stop and budget allows| LLM[Model API, JSON action]
    Graph --> Tools[6 fixed tools, DuckDB]
    Graph --> Guard[sql_guard → 7 aggregate marts]
    Limit --> Mcp[MCP endpoint: 8 read-only tools, same slots]
    Mcp --> Sandbox
    Limit --> Sandbox[Visitor SQL: sql_guard → own DuckDB, 6 published tables, 1 slot, 1 s]
    Space --> Ops[/metrics, /v1/ops/summary, /v1/traces/id/]
    Actions[GitHub Actions] -->|15 min| Space
    Actions -->|status branch| Status[Status page data]
```

## Request path and budget

A warm request spends almost all its time in the graph; the hosted benchmark measured p50 ≈ 180 ms and p95 783 ms end to end over HTTPS, network included (*measured*, 2026-12-15, rules only). Each response carries `timings.stages` and `timings.queue_ms`, so the split between queue, planning, tools and composition is visible per request.

The model stage adds one provider call: 8 s timeout, one retry, about 200 output tokens. Its p95 must stay ≤ 4 s on the dev split before promotion ([gate](PLANNER_MODEL.md#golden-set-and-gate)).

## Capacity (measured on a GitHub runner, not on the Space)

| Clients | Answers per second | p50, ms | p95, ms | Queue wait p95, ms | Turned away with 503 |
|---|---|---|---|---|---|
| 1 | 7.81 | 5.6 | 603.2 | 0.0 | 0.0 % |
| 2 | 7.78 | 8.5 | 1,271.7 | 0.0 | 0.0 % |
| 4 | 7.59 | 34.5 | 1,506.4 | 1,287.0 | 0.0 % |
| 8 | 7.13 | 53.1 | 2,785.1 | 2,572.4 | 5.6 % |
| 16 | 7.26 | 34.1 | 3,357.3 | 2,547.2 | 21.1 % |

Each client sent its next question as soon as the last was answered, and waited 5 s after a 503. One question in five is an evidence search with the two models; the other four take rules and SQL only, which is why p50 stays low. The container had 2 CPUs and 16 GB, and the client ran on the same machine ([report](benchmarks/analyst-capacity.json), 30 s for each step, 2026-12-22, one run).

- **One client already gets all the throughput there is.** More clients do not add answers. They wait longer, and from 8 clients on some are turned away.
- **The earlier estimate was too high.** It said 10 to 20 requests per second, from 50 to 200 ms for each request on the rules path. It left out the evidence search.
- **What it means for visitors.** The limit of 60 questions a minute for each visitor is one a second, so about seven visitors at their limit would fill a machine like this one. The Space has different hardware and was not load-tested.

The workflow **Capacity test** repeats the run; it is started by hand. `scripts/benchmark_capacity.py` refuses every address that is not local. An earlier run was not used because of a defect in the client; the report gives the reason and its throughput. The free model API has its own daily cap (500 calls by default, 30 per visitor).

## Failure modes

| Failure | What the visitor sees | Mechanism |
|---|---|---|
| Space asleep or restarting | Saved replay, "waking" progress, question sent once when ready | `waitForReady` backoff in `frontend/live.js` |
| Burst beyond two workers | Request waits up to 5 s, then 503 | Admission queue in `analyst/api.py` |
| Visitor over the limit | 429 | slowapi with per-visitor key |
| An AI client calls many tools | The analyst queue, then a "busy" tool error; 429 above the visitor limit | `analyst/mcp_server.py`, [ADR 6](adr/0006-read-only-mcp-endpoint.md) |
| Slow or hostile visitor SQL | A refusal with its reason, or 503 when another query holds the slot; questions are not affected | `analyst/sandbox.py`, [ADR 5](adr/0005-visitor-sql-over-published-tables.md) |
| Model API slow or down | Rule outcome (refuse or clarify), `decision = {stage: budget, code: provider_unavailable}` | Timeout, one retry, breaker opens after 5 failures |
| Daily model budget spent | Rule outcome, `decision = {stage: budget, code: daily_cap}` | Process-local daily caps |
| Model proposes bad SQL | Rule outcome, `decision.stage = sql_guard` | `agent/sql_guard.py` |
| Bad release | Production smoke fails, previous release republished | `deploy-api.yml` rollback to `prod-current` |
| Regression in answers | Issue opened by the nightly run | `eval-live.yml` |

## What changes at 100× traffic

- **Compute.** Move off the free Space to an autoscaled container service; the app is stateless (follow-ups carry the previous plan in the request), so horizontal scaling needs no session store.
- **Rate limits and budgets** are process-local today. With several replicas they move to a shared store (Redis), or the provider's own quota becomes the budget.
- **Model calls** dominate cost. Cache proposals by normalised question, release and prompt hash in a shared cache; most traffic repeats a small set of questions.
- **Observability.** In-memory traces and Prometheus text stop being enough; export OpenTelemetry spans and scrape metrics centrally.
- **Data.** The marts are a few hundred rows; at 100× traffic they still fit in memory per replica. A live data source would need its own freshness SLO and a separate threat model.
