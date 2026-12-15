# DataPilot | Portfolio and CV notes

**Delivery operations analyst** · Python, FastAPI, DuckDB, LangGraph, scikit-learn, ONNX Runtime, JavaScript

[Repository](https://github.com/JASHD12/datapilot) · [One-minute demo](WALKTHROUGH.md#the-60-second-demo) · [Architecture](ARCHITECTURE.md) · [Recorded checks](../frontend/analyst-evaluation.json)

> Which orders deserve a manual review when only 40 can be checked? On a 400-order historical sample, sorting by shortest promised duration found six of the eleven late deliveries. The logistic model found one. DataPilot lets a reviewer change the capacity, inspect the SQL and see where a simpler rule wins.

## Choose a focus for the application

Use one or two of the following project descriptions. Add a personal contribution only for work you performed, understand and can reproduce. AI tools assisted implementation, documentation and the initial relevance labels.

- **Software engineering** · A FastAPI analyst validates typed plans, runs fixed DuckDB queries and returns traceable results. Across 100 warm [local HTTP requests at concurrency two](benchmarks/analyst-http.json), p95 latency was 399 ms with zero recorded errors.
- **Applied AI** · A [99-passage retrieval study](../frontend/analyst-retrieval.json) compares BM25, multilingual E5, rank fusion and cross-encoder reranking. On the English and Portuguese test set, the selected method accepted 8 of 14 answerable questions with relevant evidence in the top three and rejected 9 of 10 unsupported questions.
- **Machine learning and data science** · A [chronological study](../frontend/olist-snapshot.json) of 96,470 eligible deliveries excluded 2,048 pending training labels. On 19,294 later orders, balanced logistic regression achieved 87.09% recall at 4.99% precision, motivating a fixed-capacity comparison.
- **NLP** · A [Portuguese review audit](REVIEW_STUDY.md) compared word and character TF-IDF with validation-based selection. On 6,548 later reviews with previously unseen normalized wording, character TF-IDF with logistic regression achieved 0.6475 macro-F1 against a 0.2605 majority baseline.

## Keep the claims precise

These are historical studies and automated checks. The analyst uses a rule-based planner and extracts evidence. The [training experiment](../scripts/train_planner.py) and [generation study](GENERATION_STUDY.md) are separate. The project makes no claim of independent human validation, hosted performance, prevented delays or financial savings. Verify the current deployment before sharing a live-service link.
