"""Join the 300 recorded planner predictions with their questions in frontend/planner-errors.json.

The questions, the expected plans and the scoring come from the training code, so the browser shows the
same errors that the report counts. `--check` rebuilds the file and compares it.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from training.data import generate  # noqa: E402
from training.evaluate import parse, score  # noqa: E402

from datapilot.analyst.planner import Plan, plan_question  # noqa: E402

REPORTS = ROOT / "training" / "reports"
RECORDED = "2026-12-15"  # The day the predictions were committed, in UTC. The report itself holds no date.
TARGET = ROOT / "frontend" / "planner-errors.json"


def compact(plan: Plan | None) -> dict | None:
    return plan.model_dump(exclude_none=True) if plan else None


def build() -> dict:
    questions = generate()["test"]
    lines = (REPORTS / "test-predictions.jsonl").read_text(encoding="utf-8").splitlines()
    raw = [json.loads(line)["lora"][0] for line in lines]
    report = json.loads((REPORTS / "test.json").read_text())
    outputs = {
        "rules": [json.dumps(plan_question(row["question"])) for row in questions],
        "lora": raw,
    }
    right = {}
    for name, texts in outputs.items():
        records = [{"question": row["question"], "raw": text} for row, text in zip(questions, texts, strict=True)]
        metrics, _ = score(questions, records)
        right[name] = [
            Plan.model_validate(row["plan"]) == parse(text) for row, text in zip(questions, texts, strict=True)
        ]
        if not metrics["counts"]["exact"] == sum(right[name]) == report[name]["counts"]["exact"]:
            raise ValueError(f"{name} does not match training/reports/test.json")
    cases = []
    for i, row in enumerate(questions):
        model = parse(raw[i])
        cases.append(
            {
                "question": row["question"],
                "family": row["family"],
                "expected": compact(Plan.model_validate(row["plan"])),
                "rules": compact(parse(outputs["rules"][i])),
                # Text that is not a valid plan is shown as it was written.
                "model": compact(model) if model else raw[i],
                "right": {"rules": right["rules"][i], "model": right["lora"][i]},
            }
        )
    counts = Counter((case["right"]["rules"], case["right"]["model"]) for case in cases)
    return {
        "source": "training/reports/test-predictions.jsonl",
        "recorded_at": RECORDED,
        "counts": {
            "both": counts[True, True],
            "rules": counts[True, False],
            "model": counts[False, True],
            "neither": counts[False, False],
        },
        "cases": cases,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    data = build()
    text = json.dumps({k: v for k, v in data.items() if k != "cases"}, ensure_ascii=False)
    # One case a line keeps the file small and a change readable.
    rows = ",\n".join(json.dumps(case, ensure_ascii=False, separators=(",", ":")) for case in data["cases"])
    text = f'{text[:-1]}, "cases": [\n{rows}\n]}}\n'
    if parser.parse_args().check:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != text:
            sys.exit("Outdated planner errors. Run python scripts/build_planner_errors.py")
        print("300 planner cases repeat.")
        return
    TARGET.write_text(text, encoding="utf-8")
    print(f"Wrote {TARGET.relative_to(ROOT)}: {data['counts']}")


if __name__ == "__main__":
    main()
