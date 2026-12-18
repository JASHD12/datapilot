"""The README's figures must come from committed sources (handover task F2).

Today the lead quotes the 400-order sample behind the interactive demo; the holdout
paragraph quotes the published classification counts. Both are recomputed here from the
same files the service reads, so an edited README number or a regenerated snapshot that no
longer matches fails CI. Once the full-holdout report exists, the lead must quote it.
"""

from __future__ import annotations

import json
import re

import pytest

from conftest import ROOT
from datapilot.analyst.tools import QUEUE_SQL, Study, scores

README = (ROOT / "README.md").read_text()
LEAD = README.split("\n## ", 1)[0]
DELIVERY_REPORT = ROOT / "training" / "reports" / "delivery-v2.json"


def number(pattern: str, text: str = README) -> str:
    found = re.search(pattern, text)
    assert found, f"README no longer contains: {pattern}"
    return found.group(1)


@pytest.fixture(scope="module")
def study() -> Study:
    return Study(ROOT / "frontend")


def queue(study: Study, capacity: int) -> dict:
    (row,) = study.query(QUEUE_SQL, [capacity] * 4)
    return row


def test_lead_quotes_the_demo_sample(study):
    at_40 = queue(study, 40)
    assert number(r"review (\d+) of \d+ orders") == str(at_40["capacity"])
    assert number(r"review \d+ of (\d+) orders") == str(at_40["sample_size"])
    assert number(r"caught \*\*(\d+) of \d+ late orders") == str(at_40["promise_hits"])
    assert number(r"caught \*\*\d+ of (\d+) late orders") == str(at_40["positives"])
    assert number(r"Ranking by logistic regression caught \*\*(\d+)\*\*") == str(at_40["model_hits"])
    assert number(r"With only (\d+) late orders in the sample") == str(at_40["positives"])
    expected = at_40["capacity"] * at_40["positives"] / at_40["sample_size"]
    assert number(r"Random selection would find ([\d.]+) late orders") == f"{expected:.1f}"


def test_capacity_step_matches_the_sample(study):
    # "The shortest-promise queue finds just one more late order for 40 additional reviews."
    assert "finds just one more late order for 40 additional reviews" in README
    assert queue(study, 80)["promise_hits"] - queue(study, 40)["promise_hits"] == 1


def test_holdout_paragraph_matches_the_snapshot():
    snapshot = json.loads((ROOT / "frontend" / "olist-snapshot.json").read_text())
    row = next(r for r in scores(snapshot) if r["name"] == "Logistic regression")
    holdout = snapshot["browser_models"]["classification"]["test_rows"]
    paragraph = number(r"(At a fixed threshold, the model flagged[^\n]+)")
    assert number(r"flagged ([\d,]+) of", paragraph) == f"{row['flagged']:,}"
    assert number(r"flagged [\d,]+ of ([\d,]+) orders", paragraph) == f"{holdout:,}"
    assert number(r"caught ([\d,]+) of", paragraph) == f"{row['hits']:,}"
    assert number(r"caught [\d,]+ of ([\d,]+) late", paragraph) == f"{row['hits'] + row['missed']:,}"
    assert number(r"raised ([\d,]+) false alarms", paragraph) == f"{row['false_alarms']:,}"
    assert number(r"\*\*([\d.]+)% recall", paragraph) == f"{row['recall'] * 100:.2f}"
    assert number(r"recall at ([\d.]+)% precision", paragraph) == f"{row['precision'] * 100:.2f}"


@pytest.mark.skipif(not DELIVERY_REPORT.exists(), reason="Waits for the run on the pinned archive (owner item H3)")
def test_lead_quotes_the_full_holdout_once_recorded():
    report = json.loads(DELIVERY_REPORT.read_text())
    assert report["pinned_archive"], "The lead may only quote a run on the pinned archive"
    at = "0.05"
    rows = {
        p: next(r for r in report["holdout"][p]["capacity"] if str(r["capacity"]) == at)
        for p in ("shortest_promise", "public_logistic_4")
    }
    for value in (
        report["cohort"]["holdout"],
        report["cohort"]["holdout_late"],
        rows["shortest_promise"]["reviewed"],
        rows["shortest_promise"]["late_caught"],
        rows["public_logistic_4"]["late_caught"],
    ):
        assert f"{value:,}" in LEAD, f"README lead does not quote {value:,} from {DELIVERY_REPORT.name}"
    for policy in rows:
        low, high = report["bootstrap"]["late_caught"][policy][at]
        assert f"{low:g}" in LEAD and f"{high:g}" in LEAD, f"README lead must quote the interval for {policy}"


WAKE_REPORT = ROOT / "docs" / "benchmarks" / "analyst-wake.json"


def test_wake_time_matches_the_report():
    report = json.loads(WAKE_REPORT.read_text())
    trials = report["trials"]
    # Each trial must have been answered by a process started after the restart (A2, fixed 2026-12-18).
    assert all(t["process_started_at"] and t["process_started_at"] != t["previous_process_started_at"] for t in trials)
    assert number(r"median of ([\d.]+) s") == f"{report['median_seconds']}"
    assert number(r"maximum ([\d.]+) s") == f"{report['max_seconds']}"
    assert number(r"(\d+) trials on") == str(len(trials))
    assert number(r"trials on (\d{4}-\d{2}-\d{2})") == report["measured_at"][:10]


def test_site_copy_of_the_wake_report_is_identical():
    assert (ROOT / "frontend" / "analyst-wake.json").read_bytes() == WAKE_REPORT.read_bytes()
