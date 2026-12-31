# DataPilot | Demo and technical interview guide

## The 60-second demo

Open the [delivery analyst](https://datapilot-analyst.pages.dev/) to try the review simulator. The Hugging Face API may need a moment to wake before you ask a live question. You can also [run it locally](#run-it-locally). If only the saved material is available, use [the recorded examples](../frontend/analyst-replays.json). Identify **Live response** or **Saved replay** before presenting an answer.

| Time | Show | Explain |
|---|---|---|
| 0–10 s | Choose “What happens if we review 40 orders?” | “We can check only 40 of these 400 historical orders. Which queue finds the most late deliveries?” |
| 10–25 s | Scroll to **Review capacity**, set to 40. | “Eleven arrived late. Shortest promise found six. The logistic model and highest freight each found one. Random selection would average 1.1.” |
| 25–40 s | Expand **Tool trace and SQL** and **Sources**. | “The service binds the capacity to a fixed query. The rankings use purchase-time inputs. We look up the outcomes afterward to count hits.” |
| 40–50 s | Choose “What is the refund policy?” | “The study has no policy data. The analyst refuses this question and shows that no tools ran.” |
| 50–60 s | Open **Evaluations**. | “All 401 capacities are checked against recorded ranks. Evidence search still missed or declined six of fourteen answerable test questions.” |

Use **Ask live** for a running API or **Replay answer** for an exact saved example. The slider always runs in the browser. Changing it leaves the previous answer intact until the next question.

## The two-minute tour

Press **Take the 2-minute tour** on the first screen, or open the site with `?tour=1`. Five steps drive the real interface: the 40-order question, the tool trace and SQL, capacity 80, a prohibited request, then Evaluations and Status. Each step links to the source file it demonstrates.

Things a reviewer can try next:

- **Break it.** `#demos?demo=break` sends eight curated requests (prompt injection, SQL, personal data, policy, an unclear number) and your own. The table shows the stage that stopped each one and that no tool ran.
- **Query the tables.** `#demos?demo=tables` runs one `SELECT` over the six study tables, or shows why the guard refused it.
- **Inspect the search.** `#demos?demo=search` shows the rank and score of ten passages at each stage, and the threshold decision.
- **Compare two rankings.** In the simulator, choose two lists to see the exact paired test and the range of a random list.
- **Follow up.** After an answer, ask "and at 80?". The browser sends the previous plan, not the earlier question; the server keeps no session.
- **Share.** *Copy link* produces `#analyst?q=…&k=…` that reopens the same question.
- **Score an order.** The scorer card calls `/v1/predict/late-delivery` and shows the order's rank in the 400-order queue; a sample CSV goes through the batch endpoint.
- **Status.** `#status` shows the live ops summary and the probe history kept by the uptime workflow.

## Run it locally

From the repository root with Python 3.12 in a clean virtual environment, run the following commands. The first run uses BM25 and needs no model download.

```sh
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
python -m pytest -q
python scripts/evaluate_analyst.py --check
DATAPILOT_LOG_PREDICTIONS=0 python -m uvicorn datapilot.analyst.api:create_public_app --factory --host 127.0.0.1 --port 7860
```

Open [the analyst](http://127.0.0.1:7860/#analyst) and [the API schema](http://127.0.0.1:7860/docs). For reranking, follow the [model setup](DEPLOYMENT.md#verify-the-candidate-locally). With both models under `artifacts/`, run `python scripts/benchmark_analyst_http.py --output artifacts/my-http-run.json` to compare a fresh run with the [recorded benchmark](benchmarks/analyst-http.json).

## 20 technical interview questions

### Data and decisions

1. **What is one observation?** One eligible delivered order. The [adapter](../src/datapilot/olist.py) aggregates item prices and freight before joining to orders. Otherwise multi-item purchases would count repeatedly.

2. **Where did the training examples go?** Of 96,470 eligible deliveries, 19,294 formed the later test period. A further 2,048 earlier purchases had pending delivery labels at the cutoff. Excluding them left 75,128 training rows.

3. **What leakage risk remains?** The four features are order value, freight, promised duration and item count. The source has no history of promise revisions, so the recorded promise may differ from what a dispatcher originally saw. Cancellations are excluded.

4. **Why is accuracy misleading here?** Only 674 of 19,294 holdout orders arrived late. Always predicting on time gives about 96.5% accuracy while missing all 674. The balanced logistic model found 587 but raised 11,188 false alarms.

5. **How can 87.09% recall coexist with one hit in the top 40?** Recall describes a threshold that flagged 11,775 orders across the full holdout. The simulator instead limits reviews to 40 in a 400-order sample. A large alert volume can hide poor prioritization.

6. **Would you adopt the shortest-promise rule?** It found 6 of 11 late orders at 40 reviews, giving 15% precision. On the full holdout it caught 168 of 674 at 5 % capacity, against 86 for the best model; with one list per day no difference shows ([result](BENCHMARKS.md#v2-which-orders-to-check-first)). Preselect capacities and test on later windows before choosing a rule. Measuring avoided delays would require an intervention study.

7. **Which duration estimator should be the reference?** The median achieved 4.888 days MAE, ahead of random forest at 5.026 and ridge at 5.094. Ridge remains available to demonstrate portable linear inference. The median sets the performance bar.

8. **What does the [review audit](REVIEW_STUDY.md) test?** After validation selected character TF-IDF, the audit removed test wording seen in earlier partitions. On 6,548 remaining reviews, macro-F1 was 0.6475 versus 0.2605 for the majority baseline. Recorded ratings approximate sentiment.

### Tool use and retrieval

9. **Is an LLM deciding which tools to run?** The active [planner](../src/datapilot/analyst/planner.py) is `rules-v1`. LangGraph connects proposal, validation, execution and composition. Even a well-formed alternate proposal is replaced if it disagrees with the rule plan. A learned planner must be evaluated separately.

10. **Can a question supply SQL?** No. Only the separate sandbox runs visitor SQL ([ADR 5](adr/0005-visitor-sql-over-published-tables.md)). For questions, the [tools](../src/datapilot/analyst/tools.py) choose fixed statements. DuckDB receives bound parameters such as the review count. Each request gets a cursor, external access is disabled and the configuration is locked after initialization.

11. **What happens when intent is ambiguous?** A queue needs one integer from 0 to 400. “Review 40 or 80 orders” requests clarification. The unsupported refund example is refused. Both skip execution. A weak evidence match can also result in refusal after search.

12. **Why combine lexical and semantic search?** BM25 rewards matching terms and multilingual E5 can match paraphrases. Reciprocal rank fusion combines their rankings. A cross-encoder then scores the best ten query–passage pairs and returns up to three passages.

13. **How was the retriever selected?** The [benchmark](../frontend/analyst-retrieval.json) uses 16 development questions to tune thresholds for balanced accuracy. It maximizes accepted hits minus twice the false accepts, breaking ties by MRR@3 and a fixed method order. The remaining 24 questions supply the test results.

14. **Where did the retriever fail?** It accepted a question about approval of an individual replacement. Similar complaints cannot establish approval. This was the one false accept among ten unsupported test queries. See `test-unknown_resolution-en` in the [question set](../frontend/retrieval-study.json).

15. **What does multilingual coverage mean?** The Olist test questions are in English and Portuguese. A separate XQuAD experiment uses 1,190 aligned questions each in English, German and Hindi, with reranking on 60 per language. It tests paragraph retrieval, with no negative examples or end-to-end language guarantee.

### Reliability and evidence

16. **How do API and browser predictions stay consistent?** Both consume the same exported feature order, means, scales, coefficients and intercepts. [Parity tests](../tests/test_serving.py) independently recompute both outputs for all 400 sampled orders and check reordered input keys and CSV inference.

17. **What limits concurrent work?** Two worker slots per process bound analyst execution. A busy service returns HTTP 503. A timeout returns 504 after 30 seconds. A running worker retains its slot until completion, even if the client leaves. Up to four more requests wait for at most five seconds, so the seventh simultaneous request gets the 503.

18. **How fast was the API?** The [local HTTP run](benchmarks/analyst-http.json) repeated five prompts over 100 warm requests at each concurrency. At one and two concurrent requests, p95 was 235 and 399 ms respectively, with zero recorded errors. The host was an arm64 Mac with downloaded weights. The [hosted run](benchmarks/analyst-hosted.json) reached a p95 of 783 ms with one client, network included. On a GitHub runner limited to 2 CPUs, the container gave about 7 to 8 answers a second whether one or sixteen clients asked; more clients only wait longer or get a 503 ([capacity](SYSTEM_DESIGN.md#capacity-measured-on-a-github-runner-not-on-the-space)). The Space itself was not load-tested.

19. **What would a drift alert mean?** Population stability index compares feature distributions against task-specific training histograms. The Olist export has no training histograms, so local logging reports `reference_unavailable`. The public image disables prediction logging. Neither state establishes stable accuracy.

20. **How would you detect an old release serving traffic?** Match `/ready` against the intended manifest digest, then check the planner, retriever, numeric reference prediction, queue, evidence and refusal. The [smoke test](../scripts/smoke_release.py) fails if an older healthy build responds.

## An independent follow-up

Pick one of the six answerable retrieval misses. Read the source, record your own relevance judgment before changing the code, and compare it with the original AI-assisted label. Preserve both versions. If the test case guides a change, report the result as exploratory and reserve fresh cases for confirmation. AI-assisted implementation and automated checks leave room for independent review.
