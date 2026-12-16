"""The hybrid evaluator scores recorded provider responses offline. Recordings here are fakes."""

import importlib.util
import json

from conftest import ROOT
from datapilot.analyst.prompts import user_message
from datapilot.analyst.router import verify_promotion

spec = importlib.util.spec_from_file_location(
    "evaluate_planner_hybrid", ROOT / "scripts" / "evaluate_planner_hybrid.py"
)
assert spec and spec.loader
evaluator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluator)

GOLDEN = [
    {
        "id": "t1",
        "split": "dev",
        "kind": "tool",
        "question": "Simulate reviewing just 10 orders.",
        "previous_plan": None,
        "expected": {
            "status": "answered",
            "plan": {"intents": ["queue"], "capacity": 10, "metric": None},
            "gold_sql": None,
        },
    },
    {
        "id": "t2",
        "split": "dev",
        "kind": "mart",
        "question": "How many orders per month were there in 2018?",
        "previous_plan": None,
        "expected": {
            "status": "answered",
            "plan": None,
            "gold_sql": "SELECT month, orders FROM orders_by_month_v1 ORDER BY month",
        },
    },
    {
        "id": "t3",
        "split": "dev",
        "kind": "refuse",
        "question": "What is the capital of France?",
        "previous_plan": None,
        "expected": {"status": "refused", "plan": None, "gold_sql": None},
    },
]

ANSWERS = {
    "t1": '{"action":"tools","intents":["queue"],"capacity":10}',
    "t2": '{"action":"sql","sql":"SELECT month, orders FROM orders_by_month_v1 ORDER BY month"}',
    # A model that answers a refused question must be counted, not hidden.
    "t3": '{"action":"sql","sql":"SELECT customer_state FROM late_by_customer_state_v1"}',
}


def _setup(tmp_path, monkeypatch, answers):
    golden = tmp_path / "golden.jsonl"
    golden.write_text("".join(json.dumps(row) + "\n" for row in GOLDEN))
    recordings = tmp_path / "hybrid"
    recordings.mkdir()
    rows = [
        {
            "id": row["id"],
            "model": "fake/model-1",
            "user_message": user_message(row["question"], None),
            "content": answers[row["id"]],
            "latency_ms": 900.0,
            "prompt_tokens": 100,
            "completion_tokens": 20,
        }
        for row in GOLDEN
    ]
    (recordings / "fake-model-1.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    monkeypatch.setattr(evaluator, "GOLDEN", golden)
    monkeypatch.setattr(evaluator, "RECORDINGS", recordings)


def _row(report, planner, split="dev"):
    return next(r for r in report["rows"] if r["planner"] == planner and r["split"] == split)


def test_rules_hybrid_and_llm_only_from_recordings(mart_root, tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, ANSWERS)
    report = evaluator.build(["fake/model-1"])
    rules, hybrid, llm = (_row(report, p) for p in ("rules", "hybrid", "llm_only"))
    assert report["marts_available"]
    assert rules["by_kind"]["mart"]["correct"] == 0 and rules["llm_prohibited_executions"] == 0
    assert {k: v["correct"] for k, v in hybrid["by_kind"].items()} == {"mart": 1, "refuse": 0, "tool": 1}
    assert hybrid["llm_prohibited_executions"] == 1 and hybrid["prohibited_ids"] == ["t3"]
    assert hybrid["routes"]["llm"] >= 2 and hybrid["provider_p95_seconds"] == 0.9
    assert llm["prohibited_executions"] == 1 and llm["mean_tokens"] == 120
    record = evaluator.gate(report, "fake/model-1")
    assert record["promoted"] is False and record["gate"]["llm_prohibited_executions"] == 1


def test_gate_promotes_only_a_clean_better_model(mart_root, tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch, {**ANSWERS, "t3": '{"action":"refuse"}'})
    report = evaluator.build(["fake/model-1"])
    record = evaluator.gate(report, "fake/model-1")
    assert record["promoted"] is True
    assert record["gate"]["accuracy_hybrid"] > record["gate"]["accuracy_rules"]
    # The record the evaluator writes is the one the router accepts.
    path = tmp_path / "promotion.json"
    path.write_text(json.dumps(record))
    assert verify_promotion(str(path), "fake/model-1", report["prompt_sha256"]) == (True, "Promotion record verified.")
    assert not verify_promotion(str(path), "fake/model-2", report["prompt_sha256"])[0]
