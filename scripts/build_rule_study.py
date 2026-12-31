"""Build frontend/rule-study.json: the simple deadline rule against models on two datasets, side by side.

  python scripts/build_rule_study.py            # writes the file from the two committed reports
  python scripts/build_rule_study.py --check    # reproduces it
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "training" / "reports"
OUT = ROOT / "frontend" / "rule-study.json"
# Label, ranking in the Olist report, ranking in the LaDe-P report.
ROWS = (
    ("Simple rule: deadline first", "shortest_promise", "least_time_left"),
    ("Logistic regression", "logit_full", "logit_full"),
    ("Gradient boosting, all inputs", "hgb_full", "hgb_full"),
    ("Gradient boosting, no history", "hgb_order_time", "hgb_job_only"),
)
CAPACITY = 0.05


def build() -> dict:
    olist = json.loads((REPORTS / "delivery-v2.json").read_text())
    lade = json.loads((REPORTS / "pickup-lade-v1.json").read_text())

    def olist_row(name: str) -> dict:
        return next(r for r in olist["holdout"][name]["capacity"] if r["capacity"] == CAPACITY)

    pickup = next(r for r in lade["test"]["capacity"] if r["capacity"] == CAPACITY)
    base = olist_row("shortest_promise")
    differences = lade["comparison_at_5pct"]["differences"]
    return {
        "schema_version": 1,
        "capacity": CAPACITY,
        "datasets": {
            "olist": {
                "name": "Olist, Brazil",
                "task": "Online orders delivered after the promised date",
                "items": olist["cohort"]["holdout"],
                "late": olist["cohort"]["holdout_late"],
                "checks": base["reviewed"],
                "random_expected": base["random_expected"],
            },
            "lade": {
                "name": "LaDe-P, China",
                "task": "Courier pickups after the time window",
                "items": lade["test"]["jobs"],
                "late": lade["test"]["late"],
                "checks": pickup["checks"],
                "random_expected": pickup["random_expected"],
                "verdict": lade["verdict"],
                "days": lade["test"]["days"],
            },
        },
        "rows": [
            {
                "name": label,
                "olist": olist_row(o)["late_caught"],
                "lade": pickup["late_caught"][p],
                **({"lade_difference": differences[p]} if p in differences else {}),
            }
            for label, o, p in ROWS
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    text = json.dumps(build(), indent=2, ensure_ascii=False) + "\n"
    if parser.parse_args().check:
        if not OUT.is_file() or OUT.read_text() != text:
            raise SystemExit("Stale frontend/rule-study.json: run python scripts/build_rule_study.py.")
        return
    OUT.write_text(text)


if __name__ == "__main__":
    main()
