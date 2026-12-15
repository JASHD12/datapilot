# Data card

The public demo uses the Olist source archive under CC BY-NC-SA 4.0. It retains 96,470 valid delivered orders for delivery-model evaluation. Forecasting separately counts all recorded statuses in the declared January 2017–21 August 2018 window, and review modeling uses 40,423 valid nonempty text reviews after earliest-answer-per-order deduplication. Dates remain historical source timestamps, not current business observations.

The public artifacts contain aggregates, bounded numeric samples, model coefficients and 126 short Portuguese review excerpts. The delivery simulator uses 400 evenly spaced holdout rows with four order-time inputs and 11 late labels. The 1,600-row training sample is separate. Neither partition includes order identifiers or row timestamps. Source customer/order/seller identifiers are omitted from public previews. The excerpt set favors repeated short phrases and excludes recognizable contact/address patterns; it is a demonstration evidence corpus rather than a representative review sample. Review groups reflect ratings 1–2, 3 and 4–5, which can disagree with wording.

The review research artifact publishes aggregate split statistics, evaluation scores, confusion matrices and duplicate-text audits. It does not publish the raw text, order IDs or individual predictions used in the deeper experiment. The semantic retrieval study reuses the bounded public evidence corpus and exports its dense representations with model provenance. Its question/relevance labels were authored with AI assistance; they are not independent human annotations. Reviewing those labels and testing a different corpus remain necessary before stronger retrieval claims.

The separate local synthetic demo contains 1,400 generated order records, seed 42. Dates span a simulated 2024–2025 period. Categories, seller identifiers, monetary amounts, distances and outcomes are invented. This fixture validates software behavior; its scores do not estimate performance on real customer data.

Synthetic order-time inputs include order value, freight, distance, item count, product category and promised days. The real public model uses only order value, freight, promised days and item count. Delivery duration, late flag and review rating are outcome fields. `outcome_available_date` records the simulated delivery time and prevents training on labels not yet available at a temporal cutoff.

For real-data experiments, use the Olist adapter when available and retain its metadata. Dataset source: [Olist Brazilian e-commerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), [publisher's announcement](https://www.kaggle.com/general/67613). Raw data and prepared CSVs are ignored by Git. Preserve the publisher's license and attribution; the code license does not override dataset terms. Olist dates are historical, and filtered delivered orders do not represent all orders or unfulfilled demand.

Uploaded files are user-supplied. The application cannot verify their origin, consent, predictive validity, or permission to redistribute. The snapshot builder never exports an uploaded workspace.



## Analyst evaluation inputs

The [v2 study](ANALYST.md) combines the original 94 passages with five source-backed descriptions. An external XQuAD experiment uses 240 contexts in each language and 1,190 aligned question IDs. The source files are downloaded into ignored storage. The report retains only revisions, checksums and metrics.

The [planner training set](PLANNER_MODEL.md) consists of generated instructions and typed targets. Its 1,500 training, 250 development and 300 test examples are grouped by paraphrase family template. No customer questions, visitor telemetry or private uploads enter training. The public reports preserve model proposals on these synthetic prompts. The original source data, derived Olist artifacts and software retain their respective licenses.
