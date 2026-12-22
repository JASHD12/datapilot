"""List each published number with its report, JSON path and date in frontend/evidence-ledger.json.

A value is never typed in: this script reads or recomputes it, then fails when README.md or
frontend/roles.js no longer quotes it. The status page repeats the calculation in the browser
(frontend/ledger.js) from the reports that ship with the site. `--check` compares only.
"""

from __future__ import annotations

import argparse
import json
import sys
from functools import cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "frontend" / "evidence-ledger.json"
SNAPSHOT, SAMPLE = "olist-snapshot.json", "olist-training-sample.json"
RETRIEVAL, HYBRID, REVIEWS = "analyst-retrieval.json", "analyst-hybrid.json", "review-study.json"
CHECKS, WAKE = "analyst-evaluation.json", "analyst-wake.json"
HOSTED = "docs/benchmarks/analyst-hosted.json"
CAPACITY = "docs/benchmarks/analyst-capacity.json"
PERCENT = {"percent": True}
TEST_RULES = {"planner": "rules", "split": "test"}
DEV_RULES = {"planner": "rules", "split": "dev"}


def path(file: str, *steps: object) -> dict:
    """A step is a key, or a dict that picks the list row with those values."""
    return {"kind": "path", "file": file, "path": list(steps)}


def queue(policy: str, capacity: int = 40) -> dict:
    return {"kind": "queue", "file": SAMPLE, "policy": policy, "capacity": capacity}


def holdout(field: str) -> dict:
    return {"kind": "holdout", "file": SNAPSHOT, "field": field}


def rerank(field: str) -> dict:
    return {"kind": "rerank", "file": RETRIEVAL, "field": field}


