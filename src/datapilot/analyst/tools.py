"""Read-only, versioned analytical tables over the same shipped study as the UI."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from ..agent.sql_guard import SqlRejected, guard_sql
from ..public_demo import PUBLIC_FEATURES, predict_exported
from .marts import load_marts
from .planner import Plan
from .retrieval import EvidenceIndex, corpus, fingerprint

ASSETS = {
    "olist-snapshot.json": "6b62f74e1ecd71be6d1e5dd7a58f9c34a0132a7f0856df2d3167752a91e597cf",
    "olist-training-sample.json": "e401c0daa1e037bd6006f8bfda6eaa7bd724094ddb267f6d928f590fe3106488",
    "retrieval-study.json": "dfe1357ef747befad4c7a01cb25825ebd82654e75046643b7c8c7301b3620e0a",
    "review-study.json": "2b1a9ccbb37a16e4b8e8f2cca646bec28b4d7348a33fafd47e43ed1aaaf1d818",
}
NAMES = {
    "summary": "get_dataset_summary",
    "compare": "compare_delivery_models",
    "queue": "simulate_review_queue",
    "metrics": "query_delivery_metrics",
    "search": "search_evidence",
    "card": "get_model_card",
}
QUEUE_SQL = """SELECT count(*) AS sample_size, sum(late) AS positives,
    count(*) FILTER (WHERE model_rank <= ?) AS capacity,
    sum(late) FILTER (WHERE model_rank <= ?) AS model_hits,
    sum(late) FILTER (WHERE promise_rank <= ?) AS promise_hits,
    sum(late) FILTER (WHERE freight_rank <= ?) AS freight_hits
    FROM queue_v1"""
METRIC_SQL = {
    "orders": "SELECT test_orders, late_orders, test_orders-late_orders AS on_time FROM cohort_v1 WHERE cohort = ?",
    "duration": "SELECT name, mae FROM scores_v1 WHERE task = ? ORDER BY mae, name",
    "reviews": "SELECT rating_group, reviews FROM reviews_v1 WHERE reviews > ? ORDER BY rating_group",
}
SUMMARY_SQL = "SELECT raw_orders, eligible_orders, trained, purged, test_orders FROM cohort_v1 WHERE cohort = ?"
COMPARE_SQL = "SELECT name, CAST(flagged AS INTEGER) AS flagged, CAST(hits AS INTEGER) AS hits, CAST(missed AS INTEGER) AS missed, CAST(false_alarms AS INTEGER) AS false_alarms, recall, precision, roc_auc FROM scores_v1 WHERE task = ? ORDER BY name"
VOLUME_SQL = "SELECT min(day) AS first_day, max(day) AS last_day, sum(orders) AS total FROM volume_v1 WHERE orders >= ?"


def scores(snapshot: dict) -> list[dict]:
    n = snapshot["browser_models"]["classification"]["test_rows"]
    models = snapshot["results"]["classification"]["models"]
    majority = next(row for row in models if row["name"] == "Majority baseline")
    late = round(n * (1 - majority["metrics"]["accuracy"]))
    rows = []
    for model in models:
        m = model["metrics"]
        hits = round(late * m["recall"])
        flagged = round(hits / m["precision"]) if m["precision"] else 0
        if abs(m["accuracy"] - (hits + n - late - (flagged - hits)) / n) > 1e-10:
            raise ValueError("Classification counts inconsistent with stored metrics")
        rows.append(
            dict(
                task="classification",
                name=model["name"],
                flagged=flagged,
                hits=hits,
                missed=late - hits,
                false_alarms=flagged - hits,
                **m,
            )
        )
    rows.extend(
        dict(task="regression", name=m["name"], **m["metrics"]) for m in snapshot["results"]["regression"]["models"]
    )
    return rows


class Study:
    def __init__(self, frontend: Path, directory: Path | None = None):
        for name, digest in ASSETS.items():
            if hashlib.sha256((frontend / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Unverified public data: {name}")
        snapshot = json.loads((frontend / "olist-snapshot.json").read_text())
        self.model = snapshot["browser_models"]["classification"]
        self.ridge = snapshot["browser_models"]["regression"]
        source = snapshot["source"]
        sample = json.loads((frontend / "olist-training-sample.json").read_text())
        task = sample["tasks"]["classification"]
        if (
            sample["source"]["archive_sha256"] != source["archive_sha256"]
            or sample["source"]["cutoff"] != self.model["cutoff"]
            or task["features"] != self.model["features"]
            or task["features"] != PUBLIC_FEATURES
        ):
            raise ValueError("Sample and model do not describe the same experiment")
        model_rows = scores(snapshot)
        self.db = duckdb.connect(config={"threads": 1, "enable_external_access": "false", "memory_limit": "64MB"})

        def table(name: str, rows: list[dict]) -> None:
            self.db.register("batch", pd.DataFrame(rows))
            self.db.execute(f"CREATE TABLE {name} AS SELECT * FROM batch")
            self.db.unregister("batch")

        table("scores_v1", model_rows)
        table(
            "cohort_v1",
            [
                dict(
                    cohort="delivered",
                    raw_orders=source["raw_order_rows"],
                    eligible_orders=source["eligible_orders"],
                    trained=self.model["train_rows"],
                    purged=self.model["split"]["purged_pending_labels"],
                    test_orders=self.model["test_rows"],
                    late_orders=model_rows[0]["hits"] + model_rows[0]["missed"],
                )
            ],
        )
        table(
            "reviews_v1",
            [dict(rating_group=k, reviews=v) for k, v in snapshot["review_analysis"]["class_counts"].items()],
        )
        table("volume_v1", [dict(day=r["date"], orders=r["count"]) for r in snapshot["results"]["forecast"]["history"]])
        rows = []
        for i, (x, y) in enumerate(zip(task["test"]["x"], task["test"]["y"], strict=True)):
            values = dict(zip(PUBLIC_FEATURES, x, strict=True))
            rows.append(
                dict(
                    idx=i,
                    late=int(y),
                    score=predict_exported(self.model, values),
                    promise=values["promised_days"],
                    freight=values["freight_value"],
                )
            )
        table("sample_v1", rows)
        self.db.execute("""CREATE TABLE queue_v1 AS SELECT late,
            row_number() OVER (ORDER BY score DESC, idx) AS model_rank,
            row_number() OVER (ORDER BY promise, idx) AS promise_rank,
            row_number() OVER (ORDER BY freight DESC, idx) AS freight_rank FROM sample_v1""")
        self.marts = load_marts(frontend, source["archive_sha256"])
        for name, mart in self.marts.tables.items():
            frame = pd.DataFrame(mart["rows"], columns=list(mart["columns"]))
            for column, meta in mart["columns"].items():
                if meta["type"] == "date":
                    frame[column] = pd.to_datetime(frame[column]).dt.date
            table(name, frame.to_dict("records"))
        self.db.execute("SET lock_configuration = true")
        report = json.loads((frontend / "analyst-retrieval.json").read_text())
        passages = corpus(frontend)
        if fingerprint(passages) != report["corpus_sha256"]:
            raise ValueError("Outdated retrieval index")
        self.index = EvidenceIndex(passages, directory)
        self.method = report["selected"] if directory else "bm25"
        self.threshold = report["methods"][self.method]["threshold"]

    def query(self, sql: str, params: list[Any]) -> list[dict]:
        # A separate cursor (connection) per request avoids sharing mutable result state.
        with self.db.cursor() as con:
            result = con.execute(sql, params)
            columns = [c[0] for c in result.description]
            return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]

    def frames(self, names: Iterable[str]) -> dict[str, pd.DataFrame]:
        with self.db.cursor() as con:
            return {name: con.execute(f"SELECT * FROM {name}").df() for name in names}

    def guarded_query(self, sql: str, timeout: float = 2.0, max_rows: int = 200) -> dict:
        """Run model-written SQL only after static validation, on mart tables only."""
        if not self.marts.available:
            raise SqlRejected("No verified aggregate tables are available.")
        guarded = guard_sql(sql, self.marts.names, max_rows, max_tables=3, require_table=True)
        started = time.perf_counter()
        with self.db.cursor() as con:
            timer = threading.Timer(timeout, con.interrupt)
            timer.start()
            try:
                result = con.execute(guarded.sql)
                columns = [c[0] for c in result.description]
                rows = [dict(zip(columns, row, strict=True)) for row in result.fetchall()]
            except duckdb.InterruptException as exc:
                raise SqlRejected(f"Query exceeded the {timeout:g}s limit.") from exc
            except duckdb.Error as exc:
                raise SqlRejected("Query failed: " + str(exc).splitlines()[0][:200]) from exc
            finally:
                timer.cancel()
        try:
            rows = json.loads(json.dumps(rows, default=str, allow_nan=False))
        except ValueError as exc:  # for example 1/0, which DuckDB returns as infinity
            raise SqlRejected("The result contains a value that is not a finite number.") from exc
        elapsed = round((time.perf_counter() - started) * 1000, 3)
        chart = chart_spec(columns, rows)
        citations = [
            dict(
                id="mart:" + name,
                title="Aggregate table " + name,
                text=self.marts.tables[name]["description"],
                source="analyst-marts.json · archive " + str(self.marts.provenance.get("archive_sha256", ""))[:12],
            )
            for name in guarded.tables
        ]
        n = len(rows)
        answer = (
            f"The validated query returned {n} row{'s' if n != 1 else ''} from {', '.join(guarded.tables)}"
            + (" (truncated)." if n >= guarded.limit else ".")
            + " Counts are historical aggregates; cells under 20 orders are merged."
        )
        trace = {
            "name": "query_aggregate_marts",
            "arguments": {"tables": list(guarded.tables), "limit": guarded.limit},
            "sql": guarded.sql,
            "parameters": [],
            "result": {"columns": columns, "rows": rows[:50], "row_count": n, "elapsed_ms": elapsed},
        }
        facts = [dict(label="Rows", value=n, unit="rows", source="analyst-marts.json")]
        return dict(answer=answer, facts=facts, citations=citations, trace=trace, table={"columns": columns, "rows": rows}, chart=chart)

    def execute(self, intent: str, plan: Plan, question: str, language: str = "en") -> dict:
        facts: list[dict] = []
        citations: list[dict] = []
        arguments: dict[str, Any] = {}
        sql = ""
        params: list[Any] = []
        source = "olist-snapshot.json"
        result: Any

        def add(label: str, value: Any, unit: str = "") -> None:
            facts.append(dict(label=label, value=value, unit=unit, source=source))

        if intent == "queue":
            k = plan.capacity
            if k is None:
                raise ValueError("Queue capacity missing")
            arguments = {"capacity": k}
            sql, params = QUEUE_SQL, [k] * 4
            row = self.query(sql, params)[0]
            result = {key: value or 0 for key, value in row.items()}
            n, late = result["sample_size"], result["positives"]
            result.update(
                random_expected=k * late / n,
                model_precision=result["model_hits"] / k if k else None,
                model_recall=result["model_hits"] / late if late else None,
                model_missed=late - result["model_hits"],
            )
            source = "olist-training-sample.json + olist-snapshot.json"
            add("Reviewed", k, "orders")
            for key, label in (
                ("model_hits", "Logistic"),
                ("promise_hits", "Shortest promise"),
                ("freight_hits", "Highest freight"),
                ("model_missed", "Missed by logistic"),
            ):
                add(label, result[key], "late orders")
            add("Random expectation", result["random_expected"], "late orders")
            answer = (
                f"Reviewing {k} of {n} sampled orders finds {result['model_hits']} of {late} late deliveries with the logistic ranking, "
                f"{result['promise_hits']} with shortest promise and {result['freight_hits']} with highest freight. "
                f"Random selection averages {result['random_expected']:.2f}. This historical sample does not measure daily capacity or prevented delays."
            )
        elif intent == "summary":
            sql, params = SUMMARY_SQL, ["delivered"]
            result = self.query(sql, params)[0]
            for key, value in result.items():
                add(key.replace("_", " ").capitalize(), value, "orders")
            answer = (
                f"Of {result['raw_orders']:,} historical orders, {result['eligible_orders']:,} delivered orders qualified. "
                f"The time split retained {result['trained']:,} for training and {result['test_orders']:,} for testing. "
                f"{result['purged']:,} pending labels were excluded from training."
            )
        elif intent == "compare":
            sql, params = COMPARE_SQL, ["classification"]
            result = self.query(sql, params)
            logistic = next(r for r in result if r["name"] == "Logistic regression")
            for r in result:
                add(r["name"], r["hits"], "late orders found")
            add("Logistic false alarms", logistic["false_alarms"], "orders")
            answer = (
                f"Logistic regression caught {logistic['hits']} late orders and missed {logistic['missed']}. "
                f"It flagged {logistic['flagged']:,} orders, including {logistic['false_alarms']:,} false alarms "
                f"({logistic['precision']:.2%} precision, {logistic['recall']:.2%} recall). "
                "The majority classifier missed every delay. Compare the workload before choosing a cutoff."
            )
        elif intent == "metrics":
            metric = plan.metric or "orders"
            arguments = {"metric": metric}
            sql = VOLUME_SQL if metric == "volume" else METRIC_SQL[metric]
            params = [{"orders": "delivered", "duration": "regression", "reviews": 0, "volume": 0}[metric]]
            result = self.query(sql, params)
            if metric == "orders":
                row = result[0]
                add("Late", row["late_orders"], "orders")
                add("Full holdout", row["test_orders"], "orders")
                rate = row["late_orders"] / row["test_orders"]
                add("Late rate", round(rate * 100, 4), "%")
                if language == "pt":
                    answer = f"No conjunto de teste histórico, {row['late_orders']} de {row['test_orders']} pedidos chegaram com atraso ({rate:.2%})."
                elif language == "de":
                    answer = f"Im historischen Testsatz wurden {row['late_orders']} von {row['test_orders']} Bestellungen verspätet geliefert ({rate:.2%})."
                else:
                    answer = f"{row['late_orders']:,} of {row['test_orders']:,} orders in the full historical holdout arrived after the promised calendar date ({rate:.2%})."
            elif metric == "volume":
                row = result[0]
                add("All-status orders", row["total"], "orders")
                answer = f"The published history records {row['total']:,} orders across all statuses from {row['first_day']} to {row['last_day']}. This is a separate series from the delivered-only holdout."
            elif metric == "duration":
                for r in result:
                    add(r["name"], round(r["mae"], 4), "days MAE")
                answer = f"The {result[0]['name'].lower()} had the lowest mean absolute error at {result[0]['mae']:.3f} days on the historical holdout."
            else:
                for r in result:
                    add(r["rating_group"].capitalize(), r["reviews"], "reviews")
                answer = f"The study grouped {sum(r['reviews'] for r in result):,} reviews with usable text by rating. Ratings are a proxy for sentiment."
        elif intent == "card":
            result = {k: self.model[k] for k in ("name", "features", "train_rows", "cutoff", "limitations", "split")}
            add("Training rows", result["train_rows"], "orders")
            add("Label cutoff", result["cutoff"])
            answer = "The balanced logistic model uses order value, freight, promised days and item count. Its score is uncalibrated. The delivered-only cohort excludes canceled orders, and the original promise may have changed."
            citations = [
                dict(
                    id="classification-limitations",
                    title="Classification limitations",
                    text=" ".join(result["limitations"]),
                    source=source,
                )
            ]
        elif intent == "search":
            ids, score = self.index.rank(question, self.method)
            arguments = {"method": self.method, "top_k": 3}
            result = {"score": score, "threshold": self.threshold, "accepted": score >= self.threshold}
            if result["accepted"]:
                citations = [{k: self.index.passages[i][k] for k in ("id", "title", "text", "source")} for i in ids]
                answer = (
                    "The closest matching passage reads “"
                    + citations[0]["text"]
                    + "” Other matches are provided for context. Excerpts may be incomplete."
                )
            else:
                answer = ""
        else:
            raise ValueError("Unexpected action")
        if not citations and sql:
            citations = [
                dict(
                    id=intent + "-v1",
                    title="Verified aggregate from " + NAMES[intent],
                    text=json.dumps(result, ensure_ascii=False, allow_nan=False),
                    source=source,
                )
            ]
        trace = {"name": NAMES[intent], "arguments": arguments, "sql": sql, "parameters": params, "result": result}
        return dict(answer=answer, facts=facts, citations=citations, trace=trace)


def chart_spec(columns: list[str], rows: list[dict]) -> dict | None:
    """Pick a bar or line chart when the result has one label column and one numeric column."""
    if len(rows) < 2 or len(columns) < 2:
        return None
    numeric = [c for c in columns if all(isinstance(r[c], (int, float)) and not isinstance(r[c], bool) for r in rows)]
    labels = [c for c in columns if c not in numeric]
    if not numeric or not labels:
        return None
    x, y = labels[0], numeric[-1]
    temporal = any(word in x for word in ("month", "date", "day", "week"))
    return {"type": "line" if temporal else "bar", "x": x, "y": y}
