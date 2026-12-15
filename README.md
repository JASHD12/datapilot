# DataPilot · Delivery operations analyst

[**Open the live analyst**](https://jash700-datapilot-api.hf.space/) · [Evaluation dashboard](https://jash700-datapilot-api.hf.space/#evaluations) · [API docs](https://jash700-datapilot-api.hf.space/docs)

[![CI](https://github.com/JASHD12/datapilot/actions/workflows/ci.yml/badge.svg)](https://github.com/JASHD12/datapilot/actions/workflows/ci.yml) · [Walkthrough](docs/WALKTHROUGH.md) · [Architecture](docs/ARCHITECTURE.md) · [Evaluation](docs/ANALYST.md) · [Planner training](docs/PLANNER_MODEL.md) · [Deployment](docs/DEPLOYMENT.md)

**If a team can review only 40 orders, which 40 should it choose?** In a historical sample of 400 Olist orders, reviewing the shortest delivery promises surfaced **6 of 11** late deliveries. Ranking by the trained logistic model surfaced **1 of 11**. DataPilot lets you change the capacity, check the calculation and compare it with the full historical holdout.

![Local DataPilot session showing one late order found by the logistic ranking and six by shortest promise at capacity 40](docs/images/analyst-desktop.png)

[Mobile queue view](docs/images/queue-mobile.png) · [Recorded answers](frontend/analyst-replays.json) · [Hugging Face Space](https://huggingface.co/spaces/Jash700/datapilot-api) · [Raw evaluation](frontend/analyst-evaluation.json)

The live app runs on Hugging Face CPU Basic and can take time to wake after inactivity. The screenshot shows a local session. The interface labels live responses and saved replays separately.

## What to try

| Ask | Inspect |
|---|---|
| What happens if we review 40 orders? | Change the slider to 20 or 80. Check hits, missed orders and the uniform random expectation. |
| Compare the delivery models. | The full chronological holdout contains 19,294 orders. Logistic regression caught 587 of 674 late deliveries and generated 11,188 false alarms. |
| Which public data source and redistribution license does this workspace use? | Inspect the top passage and its source. Compare BM25, multilingual E5, rank fusion and reranking in Evaluations. |
| What is the refund policy? | Verify the refusal and empty tool trace. The historical data contains no authority for a refund policy. |

The full study covers 96,470 eligible deliveries. The queue is a separate, evenly spaced sample of the holdout. These comparisons cannot establish prevented delays, current performance or financial impact.

## Run locally

Use Python 3.12 from a repository checkout. The first setup uses the checked-in study, a deterministic planner and BM25. No API key, account or model download is needed for this path.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m uvicorn datapilot.analyst.api:create_public_app --factory --host 127.0.0.1 --port 8000
```

Open [the analyst](http://127.0.0.1:8000), [evaluation viewer](http://127.0.0.1:8000/#evaluations) or [API documentation](http://127.0.0.1:8000/docs). For the measured multilingual search, stop the first server and run the following in the same environment. The two ONNX models and tokenizers are downloaded once and verified by SHA-256.

```bash
python -m pip install -r requirements-semantic.lock
python scripts/benchmark_analyst_retrieval.py --download-models-only
DATAPILOT_RETRIEVAL_DIR=artifacts python -m uvicorn datapilot.analyst.api:create_public_app --factory --host 127.0.0.1 --port 8000
```

```bash
curl -sS http://127.0.0.1:8000/v1/analyst/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What happens if we review 40 orders?"}'
```

The [public image](Dockerfile) runs as a non-root user on port 7860 with prediction logging off. `docker compose up --build datapilot` exposes it locally on port 8000. For the single-user CSV and document workbench, run `datapilot serve` instead. Keep that application on loopback. Its uploads and optional provider integrations are isolated from the public analyst.

## What the experiments found

| Study | Measured result | Decision |
|---|---|---|
| [Order-time models](docs/BENCHMARKS.md) | 87.09% logistic recall at 4.99% precision. The median baseline produced lower duration error than both learned regressors. | Show false alarms and fixed-capacity results alongside model scores. |
| [Evidence retrieval](docs/ANALYST.md) | Reranking accepted 8 of 14 answerable questions with relevant evidence in the top three and rejected 9 of 10 unsupported questions. | Serve the development-selected retriever with a score threshold. Keep six misses visible. |
| [External retrieval](frontend/analyst-retrieval.json) | E5 Recall@3 was 98.8%, 97.9% and 97.2% on English, German and Hindi XQuAD. Each language had the same 1,190 aligned questions and 240 candidate paragraphs. | Treat this as a separate domain with no negative examples. |
| [Qwen planner](docs/PLANNER_MODEL.md) | A LoRA adapter trained on 1,500 synthetic examples matched 185 of 300 expected test plans. Rules matched 270. | Keep the rules in the public service. The experimental model proposes structured plans only. |
| [Portuguese review study](docs/REVIEW_STUDY.md) | On 6,548 reviews with unseen normalized wording, character TF-IDF and logistic regression achieved 0.6475 macro-F1 against a 0.2605 majority baseline. | Report performance on novel wording and call the task rating-group prediction. |
| [Local serving](docs/benchmarks/analyst-http.json) | 200 local HTTP requests, zero errors. Warm p95 was 235 ms with one client and 399 ms with two. | Measure process startup and memory separately from response time. |
| [Live Space](docs/benchmarks/analyst-hosted.json) | 200 paced, warm HTTPS requests with zero errors. Client p95 was 783 ms with one client and 755 ms with two. | Five repeated prompts include network time. Cold starts and sustained capacity remain unmeasured. |

The [original retrieval study](docs/RETRIEVAL_STUDY.md) and [hosted generation experiment](docs/GENERATION_STUDY.md) remain available. Retrieval relevance labels are AI-assisted. Automated checks measure routing, numerical correctness, quoted text and refusal behavior. They do not establish human-rated answer correctness.

## Verify and reproduce

With the development dependencies installed, use Node 22 and npm for the browser checks. The standard verification runs offline after dependencies are installed. Rebuilding the external benchmark needs downloads.

```bash
npm ci
make check
python scripts/benchmark_analyst_retrieval.py --xquad
DATAPILOT_RETRIEVAL_DIR=artifacts python scripts/evaluate_analyst.py
python scripts/benchmark_analyst_http.py
```

The [release guide](docs/DEPLOYMENT.md) covers allowlisted packaging, Docker smoke checks, Hugging Face Spaces, optional Cloudflare Pages integration and rollback. See [training instructions](docs/PLANNER_MODEL.md) for the isolated PyTorch and PEFT environment. The training checkpoint and raw data stay outside Git.

## Data and authorship

[Olist's Brazilian E-Commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) is distributed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). This independent educational project includes historical aggregates, numeric samples, model coefficients and bounded review excerpts. It has no connection to current orders. See the [data card](docs/DATA_CARD.md) and [attribution](frontend/DATA_LICENSE.txt).

To rebuild the Olist exports from a separately obtained archive, use a separate checkout and review the resulting fingerprints before replacing the published study.

```bash
python scripts/build_public.py --zip /path/to/brazilian-ecommerce.zip
python scripts/build_browser_sample.py --zip /path/to/brazilian-ecommerce.zip
```

Project by Jashdeep Singh. AI assistance was used for implementation, evaluation fixtures, documentation and tests. The code is [MIT licensed](LICENSE). Data and model licenses apply separately.