# (id, what it says, how to compute it, format, date of the run, {file: phrases that quote it}).
# Reports without a date in the file carry the day they were committed.
NUMBERS: list[tuple[str, str, dict, dict, str, dict[str, list[str]]]] = [
    (
        "queue-promise",
        "Late orders found in 40 of 400 reviews, shortest promise first",
        queue("promise"),
        {},
        "2026-11-11",
        {"README.md": ["caught **{} of 11 late orders**"], "frontend/roles.js": ["'{} vs 1'"]},
    ),
    (
        "queue-model",
        "Late orders found in 40 of 400 reviews, logistic model first",
        queue("model"),
        {},
        "2026-11-11",
        {"README.md": ["Ranking by logistic regression caught **{}**"], "frontend/roles.js": ["'6 vs {}'"]},
    ),
    (
        "queue-late",
        "Late orders in the 400-order sample",
        queue("late"),
        {},
        "2026-11-11",
        {"README.md": ["With only {} late orders in the sample"]},
    ),
    (
        "holdout-flagged",
        "Holdout orders the model flags at its fixed threshold",
        holdout("flagged"),
        {},
        "2026-11-11",
        {"README.md": ["the model flagged {} of 19,294 orders"]},
    ),
    (
        "holdout-hits",
        "Late holdout orders among those flagged",
        holdout("hits"),
        {},
        "2026-11-11",
        {"README.md": ["It caught {} of 674 late deliveries"], "frontend/roles.js": ["'{} of 674'"]},
    ),
    (
        "holdout-late",
        "Late orders in the holdout",
        holdout("late"),
        {},
        "2026-11-11",
        {"README.md": ["587 of {} late deliveries"], "frontend/roles.js": ["'587 of {}'"]},
    ),
    (
        "holdout-recall",
        "Recall of the model on the holdout",
        path(SNAPSHOT, "results", "classification", "models", {"name": "Logistic regression"}, "metrics", "recall"),
        {"digits": 2, **PERCENT},
        "2026-11-11",
        {"README.md": ["**{} recall"]},
    ),
    (
        "holdout-precision",
        "Precision of the model on the holdout",
        path(SNAPSHOT, "results", "classification", "models", {"name": "Logistic regression"}, "metrics", "precision"),
        {"digits": 2, **PERCENT},
        "2026-11-11",
        {"README.md": ["recall at {} precision"], "frontend/roles.js": ["at {} precision"]},
    ),
    (
        "train-rows",
        "Training orders after the purge of unknown outcomes",
        path(SNAPSHOT, "browser_models", "classification", "train_rows"),
        {},
        "2026-11-11",
        {"README.md": ["left {} training rows"], "frontend/roles.js": ["retained {} orders"]},
    ),
    (
        "purged-rows",
        "Training orders excluded because the outcome was not known yet",
        path(SNAPSHOT, "results", "classification", "split", "purged_pending_labels"),
        {},
        "2026-11-11",
        {"README.md": ["after excluding {} pending labels"], "frontend/roles.js": ["after excluding {} pending"]},
    ),
    (
        "planner-rules",
        "Exact plans of the rules planner, of 300 synthetic questions",
        path(CHECKS, "planner_comparison", {"name": "Rules"}, "exact"),
        {},
        "2026-12-16",
        {"README.md": ["Rules matched {}"], "frontend/roles.js": ["'{} vs 185'"]},
    ),
    (
        "planner-lora",
        "Exact plans of the fine-tuned model, of the same 300",
        path(CHECKS, "planner_comparison", {"name": "LoRA"}, "exact"),
        {},
        "2026-12-16",
        {"README.md": ["matched {} of 300 expected test plans"], "frontend/roles.js": ["'270 vs {}'"]},
    ),
    (
        "rerank-accepted",
        "Answerable test questions (of 14) accepted with relevant evidence in the top three",
        rerank("accepted"),
        {},
        "2026-12-15",
        {
            "README.md": ["Reranking accepted {} of 14 answerable questions"],
            "frontend/demo-search.js": ["<strong>{} of 14</strong>"],
        },
    ),
    (
        "rerank-rejected",
        "Unsupported test questions (of 10) rejected",
        rerank("rejected"),
        {},
        "2026-12-15",
        {
            "README.md": ["It rejected {} of 10 unsupported questions"],
            "frontend/demo-search.js": ["<strong>{} of 10</strong>"],
        },
    ),
    (
        "suggestions-right-tool",
        "Stopped but answerable test questions (of 8) whose right tool is among the suggestions",
        path("analyst-suggestions.json", "methods", "e5", "test", "hits"),
        {},
        "2026-12-21",
        {"frontend/analyst-answer.js": ["among them for {} of 8 stopped questions"]},
    ),
    *(
        (
            f"xquad-{code}",
            f"E5 Recall@3 on 1,190 {language} XQuAD questions",
            path(RETRIEVAL, "xquad", "results", code, "e5", "all", "recall_at_3"),
            {"digits": 1, **PERCENT},
            "2026-12-15",
            {"README.md": [f"{{}} in {language}"]},
        )
        for code, language in (("en", "English"), ("de", "German"), ("hi", "Hindi"))
    ),
    (
        "review-f1",
        "Macro-F1 of the review classifier on 6,548 reviews with new wording",
        path(REVIEWS, "evaluations", "novel_text_test", "metrics", "macro_f1"),
        {"digits": 4},
        "2026-11-11",
        {"README.md": ["scored {} macro-F1"]},
    ),
    (
        "review-baseline",
        "Macro-F1 of the majority baseline on the same reviews",
        path(REVIEWS, "evaluations", "novel_text_test", "baseline_metrics", "macro_f1"),
        {"digits": 4},
        "2026-11-11",
        {"README.md": ["against a {} majority baseline"]},
    ),
    (
        "golden-dev",
        "Rules planner on the golden set, dev split (67 questions)",
        path(HYBRID, "rows", DEV_RULES, "accuracy"),
        {"digits": 1, **PERCENT},
        "2026-12-17",
        {"README.md": ["answered {} correctly on the dev split"]},
    ),
    (
        "golden-test",
        "Rules planner on the golden set, test split (100 questions)",
        path(HYBRID, "rows", TEST_RULES, "accuracy"),
        {"digits": 1, **PERCENT},
        "2026-12-17",
        {"README.md": ["and {} on test (100)"], "frontend/demo-planner.js": ["the same rules were right for {}"]},
    ),
    (
        "golden-refusals",
        "Questions to refuse or clarify that it stopped, test split",
        path(HYBRID, "rows", TEST_RULES, "refusal_recall"),
        {"digits": 1, **PERCENT},
        "2026-12-17",
        {"README.md": ["Refusal recall was 95.8% and {}"]},
    ),
    (
        "hosted-p95",
        "95th percentile latency in ms, one client, warm HTTPS",
        path(HOSTED, "runs", {"concurrency": 1}, "p95_ms"),
        {},
        "2026-12-15",
        {"README.md": ["p95 was {} ms with one client"], "frontend/roles.js": ["'{} ms'"]},
    ),
    *(
        (
            f"capacity-{clients}",
            f"Answers per second with {clients} client(s), container with 2 CPUs on a GitHub runner",
            path(CAPACITY, "steps", {"clients": clients}, "answers_per_second"),
            {"digits": 2},
            "2026-12-22",
            {"README.md": [readme], "frontend/roles.js": [page]},
        )
        for clients, readme, page in (
            (1, "{} answers a second to one client", "{} answers a second to one client"),
            (16, "and {} to sixteen", "and {} to sixteen"),
        )
    ),
    (
        "capacity-busy",
        "Requests turned away with a 503 at 16 clients, same test",
        path(CAPACITY, "steps", {"clients": 16}, "busy_share"),
        {"digits": 1, **PERCENT},
        "2026-12-22",
        {"README.md": ["At sixteen, {} of requests"]},
    ),
    (
        "wake-median",
        "Median seconds until a restarted service answers, 3 trials",
        path(WAKE, "median_seconds"),
        {"digits": 1},
        "2026-12-18",
        {"README.md": ["median of {} s"]},
    ),
]


