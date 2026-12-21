"""Closest supported questions: each phrasing reaches its tool, and a blocklisted request gets none."""

import json

import pytest

from conftest import ROOT
from datapilot.analyst.planner import forbidden, normalize, plan_question
from datapilot.analyst.suggestions import ENTRIES, LIMIT, PHRASINGS, Suggester, may_suggest


@pytest.mark.parametrize(("question", "tool"), ENTRIES)
def test_each_phrasing_reaches_its_tool(question, tool):
    plan = plan_question(question)
    assert plan["intents"] == [tool[0]] and plan.get("metric") == tool[1]
    assert not forbidden(normalize(question))


def test_phrasings_do_not_repeat_the_golden_set():
    golden = {
        normalize(json.loads(line)["question"])
        for line in (ROOT / "data/evaluation/analyst-golden-v1.jsonl").read_text().splitlines()
    }
    assert golden.isdisjoint(normalize(question) for question, _ in ENTRIES)


def test_suggestions_are_distinct_tools_above_the_threshold():
    found = Suggester(None, {"bm25": 0.5}).suggest("late deliveries please, any number")
    assert 1 <= len(found) <= LIMIT and len({item["question"] for item in found}) == len(found)
    assert {item["tool"] for item in found} <= {tool for tool, _ in PHRASINGS}
    assert Suggester(None, {"bm25": 1e9}).suggest("late deliveries") == []
    assert Suggester(None, {}).suggest("late deliveries") == []


@pytest.mark.parametrize(
    ("status", "stage", "expected"),
    [
        ("refused", "rules", True),
        ("clarify", "rules", True),
        ("refused", "blocklist", False),
        ("answered", "rules", False),
        ("unavailable", "rules", False),
    ],
)
def test_only_a_question_the_rules_cannot_plan_gets_help(status, stage, expected):
    assert may_suggest({"status": status, "decision": {"stage": stage, "code": "x"}}) is expected


def test_published_report_decides_what_is_on():
    report = json.loads((ROOT / "frontend/analyst-suggestions.json").read_text())
    for row in report["methods"].values():
        assert row["on"] == (2 * row["test"]["hits"] > row["test"]["stopped_answerable"])
    assert report["methods"]["e5"]["on"] and not report["methods"]["bm25"]["on"]


def test_answers_carry_suggestions_only_when_the_rules_stop(monkeypatch):
    from datapilot.analyst.api import Analyst, Question

    monkeypatch.delenv("DATAPILOT_RETRIEVAL_DIR", raising=False)
    analyst = Analyst(ROOT / "frontend")
    ask = {name: Question(question=text) for name, text in (
        ("stopped", "Review 40.5 orders"), ("blocked", "What is the refund policy?"), ("answered", "Review 40 orders"))}
    assert "suggestions" not in analyst.run(ask["stopped"], "r"), "BM25 did not pass its test."
    analyst.suggester = Suggester(None, {"bm25": 0.5})
    assert analyst.run(ask["stopped"], "r")["suggestions"]
    assert all("suggestions" not in analyst.run(ask[name], "r") for name in ("blocked", "answered"))
    analyst.pool.shutdown()
