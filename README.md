# DataPilot · Delivery operations analyst

**You can check 5% of new orders before they run late. Which ones do you pick?**

On 19,294 later orders from the Olist marketplace, 674 of them late, a simple rule beat every model. Checking the 965 orders with the **shortest delivery promise caught 168 late ones** (95% interval 147 to 192). The best of three new models, with 23 inputs, caught 86; the public four-input model caught 42 (30 to 55); a random pick would find about 34. The metric, the models and the decision rule were [fixed before scoring](docs/EXPERIMENT_PROTOCOL.md).

**The limit:** with a separate list of 6 orders for each day, the rule caught 51 and the best model 48, so no difference shows. [Full result](docs/BENCHMARKS.md#v2-which-orders-to-check-first).

**On a second dataset the answer flips.** With 1.1 million courier pickups in China (LaDe-P), the models beat the deadline rule clearly:

| Late jobs caught when 5% can be checked | Olist, 674 late | LaDe-P, 22,242 late |
|---|---:|---:|
| Simple rule: deadline first | **168** | 1,744 |
| Gradient boosting, all inputs | 57 | **8,871** |
| Gradient boosting, without history | 53 | 2,163 |
| Random (expected) | 34 | 1,111 |

What differs is the history: on LaDe-P the courier's open jobs and past late pickups carry most of the gain. So test the simple rule first, on your own data. [Rules set before scoring](docs/EXPERIMENT_PROTOCOL_LADE.md) · [result and limits](docs/BENCHMARKS.md#lade-p-does-the-simple-rule-hold-elsewhere).

In the demo you can review 40 of 400 orders yourself. In that sample the shortest promises caught **6 of 11 late orders**. Ranking by logistic regression caught **1**. Change the review limit and inspect the DuckDB query behind each count.

[**Try the delivery analyst →**](https://datapilot-analyst.pages.dev/#analyst) · [Guided tour](https://datapilot-analyst.pages.dev/?tour=1) · [Evaluations](https://datapilot-analyst.pages.dev/#evaluations) · [API docs](https://jash700-datapilot-api.hf.space/docs)

[![DataPilot shows the result, its limit and four paths by field; the ML card is open](docs/images/analyst-desktop.png)](https://datapilot-analyst.pages.dev/)

[Mobile view](docs/images/queue-mobile.png) · [Recorded answers](frontend/analyst-replays.json) · [One-minute walkthrough](docs/WALKTHROUGH.md#the-60-second-demo)

The Cloudflare Pages demo opens with the result, four role paths and recorded examples. Live questions go to the Hugging Face API. If it is warming up, choose a saved example and check the **Saved replay** or **Live response** label above the answer. [Open the Hugging Face app](https://jash700-datapilot-api.hf.space/) · [API status](https://datapilot-analyst.pages.dev/#status)

## New in 0.10

- **Call it from your code.** Each answer offers the same request as curl, Python and JavaScript, and the [API docs](https://jash700-datapilot-api.hf.space/docs) describe every field of the response.
- **Connect an AI client.** [`/mcp`](docs/adr/0006-read-only-mcp-endpoint.md) offers eight read-only tools over the Model Context Protocol, with the same limits as the API. [See one real exchange](https://datapilot-analyst.pages.dev/#demos?demo=connect).
- **[Read the planners' errors](https://datapilot-analyst.pages.dev/#demos?demo=planner).** All 300 test questions with the expected plan and what the rules and the fine-tuned model chose. Only the rules were right on 112, only the fine-tuned model on 27.
- **[A model with and without evidence](https://datapilot-analyst.pages.dev/#demos?demo=model).** Saved answers of one language model, with the automatic citation checks. When the model is connected to the site, you can ask your own question. No person has reviewed the answers.

## Live demos

The site has a page of [live demos](https://datapilot-analyst.pages.dev/#demos). Nothing runs until you press a button, and each demo links its code, its test and its report.

- **[Try to break it](https://datapilot-analyst.pages.dev/#demos?demo=break).** Send eight hostile or unclear requests and your own. The table shows which stage stopped each one and that no tool ran, next to one request that wrongly gets an answer.
- **[Query the tables](https://datapilot-analyst.pages.dev/#demos?demo=tables).** Write one `SELECT` over the six study tables. [`sql_guard`](src/datapilot/agent/sql_guard.py) accepts or refuses it and gives the reason ([design](docs/adr/0005-visitor-sql-over-published-tables.md)).
- **[Inspect the search](https://datapilot-analyst.pages.dev/#demos?demo=search).** Follow ten passages through keyword, embedding, fused and reranked order, up to the threshold decision. A miss and a wrong acceptance are among the examples.
- **Uncertainty in the simulator.** All three rankings appear next to the exact 95 % range of a random list, with an exact paired test between two of them.
- **Closest supported questions.** When the rules stop a question, the API can offer up to three it supports. In one declared test the right tool was among them for 7 of 8 stopped questions ([protocol](docs/PLANNER_MODEL.md#closest-supported-questions-after-a-stop-2026-12-21)).

The [status page](https://datapilot-analyst.pages.dev/#status) recomputes published numbers in your browser and shows the nightly evaluation, the last API deploys and the probe history. Probes are scheduled every 15 minutes, but GitHub runs far fewer (6 of 96 in the 24 hours before 2026-12-21 19:32 UTC). Deploys run smoke tests and roll back on failure; the staging step is built but [skipped until a staging Space exists](docs/TASKS.md#owner-items).

Earlier releases are in the [changelog](CHANGELOG.md).

## Try it in a minute

1. Choose **“What happens if we review 40 orders?”** and click **Ask live**. Expand **Tool trace and SQL** to inspect the query, bound parameters and counts.
2. Move **Review capacity** from 40 to 80. The shortest-promise queue finds just one more late order for 40 additional reviews. The slider recalculates in the browser.
3. Ask **“What is the refund policy?”** The analyst refuses the request. Open the trace to check that no tool ran.

## Why did a model with 87% recall find only one?

At a fixed threshold, the model flagged 11,775 of 19,294 orders in the [chronological holdout](docs/BENCHMARKS.md). It caught 587 of 674 late deliveries and raised 11,188 false alarms. That gives **87.09% recall at 4.99% precision**.

The [queue comparison](docs/ANALYST.md#what-changes-at-a-fixed-review-capacity) takes 400 evenly spaced orders from that holdout and allows just 40 reviews. Random selection would find 1.1 late orders on average. With only 11 late orders in the sample, it cannot rank the methods on its own; the [full holdout](docs/BENCHMARKS.md#v2-which-orders-to-check-first) does. Neither can establish how many delays a review would prevent.

## How it works

- **From question to query.** [FastAPI](src/datapilot/analyst/api.py) accepts a question. A [LangGraph workflow](src/datapilot/analyst/engine.py) validates a typed plan and runs up to four of six [tools](src/datapilot/analyst/tools.py). Fixed, parameterized DuckDB queries return the counts.
- **From question to evidence.** [Search](src/datapilot/analyst/retrieval.py) combines BM25 and multilingual E5 rankings across 99 passages. A cross-encoder reranks ten candidates. If the best match clears the threshold, the analyst quotes it and names the source.
- **From training to serving.** The chronological split of 96,470 deliveries left 75,128 training rows after excluding 2,048 pending labels. The API and browser use the same exported logistic and ridge models. [Parity tests](tests/test_serving.py) check both predictions on all 400 sampled orders.

- **When the rules say no.** A [hybrid planner](docs/PLANNER_MODEL.md#hybrid-planner-rules-first-guarded-model-second-v07) can ask a hosted model for one JSON action: a typed plan, or one `SELECT` that [`sql_guard`](src/datapilot/agent/sql_guard.py) accepts over seven aggregate tables. It is off until a gate declared before scoring passes; every response says which stage decided it.

[Architecture diagrams](docs/ARCHITECTURE.md) · [Serving and monitoring](docs/SERVING.md) · [Deployment and rollback](docs/DEPLOYMENT.md) · [System design](docs/SYSTEM_DESIGN.md) · [Runbook](docs/RUNBOOK.md) · [Security](SECURITY.md)

## Measured results

| Experiment | Finding |
|---|---|
| [Planner fine-tuning](docs/PLANNER_MODEL.md) | After LoRA training on 1,500 synthetic examples, Qwen2.5-0.5B-Instruct matched 185 of 300 expected test plans. Rules matched 270, so the public service keeps the rule planner. |
| [English and Portuguese retrieval](docs/ANALYST.md#retrieval-experiment) | Reranking accepted 8 of 14 answerable questions with relevant evidence in the top three. It rejected 9 of 10 unsupported questions. |
| [External multilingual retrieval](frontend/analyst-retrieval.json) | E5 Recall@3 was 98.8% in English, 97.9% in German and 97.2% in Hindi on 1,190 aligned XQuAD questions per language. This separate test had no unsupported questions. |
| [Portuguese review classification](docs/REVIEW_STUDY.md) | On 6,548 reviews with previously unseen normalized wording, character TF-IDF and logistic regression scored 0.6475 macro-F1 against a 0.2605 majority baseline. Ratings served as sentiment proxies. |
| [Hybrid planner golden set](training/reports/hybrid-planner.json) | On 167 new questions, the unchanged rules answered 56.7% correctly on the dev split (67) and 54.0% on test (100). Refusal recall was 95.8% and 80.6%. One test question that should be refused ran a tool, a known gap in the recorded rules baseline. No hosted model has been recorded, so the model stage stays off. Labels are AI-assisted and pending review. |
| [Capacity test](docs/SYSTEM_DESIGN.md#capacity-measured-on-a-github-runner-not-on-the-space) | On a GitHub runner limited to 2 CPUs, the container gave 7.81 answers a second to one client and 7.26 to sixteen. At sixteen, 21.1% of requests were turned away with a 503. |
| [Hosted API](docs/benchmarks/analyst-hosted.json) | Five prompts repeated across 200 paced, warm HTTPS requests produced zero recorded errors. End-to-end p95 was 783 ms with one client and 755 ms with two. |

[Automated checks](frontend/analyst-evaluation.json) cover every capacity from 0 to 400, historical metrics, refusals and requests for clarification. The retrieval and golden-set labels are AI-assisted. After a restart the Space answered again in a median of 11.2 s (maximum 17.2 s; 3 trials on 2026-12-18, [report](docs/benchmarks/analyst-wake.json)); waking from sleep after inactivity was not measured. Human-rated answer quality, the hybrid planner with a hosted model and the capacity of the public Space remain unmeasured.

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

With the virtual environment active and Node 22 installed, run the Python and browser suites, validate the saved studies and verify the planner reports.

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