@cache
def read(file: str) -> dict:
    return json.loads((ROOT / file if "/" in file else ROOT / "frontend" / file).read_text(encoding="utf-8"))


@cache
def study():
    from datapilot.analyst.tools import Study

    return Study(ROOT / "frontend")


def follow(value, steps: list):
    for step in steps:
        value = next(r for r in value if step.items() <= r.items()) if isinstance(step, dict) else value[step]
    return value


def compute(spec: dict) -> float:
    if spec["kind"] == "path":
        return follow(read(spec["file"]), spec["path"])
    if spec["kind"] == "queue":
        from datapilot.analyst.tools import QUEUE_SQL

        row = study().query(QUEUE_SQL, [spec["capacity"]] * 4)[0]
        return row["positives" if spec["policy"] == "late" else spec["policy"] + "_hits"]
    if spec["kind"] == "holdout":
        from datapilot.analyst.tools import scores

        row = next(r for r in scores(read(spec["file"])) if r["name"] == "Logistic regression")
        return row["hits"] + row["missed"] if spec["field"] == "late" else row[spec["field"]]
    method = read(spec["file"])["methods"]["rerank"]
    cases = [(c, c["top_score"] >= method["threshold"]) for c in method["cases"] if c["split"] == "test"]
    if spec["field"] == "rejected":
        return sum(not c["answerable"] and not passed for c, passed in cases)
    return sum(c["answerable"] and passed and c["metrics"]["hit_rate_at_3"] == 1 for c, passed in cases)


def show(value: float, form: dict) -> str:
    text = f"{value * (100 if form.get('percent') else 1):,.{form.get('digits', 0)}f}"
    return text + ("%" if form.get("percent") else "")


def build() -> dict:
    rows, wrong = [], []
    for name, label, spec, form, date, quoted in NUMBERS:
        text = show(compute(spec), form)
        for file, phrases in quoted.items():
            source = (ROOT / file).read_text(encoding="utf-8").replace("' +\n      '", "")
            wrong += [f"{file} does not say: {p.format(text)}" for p in phrases if p.format(text) not in source]
        report = spec["file"] if "/" in spec["file"] else "frontend/" + spec["file"]
        rows.append({"id": name, "label": label, "value": text, "date": date, "report": report, "check": spec, **form})
    if wrong:
        raise ValueError("\n".join(wrong))
    return {"note": "Written by scripts/build_ledger.py. Do not edit.", "numbers": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    try:
        text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    except ValueError as error:
        sys.exit(str(error))
    if check and (not LEDGER.exists() or LEDGER.read_text(encoding="utf-8") != text):
        sys.exit("The ledger is outdated. Run python scripts/build_ledger.py")
    if not check:
        LEDGER.write_text(text, encoding="utf-8")
    print(f"{len(NUMBERS)} published numbers match their reports.")


if __name__ == "__main__":
    main()
