# DataPilot architecture

A delivery analyst answers questions about a frozen historical study. The same browser interface supports a saved demo, a running FastAPI service and a single-user workbench. The [walkthrough](WALKTHROUGH.md) follows one question from the UI to the underlying data.

## Where the code runs

```mermaid
flowchart LR
    Archive[Historical Olist archive] --> Build[Offline Python studies]
    Build --> Files[Versioned public JSON]
    Files --> Web[Browser UI]
    Files --> API[Public FastAPI app]
    Web --> Slider[Local review simulator]
    Web --> Replay[Saved examples and evaluations]
    Web -->|Ask live| API
    API --> Analyst[LangGraph analyst]
    API --> Predict[Logistic and ridge inference]
    Analyst --> Tables[In-memory DuckDB]
    Analyst --> Index[99 evidence passages]
    Models[Pinned ONNX assets] --> Index
    Web -.->|Optional Research generation| Worker[Pages Worker]
```

| Surface | Execution and data boundary |
|---|---|
| [Browser](../frontend/analyst.js) | The slider ranks a 400-order sample locally. Saved examples are explicitly labeled. A live request goes to the same-origin API or the configured HTTPS origin. A failed request leaves the replay choice to the visitor. |
| [Public app](../src/datapilot/analyst/api.py) | The Docker target serves approved static assets, the analyst and versioned prediction endpoints. Prediction CSV batches use a fixed schema. Workspace upload, arbitrary SQL and training routes stay outside this app. |
| [Local workbench](../src/datapilot/api.py) | Loopback-only, single-user exploration with CSV profiling, training, forecasting, segmentation and local document retrieval. Workspace data frames live in memory. Documents and SQLite experiment metadata use local storage. |

## One analyst request

```mermaid
flowchart TD
    Ask["POST /v1/analyst/ask"] --> Gate[Rate limit, admission queue, worker slot]
    Gate --> Block{Blocklist category?}
    Block -->|yes| Reply[Compose response]
    Block -->|no| Rules[rules-v1 plan]
    Rules -->|tools| Check[Validate plan]
    Rules -->|refuse or clarify| Follow{Follow-up of previous plan?}
    Follow -->|yes| Check
    Follow -->|no| Model{Model stage on, in scope, budget left?}
    Model -->|no| Reply
    Model -->|tools action| Check
    Model -->|sql action| Guard[sql_guard: one SELECT on aggregate marts]
    Model -->|invalid, refuse, clarify| Reply
    Check --> Run[Execute up to four tools]
    Guard --> SQL[Run guarded query, 2 s, 200 rows]
    Run --> Reply
    SQL --> Reply
    Reply --> Output[Status, decision, answer, table or chart, citations, trace, timings]
```

- **Decision.** Every response carries `decision {stage, code}`: `blocklist`, `rules`, `followup`, `llm`, `plan_validation`, `sql_guard`, `budget` or `retrieval_threshold`. The UI shows it, so a refusal says which guard stopped it. The security boundary is the typed plan and the fixed or guarded SQL, not the blocklist ([threat model](THREAT_MODEL.md)).
- **Model stage.** Off by default. In `shadow` mode the proposal is computed off the request path and only agreement is counted. In `on` mode it needs a [promotion record](PLANNER_MODEL.md#hybrid-planner-rules-first-guarded-model-second-v07). Model text never reaches the answer: the answer sentence is templated from the executed result ([ADR 1](adr/0001-rules-first-hybrid-planner.md), [ADR 2](adr/0002-aggregate-marts-and-guarded-sql.md)).
- **Planning.** [LangGraph](../src/datapilot/analyst/engine.py) routes a strict [plan](../src/datapilot/analyst/planner.py) through four stages. `rules-v1` decides the permitted actions. A conflicting or malformed alternative is replaced once with the rule plan. The optional [training experiment](../scripts/train_planner.py) has no authority over live execution.
- **Analytics.** Six [tools](../src/datapilot/analyst/tools.py) cover cohort summaries, model comparisons, review queues, metrics, model cards and evidence. Startup verifies file hashes, feature order, cutoff and source archive. DuckDB loads versioned tables with external access disabled. Code chooses the statements and binds parameters. Original sample order breaks ranking ties.
- **Retrieval.** The [index](../src/datapilot/analyst/retrieval.py) adds five study excerpts to the original 94 passages. With pinned weights, the selected method fuses BM25 and E5 rankings, reranks ten candidates with a cross-encoder and applies a development-selected threshold. Accepted results quote the leading passage and cite up to three. Without a configured model directory the service identifies itself as BM25. Invalid configured assets fail startup.
- **Capacity.** Each process runs two concurrent analyst jobs with a 30-second deadline. Up to four more wait for at most five seconds; beyond that the service returns 503. A timeout returns 504 and a running job retains its slot until completion. Process-local limits offer no distributed quota or tenant isolation.

## Which numbers can be compared?

The [delivery study](../frontend/olist-snapshot.json) uses 96,470 eligible deliveries. The chronological split yields 75,128 training rows, 2,048 pending labels excluded from fitting and 19,294 holdout rows. Preprocessing fits training data only. The original delivery promise may have changed, and the cohort excludes cancellations.

The [browser sample](../frontend/olist-training-sample.json) supports separate 1,600-row model fits in a Web Worker. The [queue](../frontend/review-queue.js) uses the **full-study logistic export** on 400 sampled holdout rows. API parity tests cover those same rows. The score is uncalibrated. Queue hits describe historical outcomes and cannot measure delays prevented by intervention.

Forecasts count all order statuses in a different window. The [review audit](REVIEW_STUDY.md) uses Portuguese text and rating proxies. The [browser retrieval study](RETRIEVAL_STUDY.md) and [optional generation experiment](GENERATION_STUDY.md) retain their original 94-passage corpus. Citation formatting cannot establish factual accuracy. AI-assisted relevance labels still need independent review.

## Operational evidence

The [HTTP benchmark](benchmarks/analyst-http.json) ran Uvicorn and its client in one process on an arm64 Mac with predownloaded models. Startup to readiness took 2.556 seconds. Peak process RSS was 1,271 MiB. The test raised the rate limit to 600 requests per minute and repeated five prompts.

| Concurrent requests | Warm requests | p50 | p95 | Recorded errors |
|---|---:|---:|---:|---:|
| 1 | 100 | 1.887 ms | 235.155 ms | 0 |
| 2 | 100 | 3.589 ms | 399.386 ms | 0 |

These measurements exclude remote network, build and wake time. The [serving API](SERVING.md) exposes liveness, readiness and Prometheus metrics. Prediction logging is disabled in the public image. The [release process](DEPLOYMENT.md) verifies file digests and checks the expected release ID, prediction, queue, evidence and refusal.

[System design](SYSTEM_DESIGN.md) covers requirements, failure modes and what changes at more traffic; the [runbook](RUNBOOK.md) covers incidents.

The [public Space benchmark](benchmarks/analyst-hosted.json) repeated the same five prompts over HTTPS on a warm CPU Basic instance. It checked the release identity before each series and recorded client timings including network travel.

| Clients | Warm requests | p50 | p95 | Recorded errors |
|---|---:|---:|---:|---:|
| 1 | 100 | 180.635 ms | 783.431 ms | 0 |
| 2 | 100 | 180.240 ms | 754.904 ms | 0 |

Each series contained 80 answers and 20 refusals. The client checked the decision and citations for answers, an empty trace and facts for refusals, and exact hit counts for the 40-order queue. The slight difference in p95 between runs does not establish a benefit from concurrency. The test deliberately paced requests below the public rate limit.
