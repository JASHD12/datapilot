# DataPilot · Delivery operations analyst

**You can review 40 of 400 orders. Which ones do you check first?**

In a historical Olist sample of 400 orders, checking the shortest delivery promises first caught **6 of 11 late orders**. Ranking by logistic regression caught **1**. DataPilot lets you change the review limit and inspect the DuckDB query behind each count. Eleven late orders are too few to rank the two methods; the same comparison on the full chronological holdout is declared and [waits for a run on the pinned archive](docs/TASKS.md#f2--lead-numbers-from-the-full-holdout).

[**Try the live analyst →**](https://jash700-datapilot-api.hf.space/#analyst) · [Two-minute tour](https://jash700-datapilot-api.hf.space/?tour=1) · [Status](https://jash700-datapilot-api.hf.space/#status) · [Explore evaluations](https://jash700-datapilot-api.hf.space/#evaluations) · [API docs](https://jash700-datapilot-api.hf.space/docs)

[![DataPilot compares the four review queues at a capacity of 40 orders](docs/images/analyst-desktop.png)](https://jash700-datapilot-api.hf.space/)

[Mobile view](docs/images/queue-mobile.png) · [Recorded answers](frontend/analyst-replays.json) · [One-minute walkthrough](docs/WALKTHROUGH.md#the-60-second-demo)

The Hugging Face Space serves the site and the API on free hardware, so it can sleep; the first visit may wait while it starts. While it wakes, the page shows saved replays and then sends your question once the API is ready. Check the **Saved replay** or **Live response** label above each answer.

A static mirror on Cloudflare Pages (`jashdeep-datapilot.pages.dev`) still serves an older release: automatic web deploys are switched off, and the mirror is due to move to a new Pages address. Until then the links here point to the Space, and the [status page](https://jash700-datapilot-api.hf.space/#status) shows the site's and the API's version side by side.

## What's on the site

| Route | What it shows |
|---|---|
| [Delivery analyst](https://jash700-datapilot-api.hf.space/#analyst) | Ask about review queues, refusals and evidence; inspect the tool trace and SQL; move the capacity slider; score one order or a CSV. A notice under the question form says whether hosted model planning is off, in shadow mode or on. |
| [Evaluations](https://jash700-datapilot-api.hf.space/#evaluations) | The analyst's automated checks, retrieval quality, response times, and the rules-versus-hybrid planner comparison on the golden set with its promotion record. |
| [Status](https://jash700-datapilot-api.hf.space/#status) | The release the API serves, request outcomes, latency quantiles, and probe history over 24 hours, 30 and 90 days, with the longest gap between probes. |
| Workbench | Explore, Models, Forecast, Segments, Reviews, Knowledge, Evidence reports and Studies: the earlier data and research views, on the same Olist sample. |
| [About this project](https://jash700-datapilot-api.hf.space/#project) | The 0.7 features, and links to the system design, runbook, service levels, design decisions and security policy. |

## New in 0.7

- **A guided start.** A [two-minute tour](https://jash700-datapilot-api.hf.space/?tour=1) drives the real interface in five steps and links each one to its source file. Answers can be shared as links.
- **Refusals that explain themselves.** Every response names the stage that decided it. The break-it panel sends eight known attacks and shows that no tool ran.
- **Follow-ups and scoring.** Ask “and at 80?” after an answer; the browser sends the previous typed plan, not the earlier text. Score one order or a 50-row CSV with the exported model.
- **A hybrid planner behind a gate.** Questions the rules cannot plan may go to a hosted model as one JSON action. It stays off until a recorded candidate passes a gate declared before scoring.
- **Operated in public.** Scheduled probes feed the [status page](https://jash700-datapilot-api.hf.space/#status). Deploys go to staging first, run smoke tests and roll back on failure. A nightly paced evaluation runs against the live API.

## Since 0.7 (unreleased)

- **Honest status figures.** The probe records the version the site serves and the version the API serves. A difference shows a notice and opens its own `version-mismatch` issue; it no longer counts as downtime. Availability means only that the API answered.
- **Gaps shown as gaps.** The probe is scheduled every 15 minutes, but GitHub runs it about once every 12 to 24 hours for this repository. The status summary adds a 24-hour window, and every window reports its longest gap between probes, so missing probes are not read as an outage.
- **Plain planner state.** The analyst page says under the question form which planner answers; today hosted model planning is off and every answer comes from the rules planner and fixed or guarded SQL.
- **Planner results on the site.** The Evaluations route shows the rules-versus-hybrid comparison on the golden set and the promotion record; `scripts/evaluate_planner_hybrid.py --check` keeps the site copy in step.
- **Checked documentation.** [`scripts/check_links.py`](scripts/check_links.py) fails CI on a placeholder or a relative link to a missing file. [`tests/test_readme_numbers.py`](tests/test_readme_numbers.py) recomputes this README's figures from the committed study and snapshot.
- **A sounder experiment design.** The [online test design](docs/EXPERIMENT_DESIGN.md) now takes the intention-to-treat late rate over all eligible orders of randomized seller-week clusters as its primary outcome. The late rate among reviewed orders moved without any prevention in a seeded simulation, so it is no longer used.
- **Dependencies.** duckdb 2, pypdf 7 and mypy 2, newer GitHub Actions; the image stays on Python 3.12 and the training pins stay as recorded for the published planner run. See the [changelog](CHANGELOG.md).

## Try it in a minute

1. Choose **“What happens if we review 40 orders?”** and click **Ask live**. Expand **Tool trace and SQL** to inspect the query, bound parameters and counts.
2. Move **Review capacity** from 40 to 80. The shortest-promise queue finds just one more late order for 40 additional reviews. The slider recalculates in the browser.
3. Ask **“What is the refund policy?”** The analyst refuses the request. Open the trace to check that no tool ran.

## Why did a model with 87% recall find only one?

At a fixed threshold, the model flagged 11,775 of 19,294 orders in the [chronological holdout](docs/BENCHMARKS.md). It caught 587 of 674 late deliveries and raised 11,188 false alarms. That gives **87.09% recall at 4.99% precision**.

The [queue comparison](docs/ANALYST.md#what-changes-at-a-fixed-review-capacity) takes 400 evenly spaced orders from that holdout and allows just 40 reviews. Random selection would find 1.1 late orders on average. With only 11 late orders in the sample, the result needs validation on later periods. It cannot establish how many delays a review would prevent.

## How it works

- **From question to query.** [FastAPI](src/datapilot/analyst/api.py) accepts a question. A [LangGraph workflow](src/datapilot/analyst/engine.py) validates a typed plan and runs up to four of six [tools](src/datapilot/analyst/tools.py). Fixed, parameterized DuckDB queries return the counts.
- **From question to evidence.** [Search](src/datapilot/analyst/retrieval.py) combines BM25 and multilingual E5 rankings across 99 passages. A cross-encoder reranks ten candidates. If the best match clears the threshold, the analyst quotes it and names the source.
- **From training to serving.** The chronological split of 96,470 deliveries left 75,128 training rows after excluding 2,048 pending labels. The API and browser use the same exported logistic and ridge models. [Parity tests](tests/test_serving.py) check both predictions on all 400 sampled orders.

- **When the rules say no.** A [hybrid planner](docs/PLANNER_MODEL.md#hybrid-planner-rules-first-guarded-model-second-v07) can ask a hosted model for one JSON action: a typed plan, or one `SELECT` that [`sql_guard`](src/datapilot/agent/sql_guard.py) accepts over seven aggregate tables. It is off until a gate declared before scoring passes; every response says which stage decided it.

[Architecture diagrams](docs/ARCHITECTURE.md) · [Serving and monitoring](docs/SERVING.md) · [Deployment and rollback](docs/DEPLOYMENT.md) · [System design](docs/SYSTEM_DESIGN.md) · [Service levels](docs/SLO.md) · [Runbook](docs/RUNBOOK.md) · [Threat model](docs/THREAT_MODEL.md) · [Design decisions](docs/adr/0001-rules-first-hybrid-planner.md) · [Security](SECURITY.md)

## Measured results

| Experiment | Finding |
|---|---|
| [Planner fine-tuning](docs/PLANNER_MODEL.md) | After LoRA training on 1,500 synthetic examples, Qwen2.5-0.5B-Instruct matched 185 of 300 expected test plans. Rules matched 270, so the public service keeps the rule planner. |
| [English and Portuguese retrieval](docs/ANALYST.md#retrieval-experiment) | Reranking accepted 8 of 14 answerable questions with relevant evidence in the top three. It rejected 9 of 10 unsupported questions. |
| [External multilingual retrieval](frontend/analyst-retrieval.json) | E5 Recall@3 was 98.8% in English, 97.9% in German and 97.2% in Hindi on 1,190 aligned XQuAD questions per language. This separate test had no unsupported questions. |
| [Portuguese review classification](docs/REVIEW_STUDY.md) | On 6,548 reviews with previously unseen normalized wording, character TF-IDF and logistic regression scored 0.6475 macro-F1 against a 0.2605 majority baseline. Ratings served as sentiment proxies. |
| [Hybrid planner golden set](training/reports/hybrid-planner.json) | On 167 new questions, the unchanged rules answered 56.7% correctly on the dev split (67) and 54.0% on test (100). Refusal recall was 95.8% and 80.6%. One test question that should be refused ran a tool, a known gap in the recorded rules baseline. No hosted model has been recorded, so the model stage stays off. Labels are AI-assisted and pending review. |
| [Hosted API](docs/benchmarks/analyst-hosted.json) | Five prompts repeated across 200 paced, warm HTTPS requests produced zero recorded errors. End-to-end p95 was 783 ms with one client and 755 ms with two. |

[Automated checks](frontend/analyst-evaluation.json) cover every capacity from 0 to 400, historical metrics, refusals and requests for clarification. The retrieval and golden-set labels are AI-assisted. After a restart the Space answered again in a median of 11.2 s (maximum 17.2 s; 3 trials on 2026-12-18, [report](docs/benchmarks/analyst-wake.json)); waking from sleep after inactivity was not measured. Human-rated answer quality, the hybrid planner with a hosted model and sustained traffic capacity remain unmeasured.

## Declared, not yet run

- **Full-holdout queue comparison.** The [v2 protocol](docs/EXPERIMENT_PROTOCOL.md) was committed before any result. Point-in-time features, aggregate marts, the training script and a weekly monitoring replay are built and ran end to end on another copy of the data; their results wait for the pinned Olist archive. The recommendation changes only if a model beats shortest promise at 5 % review capacity, and the result will be published either way.
- **`rules-v2`.** A rule planner that hands broad aggregate questions to the guarded SQL stage and refuses the known gap, checked on held-out questions its author has not seen.
- **Planner comparison.** Rules only against guarded model planning with recorded hosted models, scored on the golden test split against the declared gate.

Open work, its order and what each item waits for are in [TASKS.md](docs/TASKS.md); the decisions behind them are in [DECISIONS.md](docs/DECISIONS.md) and the [roadmap](docs/ROADMAP.md).

## Run locally

From the repository root, use Python 3.12. This setup runs the saved study with BM25 search. It requires no API key or model download.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
DATAPILOT_LOG_PREDICTIONS=0 python -m uvicorn datapilot.analyst.api:create_public_app --factory --host 127.0.0.1 --port 7860
```

Open [the local analyst](http://127.0.0.1:7860/) or send a request from another terminal.

```bash
curl -fsS http://127.0.0.1:7860/v1/analyst/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What happens if we review 40 orders?"}'
```

For the full multilingual service, stop the local server and run `docker compose up --build datapilot` on the same port. The image downloads and verifies both ONNX models. For a Python-only installation, follow the [model setup](docs/DEPLOYMENT.md#verify-the-candidate-locally). The separate `datapilot serve` command opens the single-user upload and training workbench. Keep it on loopback.

## Reproduce the checks

With the virtual environment active and Node 22 installed, run the Python and browser suites, check Markdown links, validate the saved studies and verify the planner reports. If you change a figure in this README, `make check` recomputes it from the committed data.

```bash
python -m pip install -c requirements.lock -e '.[dev]'
npm ci
make check
```

See the [retrieval and HTTP benchmark commands](docs/ANALYST.md#reproduce-the-results), [local timings](docs/benchmarks/analyst-http.json) and [planner training protocol](docs/PLANNER_MODEL.md). To regenerate the delivery study, obtain the source archive and run the following in a separate checkout. These commands overwrite the published data exports.

```bash
python scripts/build_public.py --zip /path/to/brazilian-ecommerce.zip
python scripts/build_browser_sample.py --zip /path/to/brazilian-ecommerce.zip
```

## Data and authorship

[Olist’s Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and its derived samples, aggregates and excerpts retain [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) terms. See the [data card](docs/DATA_CARD.md) and [attribution](frontend/DATA_LICENSE.txt). Pretrained models have separate licenses.

DataPilot is an independent educational project by Jashdeep Singh. The code is [MIT licensed](LICENSE). AI tools assisted with implementation, evaluation fixtures, tests and documentation.
