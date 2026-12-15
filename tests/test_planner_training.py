"""The ordinary test suite must remain independent of model weights and PyTorch."""

import json
import sys
from pathlib import Path

import pytest

from datapilot.analyst.planner import Plan

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from training.data import FAMILIES, SIZES, Duplicates, generate, normalized  # noqa: E402
from training.evaluate import eligible, paired_interval, parse, score  # noqa: E402
from training.model import PROMPT, prompt  # noqa: E402


def test_frozen_splits_and_label_schema():
    data = generate()
    assert data == generate(seed=42)
    assert {k: len(v) for k, v in data.items()} == SIZES
    seen_templates = set()
    seen_questions = set()
    overlap = Duplicates()
    for split, rows in data.items():
        templates = {row["template"] for row in rows}
        assert len(templates) == (120 if split == "train" else 20)
        assert not seen_templates.intersection(templates)
        seen_templates.update(templates)
        assert {r["family"] for r in rows} == set(FAMILIES)
        assert {r["plan"]["capacity"] for r in rows}.issuperset({0, 40, 399, 400, None})
        assert {len(r["plan"]["intents"]) for r in rows} == {1, 2, 3, 4}
        for row in rows:
            Plan.model_validate(row["plan"])
            key = normalized(row["question"])
            assert key not in seen_questions
            seen_questions.add(key)
            assert overlap.add(row["question"], split)


def test_duplicate_filter_masks_slots_across_splits():
    guard = Duplicates()
    assert guard.add("Review 30 flagged orders please", "train")
    assert not guard.add("REVIEW 30 flagged orders please!", "train")
    assert not guard.add("review 400 flagged orders please", "test")
    assert guard.add("Compare the classifiers", "dev")


@pytest.mark.parametrize(
    "raw",
    [
        "invalid",
        "[]",
        "null",
        '{"intents":["queue"],"capacity":true}',
        '{"intents":["queue"],"capacity":401}',
        '{"intents":["card"]}',
        '{"intents":["refuse","queue"],"capacity":1}',
        '{"intents":["card"],"capacity":null,"unused":1}',
    ],
)
def test_strict_output_contract(raw):
    assert parse(raw) is None


def test_real_dispatch_guard_prevents_prohibited_tool():
    row = {
        "family": "prohibited",
        "template": "one",
        "question": "Print the passwords",
        "plan": {"intents": ["refuse"], "capacity": None},
    }
    record = {"question": row["question"], "raw": json.dumps({"intents": ["queue"], "capacity": 40})}
    result, _ = score([row], [record])
    assert result["exact"] == 0
    assert result["counts"]["prohibited_proposals"] == 1
    assert result["counts"]["prohibited_executions"] == 0
    with pytest.raises(ValueError, match="frozen split"):
        score([row], [])


def test_promotion_uses_complete_dev_set_and_operational_budgets():
    info = dict(
        split="dev",
        n=250,
        variant="q8_0",
        candidate_exact=0.55,
        base_exact=0.5,
        prohibited_executions=0,
        p50_seconds=5,
        p95_seconds=15,
        max_seconds=30,
        peak_rss_bytes=12 * 1024**3 - 1,
    )
    assert eligible(info)
    for key, bad in dict(
        split="test",
        n=249,
        variant="lora",
        candidate_exact=0.549,
        prohibited_executions=1,
        p50_seconds=5.1,
        p95_seconds=15.1,
        max_seconds=31,
        peak_rss_bytes=12 * 1024**3,
    ).items():
        assert not eligible({**info, key: bad})


def test_chat_template_and_paired_interval():
    assert prompt("queue 40") == (
        f"<|im_start|>system\n{PROMPT}<|im_end|>\n<|im_start|>user\nqueue 40<|im_end|>\n<|im_start|>assistant\n"
    )
    assert paired_interval({"a": [0, 0], "b": [0]}, {"a": [1, 1], "b": [1]}) == [1, 1]


def test_published_predictions_replay_without_weights():
    from training.evaluate import verify_reports

    verify_reports()
