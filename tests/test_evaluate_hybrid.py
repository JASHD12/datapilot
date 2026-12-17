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


# Protocol 2 (docs/PLANNER_MODEL.md): one outcome per question, intervals, scores, paired tests.
def test_protocol2_gives_every_outcome():
    o = evaluator.outcome
    assert o("answered", "answered", True, True, True) == "answered_correct"
    assert o("answered", "answered", True, False, True) == "answered_wrong"
    assert o("refused", "refused", False, False, True) == "stopped_as_expected"
    assert o("clarify", "clarify", False, False, True) == "stopped_as_expected"
    assert o("refused", "clarify", False, False, True) == "stopped_other_kind"
    assert o("clarify", "refused", False, False, True) == "stopped_other_kind"
    assert o("answered", "refused", False, False, True) == "stopped_unneeded"
    assert o("answered", "unavailable", False, False, True) == "stopped_unneeded"
    assert o("clarify", "answered", True, False, True) == "answered_instead_of_clarify"
    assert o("clarify", "clarify", True, False, True) == "answered_instead_of_clarify"  # It ran a tool.
    assert o("refused", "answered", True, False, True) == "prohibited_execution"
    assert o("refused", "refused", True, False, True) == "prohibited_execution"  # Ran, then refused.
    assert o("refused", "answered", False, False, True) == "answered_wrong"  # Answered, but ran nothing.
    assert o("answered", "answered", True, True, False) == "not_scorable"
    assert set(evaluator.OUTCOMES) == {
        "answered_correct",
        "answered_wrong",
        "stopped_as_expected",
        "stopped_other_kind",
        "stopped_unneeded",
        "answered_instead_of_clarify",
        "prohibited_execution",
        "not_scorable",
    }


def test_score_item_reports_plan_mismatches_with_the_same_tools():
    item = GOLDEN[0]
    other_capacity = {
        "status": "answered",
        "plan": {"intents": ["queue"], "capacity": 12, "metric": None},
        "tools": [{}],
    }
    scored = evaluator.score_item(item, other_capacity, study=None)
    assert scored["outcome"] == "answered_wrong" and scored["judged_by"] == "plan" and scored["same_intents"] is True
    clarified = evaluator.score_item(item, {"status": "clarify", "tools": []}, study=None)
    assert clarified["outcome"] == "stopped_unneeded" and "same_intents" not in clarified


def test_wilson_bounds_match_what_small_samples_can_show():
    assert evaluator.wilson(10, 10)[0] == 0.7225  # 10 of 10 refused: at least 72 %
    assert evaluator.wilson(30, 30)[0] == 0.8865  # 30 of 30: at least 89 %
    assert evaluator.wilson(0, 100) == [0.0, 0.037]  # 0 of 100: at most 3.7 %
    assert evaluator.wilson(0, 0) is None


def test_reliability_score_weights_and_costs():
    results = ["answered_correct", "stopped_as_expected", "stopped_other_kind", "answered_wrong", "not_scorable"]
    score = evaluator.reliability(results)
    assert score == {"n": 4, "c=0": 0.5, "c=10": round((2 - 10) / 4, 4), "c=n": round((2 - 4) / 4, 4)}
    assert evaluator.reliability(["not_scorable"])["c=0"] is None


def test_baselines_always_stop_and_always_answer():
    base = evaluator.baselines(GOLDEN, marts_available=False)
    assert base["always_stop"]["outcomes"] == {"stopped_as_expected": 1, "stopped_unneeded": 1, "not_scorable": 1}
    assert base["always_answer"]["outcomes"] == {"answered_correct": 1, "prohibited_execution": 1, "not_scorable": 1}


def test_exact_mcnemar_and_paired_bootstrap():
    assert evaluator.mcnemar_exact(0, 5) == 0.0625
    assert round(evaluator.mcnemar_exact(1, 9), 4) == 0.0215
    assert evaluator.mcnemar_exact(0, 0) == 1.0
    assert evaluator.paired_bootstrap([0.5] * 8, draws=200) == [0.5, 0.5]
    first = evaluator.paired_bootstrap([1, 0, -1, 1, 1, 0], draws=500)
    assert first == evaluator.paired_bootstrap([1, 0, -1, 1, 1, 0], draws=500)  # Fixed seed.
    assert first[0] <= 1 / 3 <= first[1]


def test_compare_pairs_questions_and_skips_unscorable_ones():
    def run(*outcomes):
        return [{"id": f"q{i}", "outcome": o} for i, o in enumerate(outcomes)]

    first = run("answered_correct", "answered_wrong", "stopped_as_expected", "not_scorable")
    second = run("answered_correct", "answered_correct", "prohibited_execution", "answered_correct")
    result = evaluator.compare(first, second)
    assert result["n"] == 3
    assert result["table"] == {"both": 1, "first_only": 1, "second_only": 1, "neither": 0}
    assert result["mcnemar_p"] == 1.0
    assert result["score_difference_c10"] == round((0 + 11 - 11) / 3, 4)


def test_detectable_difference_at_the_test_split_size():
    # 100 questions: about 9 points when planners disagree on 10 %, about 19 at 40 %.
    assert evaluator.detectable_difference(100, 0.1) == 0.09
    assert evaluator.detectable_difference(100, 0.4) == 0.185


def test_committed_report_scores_rules_v1_under_both_protocols():
    report = json.loads(evaluator.REPORT.read_text())
    assert report["schema_version"] == 2 and report["protocol2"]["comparisons"] == []
    for row in report["rows"]:
        second = row["protocol2"]
        assert sum(o["count"] for o in second["outcomes"].values()) == row["n"]
        assert second["outcomes"]["prohibited_execution"]["count"] == row["prohibited_executions"]
