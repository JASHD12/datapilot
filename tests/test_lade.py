"""LaDe-P lists, inputs and scoring, on synthetic jobs only (docs/EXPERIMENT_PROTOCOL_LADE.md)."""

import importlib.util
import sys

import numpy as np
import pandas as pd
import pytest

from conftest import ROOT
from datapilot.lade import CATEGORICAL, JOB_ONLY, NAMES, build_lists, list_ids, load, truncate_at


@pytest.fixture(scope="module")
def pickup():
    spec = importlib.util.spec_from_file_location("train_pickup", ROOT / "scripts" / "train_pickup.py")
    assert spec and spec.loader
    before = list(sys.path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sys.path[:] = before
    return module


def synthetic(n: int = 4000, days: int = 20, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    minute = np.sort(rng.integers(0, days * 24 * 60, n))
    accepted = pd.Timestamp("2022-05-01") + pd.to_timedelta(minute, unit="min")
    opens = accepted + pd.to_timedelta(rng.integers(-60, 240, n), unit="min")
    ends = opens + pd.to_timedelta(np.full(n, 120), unit="min")
    courier = rng.integers(0, 40, n)
    # Slow couriers are late more often, so history carries a signal.
    wait = rng.gamma(2.0, 45 + 6 * (courier % 10))
    return pd.DataFrame(
        {
            "job_id": rng.permutation(n),
            "city": np.where(courier < 25, "A", "B"),
            "courier": courier,
            "region": courier // 5,
            "area": rng.integers(0, 60, n),
            "area_type": rng.choice(["0", "1", "14"], n),
            "accepted": accepted,
            "opens": opens,
            "ends": ends,
            "picked": accepted + pd.to_timedelta(np.floor(wait), unit="min"),
        }
    )


@pytest.fixture(scope="module")
def jobs():
    return synthetic()


def test_lists_hold_only_open_jobs_with_time_left(jobs):
    lists = build_lists(jobs)
    assert lists["job_id"].is_unique and 0 < len(lists) < len(jobs)
    assert (lists["picked"] >= lists["t"]).all() and (lists["minutes_left"] > 0).all()
    assert ((lists["t"] - lists["accepted"]) <= pd.Timedelta(hours=1)).all()
    source = jobs.set_index("job_id").loc[lists["job_id"]]
    assert (lists["late"].to_numpy() == (source["picked"] > source["ends"]).to_numpy()).all()
    number = list_ids(lists)
    assert lists.groupby(number)[["t", "city"]].nunique().eq(1).all(axis=None)


@pytest.mark.parametrize("hours", [60, 131, 300, 451])
def test_inputs_at_t_ignore_everything_from_t_on(jobs, hours):
    cutoff = pd.Timestamp("2022-05-01") + pd.Timedelta(hours=hours)
    known = truncate_at(jobs, cutoff)
    assert known["picked"].isna().any()
    early = build_lists(known)
    full = build_lists(jobs)
    full = full[full["t"] <= cutoff].reset_index(drop=True)
    pd.testing.assert_frame_equal(early[["job_id", "t", *NAMES]], full[["job_id", "t", *NAMES]], check_dtype=False)


def test_history_counts_by_hand():
    t = pd.Timestamp("2022-05-02")

    def job(i, accepted, ends, picked):
        at = [t + pd.Timedelta(minutes=m) for m in (accepted, ends - 120, ends, picked)]
        return dict(
            job_id=i, city="A", courier=1, region=1, area=1, area_type="1",
            accepted=at[0], opens=at[1], ends=at[2], picked=at[3],
        )  # fmt: skip

    rows = pd.DataFrame(
        [
            job(1, 0, 130, 100),  # Finished on time, more than three hours before the last list.
            job(2, 5, 130, 200),  # Finished late.
            job(3, 310, 500, 360),  # Picked exactly at the end of the hour: not known yet, so still listed.
            job(4, 320, 500, 400),
            job(5, 330, 350, 390),  # Its window has ended: not listed.
        ]
    )
    last = build_lists(rows).set_index("job_id").loc[[3, 4]]
    assert (last["courier_done"] == 2).all() and (last["courier_open"] == 3).all()
    assert (last["courier_done_3h"] == 1).all()  # Job 2 at minute 200; the list is at minute 360.
    assert last["courier_late_share"].tolist() == pytest.approx([(1 + 20 * 0.5) / 22] * 2)
    assert (last["city_late_share_7d"] == 0.5).all() and (last["minutes_left"] == 140).all()


def test_checks_and_positions_stay_inside_each_list(pickup):
    assert pickup.checks(np.array([9, 10, 30, 40]), 0.05).tolist() == [0, 1, 2, 2]
    lists = np.array([0, 0, 0, 1, 1])
    assert pickup.positions(lists, np.array([0.1, 0.9, 0.9, 5.0, 6.0])).tolist() == [2, 0, 1, 1, 0]
    y = np.array([1, 0, 0, 0, 1])
    assert pickup.caught(lists * 7, np.array([9.0, 1, 1, 1, 9]), y, capacity=0.3) == 2


def test_day_bootstrap_and_verdict(pickup):
    day = np.repeat(np.arange(10), 5)
    reviewed = np.full(50, 4)
    rule = np.full(50, 2.0)
    hits = {pickup.RULE: rule, "logit_full": rule - 1, "hgb_full": rule + 1, "hgb_job_only": rule.copy()}
    out = pickup.compare(day, reviewed, hits, resamples=200)
    assert out["logit_full"]["reading"] == "the rule beats it" and out["hgb_full"]["interval_95"] == [25.0, 25.0]
    assert out["hgb_job_only"]["reading"] == "no difference shown"
    assert pickup.verdict(out) == "the simple rule does not hold"
    worse = {c: {"reading": "the rule beats it"} for c in pickup.CANDIDATES}
    assert pickup.verdict(worse) == "the simple rule holds"
    assert pickup.verdict({**worse, "hgb_full": {"reading": "no difference shown"}}) == "not settled"


def test_whole_run_is_repeatable_and_holds_totals_only(pickup, monkeypatch):
    monkeypatch.setattr(pickup, "GRID", pickup.GRID[:1])
    monkeypatch.setattr(pickup, "ITERATIONS", (10, 20))
    jobs = synthetic(n=12000, days=30)
    first = pickup.run(jobs, {"rows": len(jobs)})
    assert first == pickup.run(jobs, {"rows": len(jobs)})
    test = first["test"]
    assert test["jobs"] == sum(c["jobs"] for c in first["by_city"].values())
    five = next(r for r in test["capacity"] if r["capacity"] == 0.05)
    assert set(five["late_caught"]) == {pickup.RULE, "most_open_jobs", *pickup.CANDIDATES}
    assert 0 < five["random_expected"] < five["checks"]
    assert first["jobs"]["listed"] + first["jobs"]["never_listed"] == len(jobs)
    assert set(CATEGORICAL) <= set(JOB_ONLY) and not {"courier", "region", "area", "lat", "lng"} & set(NAMES)


def test_loader_refuses_other_files(tmp_path):
    from datapilot.lade import FILES

    for name in FILES:
        (tmp_path / name).write_bytes(b"other")
    with pytest.raises(ValueError, match="not the pinned file"):
        load(tmp_path)
