"""Metric helpers of the v2 experiment scripts, on synthetic data only."""

import importlib.util

import numpy as np
import pandas as pd
import pytest

from conftest import ROOT
from test_features import synthetic


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


train = load("train_delivery")
replay = load("build_monitoring_replay")
power = load("power_analysis")


def test_ranks_break_ties_by_row_order():
    assert train.ranks(np.array([0.5, 0.9, 0.5, 0.1])).tolist() == [1, 0, 2, 3]


def test_capacity_table_counts_and_lift():
    y = np.zeros(1000, dtype=int)
    y[:20] = 1
    score = -np.arange(1000.0)  # Perfect ranking.
    rows = {r["capacity"]: r for r in train.capacity_table(train.ranks(score), y)}
    assert rows[0.01]["late_caught"] == 10 and rows[0.01]["precision"] == 1.0
    assert rows[0.02]["late_caught"] == 20 and rows[0.02]["lift"] == pytest.approx(50.0)
    assert rows[0.10]["random_expected"] == 2.0


def test_bootstrap_is_seeded_and_brackets_a_clear_difference(monkeypatch):
    monkeypatch.setattr(train, "BOOTSTRAP", 200)
    rng = np.random.default_rng(0)
    y = (rng.random(2000) < 0.05).astype(int)
    good = train.ranks(y + rng.random(2000) * 0.5)
    noise = train.ranks(rng.random(2000))
    first = train.bootstrap({"good": good, "noise": noise}, y, [("good", "noise")])
    again = train.bootstrap({"good": good, "noise": noise}, y, [("good", "noise")])
    assert first == again
    low, high = first["differences"]["good - noise"]["0.05"]
    assert 0 < low <= high
    assert (
        train.decide({"differences": {f"{c} - shortest_promise": {"0.05": [-1, 3]} for c in train.CANDIDATES}})[
            "recommendation"
        ]
        == "shortest_promise"
    )


def test_validation_windows_expand_and_purge_pending_labels():
    cohort, _ = synthetic()
    frame = cohort.copy()
    train_rows = np.arange(480)
    windows = train.folds(frame, train_rows)
    assert len(windows) == train.FOLDS
    for (fit, _val), (fit_next, _) in zip(windows, windows[1:]):
        assert len(fit_next) > len(fit)
    for fit, val in windows:
        start = frame["purchase_date"].iloc[val].min()
        assert (frame["outcome_available_date"].iloc[fit] < start).all()
        assert frame["purchase_date"].iloc[fit].max() < start


def test_monitoring_replay_weeks(monkeypatch):
    monkeypatch.setattr(replay, "MIN_WEEK", 5)
    cohort, _ = synthetic(n=1500)
    report = replay.build(cohort, "synthetic")
    assert report["kind"] == "historical replay" and report["weeks"]
    week = report["weeks"][0]
    assert set(week["psi"]) == set(report["features"])
    assert week["reviewed"] == max(1, round(0.05 * week["orders"]))
    last = pd.Timestamp(week["labels_complete_at"])
    assert last >= pd.Timestamp(week["week_start"])


def test_power_analysis_matches_the_committed_design():
    report = power.build()
    assert report["schema_version"] == 2
    assert report["baseline"]["rate"] == pytest.approx(674 / 19294, abs=1e-5)
    assert power.per_arm(0.10, 0.08) > power.per_arm(0.10, 0.05)
    for row in report["itt"]:
        # The ITT difference is review share x prevention x precision gap.
        gap = row["precision_treatment"] - row["precision_control"]
        assert row["difference"] == pytest.approx(-row["review_share"] * row["prevention"] * gap, abs=1e-6)
        sizes = [x["n"] for x in row["eligible_orders_per_arm"]]
        unclustered = row["eligible_orders_per_arm_unclustered"]
        assert min(sizes) >= unclustered * 0.75 and max(sizes) > unclustered
    for row in report["union_set"]:
        size = 2 - row["overlap"]
        assert row["union_share_of_eligible"] == pytest.approx(row["review_share"] * size, abs=1e-4)
        assert row["late_rate_control"] - row["late_rate_treatment"] == pytest.approx(
            row["prevention"] * (row["precision_treatment"] - row["precision_control"]) / size, abs=2e-6
        )
        # Restricting to the union set needs fewer eligible orders than the full ITT analysis.
        itt = next(
            r
            for r in report["itt"]
            if all(r[k] == row[k] for k in ("review_share", "precision_control", "precision_treatment", "prevention"))
        )
        assert max(x["n"] for x in row["eligible_orders_per_arm"]) < min(x["n"] for x in itt["eligible_orders_per_arm"])


def test_reviewed_order_metric_moves_without_any_prevention():
    # Zero prevention: reviews change nothing, so a valid metric must not move.
    out = power.simulate(prevention=0.0, replications=60)
    assert out["precision_gap"]["range_95"][0] > 0  # The treatment ranking lists more late orders.
    assert out["reviewed_orders"]["range_95"][0] > 0  # The old metric moves anyway.
    for metric in ("itt", "union"):
        low, high = out[metric]["range_95"]
        assert low < 0 < high
    assert abs(out["itt"]["mean"]) < 0.002


def test_itt_difference_recovers_the_design_formula():
    out = power.simulate(prevention=0.5, replications=60)
    expected = -power.SIM_SHARE * 0.5 * out["precision_gap"]["mean"]
    assert out["itt"]["mean"] == pytest.approx(expected, abs=0.001)
    assert out["union"]["range_95"][1] < 0
    assert out == power.simulate(prevention=0.5, replications=60)  # Seeded.
