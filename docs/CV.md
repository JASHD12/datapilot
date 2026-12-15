# DataPilot | Portfolio and CV notes

**Delivery operations analyst** · Python, FastAPI, DuckDB, LangGraph, scikit-learn, ONNX Runtime, JavaScript

[Live analyst](https://jash700-datapilot-api.hf.space/) · [Repository](https://github.com/JASHD12/datapilot) · [One-minute demo](WALKTHROUGH.md#the-60-second-demo) · [Architecture](ARCHITECTURE.md) · [Recorded checks](../frontend/analyst-evaluation.json)

> Which orders deserve a manual review when only 40 can be checked? On a 400-order historical sample, sorting by shortest promised duration found six of the eleven late deliveries. The logistic model found one. DataPilot lets a reviewer change the capacity, inspect the SQL and see where a simpler rule wins.

## Choose a focus for the application

Use one or two of the following project descriptions. Add a personal contribution only for work you performed, understand and can reproduce. AI tools assisted implementation, documentation and the initial relevance labels.

- **Software engineering** · A FastAPI analyst validates typed plans, runs fixed DuckDB queries and returns traceable results. In a [200-request check of the public CPU deployment](benchmarks/analyst-hosted.json), all responses passed automated checks. Warm p95 latency including network time was 783 ms with one client and 755 ms with two.
- **Applied AI** · A [99-passage retrieval study](../frontend/analyst-retrieval.json) compares BM25, multilingual E5, rank fusion and cross-encoder reranking. On the English and Portuguese test set, the selected method accepted 8 of 14 answerable questions with relevant evidence in the top three and rejected 9 of 10 unsupported questions.
- **Machine learning and data science** · A [chronological study](../frontend/olist-snapshot.json) of 96,470 eligible deliveries excluded 2,048 pending training labels. On 19,294 later orders, balanced logistic regression achieved 87.09% recall at 4.99% precision, motivating a fixed-capacity comparison.
- **NLP** · A [Portuguese review audit](REVIEW_STUDY.md) compared word and character TF-IDF with validation-based selection. On 6,548 later reviews with previously unseen normalized wording, character TF-IDF with logistic regression achieved 0.6475 macro-F1 against a 0.2605 majority baseline.

## Keep the claims precise

These are historical studies and automated checks. The analyst uses a rule-based planner and extracts evidence. The [training experiment](../scripts/train_planner.py) and [generation study](GENERATION_STUDY.md) are separate. The hosted measurements cover a brief warm run with five repeated prompts. They cannot establish sustained availability, cold-start time or traffic capacity. The project makes no claim of independent human validation, prevented delays or financial savings.
