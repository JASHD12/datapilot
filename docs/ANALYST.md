# Delivery analyst · model and evaluation card

**Decision.** A reviewer can inspect a fixed number of orders. Which ranking would have surfaced the most late deliveries in a historical sample? A second question is whether a quoted passage actually supports an operational claim. DataPilot keeps the two kinds of evidence separate.

[Walkthrough](WALKTHROUGH.md) · [Architecture](ARCHITECTURE.md) · [Evaluation JSON](../frontend/analyst-evaluation.json) · [Replay examples](../frontend/analyst-replays.json) · [Training study](PLANNER_MODEL.md)

## What the public API does

The public application combines FastAPI, a four-node LangGraph, a strict Pydantic plan, in-memory DuckDB tables and a read-only evidence index. It accepts a question up to 512 characters. The browser caps input at 500. The default planner is deterministic. A local experimental GGUF planner is available only with a measured development manifest and verified weights. The public release ships the rule planner. From v0.7 an optional hosted model may answer questions the rules refuse ([hybrid planner](PLANNER_MODEL.md#hybrid-planner-rules-first-guarded-model-second-v07)); it is off until a declared gate passes. Model-written SQL then runs only after static validation (`sql_guard`: one `SELECT`, allow-listed aggregate tables, bounded rows and time). Model text never enters the final answer as generated prose.

| Request | Response |
|---|---|
| `POST /v1/analyst/ask` | `{"question":"What happens if we review 40 orders?","language":"en"}` returns the decision, aggregate facts, citations, fixed SQL with parameters, tool results, elapsed time, version and request ID. |
| `GET /v1/analyst/examples` | Supported live examples including a deliberate refusal. The browser also ships labeled, saved replays. |
| `GET /v1/analyst/version` | Active planner, retrieval method, corpus size, schema version, tool and time limits. |
| `GET /v1/evaluations/latest` | Recorded regression results and diagnostic metrics. This endpoint does not rerun benchmarks. |
| `GET /ready` and `GET /metrics` | Deployment identity and readiness, then HTTP timings, prediction counts and analyst outcomes. |

`answered`, `refused` and `clarify` are successful decisions. Invalid request bodies get 422. Oversized bodies get 413. Rate limits get 429. Service failure or saturation gets 503, and a deadline breach gets 504. Two workers accept one request each. After timeout, a still-running worker keeps its slot until it exits. No queue of abandoned work accumulates. Request telemetry excludes question bodies. The public container disables prediction logging. The zero cost estimate covers metered inference only. It excludes hosting, hardware and subscription costs.

## Tools and data boundaries

| Tool | Source and behavior |
|---|---|
| `get_dataset_summary` | Original orders, delivered cohort, pending labels, train and test sizes. |
| `compare_delivery_models` | Full classification holdout. Integer outcomes are reconstructed from saved metrics and checked against accuracy. |
| `simulate_review_queue` | Score four inputs for each of 400 rows. Compare logistic rank, shortest promise, highest freight and uniform sampling in a fixed queue. |
| `query_delivery_metrics` | Select one fixed aggregation for the full holdout, regression errors, rating groups or published all-status volume history. |
| `get_model_card` | Verified classifier features, cutoff, train size, limitations and label availability. |
| `search_evidence` | Search the 99 approved passages and return exact text and source IDs when the top score clears the chosen threshold. |

The graph validates at most four unique actions and allows one deterministic repair. Unknown actions, changed numeric limits or plans that disagree with the rule gate cannot expand authority. The optional local GGUF model must agree with the baseline for its proposal to run. The hosted hybrid stage is separate: it is consulted only after the rules refuse or clarify. This conservative policy limits the trained model's impact and keeps raw model quality separate from executed actions. User text never supplies a table name, a SQL operator or code. The service has no arbitrary SQL endpoint, customer lookup, upload or write tool; the only model-written SQL is the guarded mart query above, and the marts hold no identifiers or cells under 20 orders. The independent single-user workbench still supports local uploads.

English is the main interface language. The planner also recognizes selected Portuguese and German forms, and the late-order answer is localized when those language tags are supplied. Evidence is quoted in its original language. Hindi is an external retrieval benchmark, with no general Hindi chat claim.

## What changes at a fixed review capacity?

The [full study](BENCHMARKS.md) starts with 99,441 orders. There are 96,470 eligible deliveries. The split removes 2,048 pending labels from 77,176 training candidates, leaving 75,128 training orders and 19,294 later test orders. Of those test orders, 674 arrived after the promised calendar date.

| Classifier | Flagged | Late found | False alarms | Late missed |
|---|---:|---:|---:|---:|
| Majority baseline | 0 | 0 | 0 | 674 |
| Balanced logistic | 11,775 | 587 | 11,188 | 87 |
| Random forest | 6,313 | 170 | 6,143 | 504 |

The balanced classifier achieved 87.09% recall at 4.99% precision. Reviewing 61% of all test orders would impose a large workload. The classification score is uncalibrated. For duration, the median's 4.888 days MAE beat both the forest at 5.026 days and ridge at 5.094 days.

The [browser sample](../frontend/olist-training-sample.json) contains evenly spaced rows within the original time partitions. Only the 400 test rows with 11 late labels enter the simulator. The ranker uses the **full training export**, independently of any browser retraining. Equal values retain original row order. Precision is undefined at zero capacity. Random expectation equals capacity times 11 divided by 400.

| Inspected | Logistic hits | Shortest promise hits | Highest freight hits | Random expected |
|---:|---:|---:|---:|---:|
| 20 | 0 | 2 | 0 | 0.55 |
| 40 | 1 | 6 | 1 | 1.10 |
| 80 | 2 | 7 | 1 | 2.20 |
| 400 | 11 | 11 | 11 | 11.00 |

**At 40 reviews, the shortest promise rule found six late orders. Logistic ranking found one.** With only 11 positive rows, a single additional hit moves recall by 9.09 percentage points. The sample lacks per-row dates and identifiers. It cannot evaluate daily staffing or whether an intervention prevents a delay. A deployment decision would require untouched time periods and an intervention study.

## Retrieval experiment

The [v2 report](../frontend/analyst-retrieval.json) preserves the [original English and Portuguese study](RETRIEVAL_STUDY.md). Five passages from versioned limitations and data definitions extend the 94 original passages to 99. Added passages may be relevant even when the original judgments omit them.

1. Score Unicode tokens with BM25. Encode queries and passages separately using [multilingual E5 small](https://huggingface.co/intfloat/multilingual-e5-small).
2. Combine the two rank lists by reciprocal-rank fusion with offset 60, keeping up to 20 candidates per list. The [multilingual MiniLM cross-encoder](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1) scores the top ten fused pairs. Return three.
3. Choose each threshold by balanced answerability accuracy on 16 development questions. Prefer the larger threshold for ties. Select the method by development hits minus twice false acceptances, breaking ties on MRR@3 and then the declared method order. Reranking produced nine accepted hits and zero false acceptances on development.
4. Report 24 held-out questions, including 14 answerable questions and ten outside the corpus. Metrics evaluate existing, AI-assisted relevance labels. A hit means at least one judged-relevant passage was in the top three and the query was accepted.

| Method | Recall@3 | MRR@3 | nDCG@3 | Coverage | Accepted hits / 14 | False accepts / 10 | Local p95 across 40 |
|---|---:|---:|---:|---:|---:|---:|---:|
| BM25 | .401 | .500 | .451 | 41.7% | 6 | 3 | 0.02 ms |
| E5 | .536 | .571 | .544 | 45.8% | 6 | 1 | 2.63 ms |
| Fusion | .472 | .500 | .484 | 62.5% | 7 | 6 | 2.48 ms |
| Rerank | .615 | .631 | .631 | 37.5% | 8 | 1 | 261.93 ms |

The experiment peaked at 1,657 MiB RSS, including the separate external study. These timings describe one local run. Additional reranking cost bought two more accepted hits than E5 at the same unsupported acceptance count. Eight accepted hits still leave six answerable questions unresolved.

### Failure analysis

- The English replacement-approval question passed the retrieval threshold. A complaint about an item cannot establish how the seller resolved the complaint. The public planner refuses this question before retrieval.
- The Portuguese license question retrieved relevant text but scored below the development threshold. Lowering the threshold on the test result would invalidate the comparison. The threshold stays frozen.
- Both languages missed some delivery complaints. Short, repetitive excerpts and original relevance judgments limit the measurement. The next evaluation should introduce fresh paraphrases and independently sourced evidence.
- The retrospective route diagnostic combines the current rule routes and stored test rankings. Seven answerable questions have an accepted relevant top-three result, and six have a relevant first quote. The planner also refused a valid methodological question about causality. All ten unsupported questions were declined. These prompts were visible during routing development. This diagnostic is separate from the frozen retrieval comparison.

### External check

[Google DeepMind XQuAD](https://github.com/google-deepmind/xquad/tree/7d30520c717524000f0d9d2f9c10a069acd9d285) provides 1,190 aligned question IDs and 240 paragraphs in each of English, German and Hindi. Each language searches its own 240 paragraphs. The expected item is the question's parent paragraph. No question from this corpus tunes a threshold. The 3,570 evaluations share translations. There are no negative cases.

| Language | E5 Recall@3, all 1,190 | BM25, matched 60 | E5, matched 60 | Fusion, matched 60 | Rerank, matched 60 |
|---|---:|---:|---:|---:|---:|
| English | .988 | .983 | .983 | 1.000 | 1.000 |
| German | .979 | .917 | .983 | .967 | .983 |
| Hindi | .972 | .950 | 1.000 | 1.000 | 1.000 |

The subset uses the first 60 aligned question IDs ordered by the SHA-256 of each ID. Compare the four methods on that subset. Full-corpus scores are available for the three cheaper methods. High scores against a small pool of encyclopedia paragraphs do not establish accuracy on Olist or open-domain chat.

## Reproduce the results

Use the Python 3.12 environment in the [README](../README.md). These commands download public artifacts only into ignored storage. The weights and XQuAD files are verified by hash. No inference provider key is needed.

```bash
python scripts/benchmark_analyst_retrieval.py --xquad
DATAPILOT_RETRIEVAL_DIR=artifacts python scripts/evaluate_analyst.py
python scripts/evaluate_analyst.py --check
python scripts/benchmark_analyst_http.py
```

The [automated suite](../scripts/evaluate_analyst.py) covers every integer capacity, 35 fact questions, 100 unsupported prompts in five contexts and ten invalid capacities. Review the [recorded outputs](../frontend/analyst-evaluation.json), [local HTTP timings](benchmarks/analyst-http.json) and [public Space timings](benchmarks/analyst-hosted.json). The suite keeps human review null. A passing fixture says nothing about a question outside its distribution. The original hosted [generation study](GENERATION_STUDY.md) remains a separate experiment.
