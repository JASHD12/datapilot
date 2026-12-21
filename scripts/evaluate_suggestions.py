"""Tune and score "closest supported questions" for questions that the rules stopped.

Declared before any test question was scored (2026-12-21):

- Stopped answerable: golden questions of kind "tool" that rules-v1 refuses or asks to clarify. The tool
  answer exists, so a suggestion can help. A blocklisted one counts as a miss, because it gets nothing.
- Hit: one of the three suggestions uses a tool (and, for metrics, the metric) of the expected plan.
- Stopped unsupported: questions of kind "refuse" that the rules stop outside the blocklist. A suggestion
  there does no harm but adds noise, so it is counted as an offer.
- Threshold: on dev only, the value with the largest (share of hits - share of offers). Equal values take
  the larger threshold. One threshold for each method: E5 with the pinned model, BM25 without models.
- Decision: a method is switched on when the single test score finds the right tool for more than half of
  the stopped answerable test questions. Otherwise its threshold is null and the feature stays off.

`--score-test` writes the test result once for each method and refuses to do so again while the phrasings
stay the same. `--check` needs no models: it repeats BM25 and compares digests for E5.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from datapilot.analyst.planner import forbidden, normalize, plan_question
from datapilot.analyst.suggestions import ENTRIES, LIMIT, Suggester
from datapilot.retrieval_study import BROWSER_REVISION, OnnxEncoder

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "data" / "evaluation" / "analyst-golden-v1.jsonl"
REPORT = ROOT / "frontend" / "analyst-suggestions.json"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


def stopped(split: str) -> tuple[list[dict], list[dict]]:
    """The answerable and the unsupported golden questions of a split that the rules stop."""
    rows = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines()]
    halted = [
        row for row in rows if row["split"] == split and plan_question(row["question"])["intents"][0] in ("refuse", "clarify")
    ]
    answerable = [row for row in halted if row["kind"] == "tool"]
    unsupported = [row for row in halted if row["kind"] == "refuse" and not forbidden(normalize(row["question"]))]
    return answerable, unsupported


def rankings(suggester: Suggester, rows: list[dict]) -> list[list[tuple[float, tuple]]]:
    return [
        []
        if forbidden(normalize(row["question"]))
        else [(score, tool) for score, _, tool in suggester.ranked(row["question"])[:LIMIT]]
        for row in rows
    ]


def expected(row: dict) -> set[tuple]:
    plan = row["expected"]["plan"]
    return {(intent, plan["metric"] if intent == "metrics" else None) for intent in plan["intents"]}


def score(answerable: list[dict], ranked: list, offers: list, threshold: float) -> dict:
    hits = sum(
        any(value >= threshold and tool in expected(row) for value, tool in found)
        for row, found in zip(answerable, ranked, strict=True)
    )
    return {
        "stopped_answerable": len(answerable),
        "hits": hits,
        "stopped_unsupported": len(offers),
        "offers": sum(any(value >= threshold for value, _ in found) for found in offers),
    }


def evaluate(suggester: Suggester, split: str) -> tuple[list[dict], list, list]:
    answerable, unsupported = stopped(split)
    return answerable, rankings(suggester, answerable), rankings(suggester, unsupported)


def tune(suggester: Suggester) -> tuple[float, dict]:
    answerable, ranked, offers = evaluate(suggester, "dev")
    candidates = sorted({value for found in ranked + offers for value, _ in found})

    def objective(threshold: float) -> tuple[float, float]:
        row = score(answerable, ranked, offers, threshold)
        return row["hits"] / len(ranked) - row["offers"] / max(len(offers), 1), threshold

    best = max(candidates, key=objective)
    return best, score(answerable, ranked, offers, best)


def sources() -> dict:
    return {
        "golden_sha256": hashlib.sha256(GOLDEN.read_bytes()).hexdigest(),
        "phrasings_sha256": digest([[question, list(tool)] for question, tool in ENTRIES]),
        "encoder_revision": BROWSER_REVISION,
    }


def suggesters() -> dict[str, Suggester]:
    found = {"bm25": Suggester(None, {})}
    if directory := os.environ.get("DATAPILOT_RETRIEVAL_DIR"):
        found["e5"] = Suggester(OnnxEncoder(Path(directory) / "e5"), {})
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--score-test", action="store_true")
    args = parser.parse_args()
    saved = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else {}
    if args.check:
        threshold, dev = tune(Suggester(None, {}))
        row = saved["methods"]["bm25"]
        test = score(*evaluate(Suggester(None, {}), "test"), row["tuned_threshold"])
        if saved["sources"] != sources() or [threshold, dev, test] != [row["tuned_threshold"], row["dev"], row["test"]]:
            sys.exit("Outdated suggestions report. Run python scripts/evaluate_suggestions.py")
        print("The suggestions report repeats.")
        return
    methods = {}
    for name, suggester in suggesters().items():
        threshold, dev = tune(suggester)
        methods[name] = {"tuned_threshold": threshold, "dev": dev}
        print(name, "dev", methods[name])
    if not args.score_test:
        return
    if saved.get("sources") == sources():
        sys.exit("These phrasings already have a test score. The test split is scored once.")
    if set(methods) != {"bm25", "e5"}:
        sys.exit("Set DATAPILOT_RETRIEVAL_DIR to score both methods in one run.")
    for name, suggester in suggesters().items():
        row = methods[name]
        row["test"] = score(*evaluate(suggester, "test"), row["tuned_threshold"])
        row["on"] = 2 * row["test"]["hits"] > row["test"]["stopped_answerable"]
        print(name, "test", row["test"], "on" if row["on"] else "off")
    report = {
        "schema_version": 1,
        "recorded_at": datetime.now(UTC).date().isoformat(),
        "sources": sources(),
        "protocol": (__doc__ or "").split("\n\n", 1)[1].split("`--score-test`")[0].strip(),
        "labels": "AI-assisted draft of the golden set; labels pending owner review.",
        "methods": methods,
    }
    REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
