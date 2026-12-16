"""Leakage tests for point-in-time features. All data here is synthetic."""

import numpy as np
import pandas as pd
import pytest

from datapilot import ml
from datapilot.features import NAMES, REGISTRY, build_features, truncate_at


def synthetic(n: int = 600, seed: int = 7) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2017-01-01")
    offsets = np.sort(rng.uniform(0, 240, n))
    offsets[10:14] = offsets[10]  # A few exact ties in purchase times.
    purchase = (start + pd.to_timedelta(offsets, unit="D")).round("min")
    days = rng.gamma(4, 3, n) + 1
    promised = rng.uniform(8, 30, n)
    delivered = np.array(purchase + pd.to_timedelta(days, unit="D"))
    delivered[20:23] = delivered[20]  # And in delivery times.
    days = (pd.Series(delivered) - pd.Series(purchase)).dt.total_seconds().to_numpy() / 86400
    sellers = rng.choice([f"s{i}" for i in range(8)], n)
    sellers[::37] = "(multiple)"
    categories = rng.choice(["toys", "beauty", "garden", "(multiple)"], n, p=[0.4, 0.3, 0.25, 0.05])
    ids = [f"o{i:04d}" for i in range(n)]
    cohort = pd.DataFrame(
        {
            "order_id": ids,
            "purchase_date": purchase,
            "order_value": rng.uniform(20, 400, n),
            "freight_value": rng.uniform(5, 60, n),
            "promised_days": promised,
            "items_count": rng.integers(1, 4, n),
            "category": categories,
            "seller_id": sellers,
            "delivery_days": days,
            "delivery_late": (days > promised).astype(int),
            "outcome_available_date": delivered,
        }
    )
    customers = pd.DataFrame(
        {
            "customer_id": [f"c{i}" for i in range(n)],
            "customer_zip_code_prefix": rng.choice([1000, 2000, 3000], n),
            "customer_state": rng.choice(["SP", "RJ", "MG"], n),
        }
    )
    real_sellers = [f"s{i}" for i in range(8)]
    tables = {
        "orders": pd.DataFrame({"order_id": ids, "customer_id": customers["customer_id"]}),
        "items": pd.DataFrame(
            {
                "order_id": ids + ids[::37],
                "product_id": rng.choice(["p1", "p2", "p3"], n + len(ids[::37])),
                "seller_id": [s if s != "(multiple)" else "s0" for s in sellers] + ["s1"] * len(ids[::37]),
            }
        ),
        "products": pd.DataFrame(
            {
                "product_id": ["p1", "p2", "p3"],
                "product_weight_g": [100.0, 2500.0, np.nan],
                "product_length_cm": [10.0, 40.0, 20.0],
                "product_height_cm": [5.0, 30.0, 10.0],
                "product_width_cm": [5.0, 30.0, 10.0],
            }
        ),
        "customers": customers,
        "sellers": pd.DataFrame(
            {
                "seller_id": real_sellers,
                "seller_zip_code_prefix": [1000, 2000, 3000, 1000, 2000, 3000, 1000, 9999],
                "seller_state": ["SP", "RJ", "MG", "SP", "RJ", "MG", "SP", "PR"],
            }
        ),
        "payments": pd.DataFrame(
            {"order_id": ids, "payment_type": rng.choice(["credit_card", "boleto"], n), "payment_value": 1.0}
        ),
        "geolocation": pd.DataFrame(
            {
                "geolocation_zip_code_prefix": [1000, 1000, 2000, 3000],
                "geolocation_lat": [-23.5, -23.6, -22.9, -19.9],
                "geolocation_lng": [-46.6, -46.7, -43.2, -43.9],
            }
        ),
    }
    return cohort, tables


@pytest.fixture(scope="module")
def data():
    cohort, tables = synthetic()
    return cohort, tables, build_features(cohort, tables)


def test_columns_follow_the_registry(data):
    cohort, _, features = data
    assert list(features.columns) == ["order_id", "purchase_date", *NAMES]
    assert len(features) == len(cohort) and features["order_id"].is_unique
    assert {f.available for f in REGISTRY} == {"order_time", "as_of_purchase"}


@pytest.mark.parametrize("day", [30, 75, 121, 200])
def test_features_before_t_ignore_everything_after_t(data, day):
    cohort, tables, full = data
    cutoff = pd.Timestamp("2017-01-01") + pd.Timedelta(days=day)
    truncated = truncate_at(cohort, cutoff)
    assert truncated["outcome_available_date"].isna().any()  # Some labels are still pending at t.
    early = build_features(truncated, tables).set_index("order_id")
    expected = full.set_index("order_id").loc[early.index]
    pd.testing.assert_frame_equal(early, expected, check_dtype=False)


def test_history_is_strictly_before_purchase(data):
    cohort, _, features = data
    merged = cohort.merge(features.drop(columns="purchase_date"), on="order_id")
    first = merged.loc[merged["seller_id"] != "(multiple)"].groupby("seller_id").head(1)
    assert (first["seller_prior_orders"] == 0).all()
    assert (first["seller_prior_outcomes"] == 0).all()
    # Simultaneous purchases do not see each other.
    tied = merged.iloc[10:14]
    assert tied["seller_prior_orders"].notna().all()
    for _, row in tied.iterrows():
        same = merged[(merged["seller_id"] == row["seller_id"]) & (merged["purchase_date"] < row["purchase_date"])]
        assert row["seller_prior_orders"] == len(same)
    assert (merged["seller_open_backlog"].dropna() >= 0).all()


def test_seller_late_rate_matches_a_direct_count(data):
    cohort, _, features = data
    row = features.iloc[400]
    seller = cohort.iloc[400]["seller_id"]
    t = cohort.iloc[400]["purchase_date"]
    known = cohort[(cohort["seller_id"] == seller) & (cohort["outcome_available_date"] < t)]
    everyone = cohort[cohort["outcome_available_date"] < t]
    prior = everyone["delivery_late"].mean()
    expected = (known["delivery_late"].sum() + 20 * prior) / (len(known) + 20)
    assert row["seller_prior_late_rate"] == pytest.approx(expected)
    assert row["seller_prior_mean_days"] == pytest.approx(known["delivery_days"].mean())


def test_multi_seller_orders_get_no_seller_history(data):
    cohort, _, features = data
    multi = features[cohort["seller_id"] == "(multiple)"]
    assert multi["seller_prior_late_rate"].isna().all() and (multi["seller_state"] == "(multiple)").all()


def test_vetted_registry_passes_the_outcome_name_guard(data):
    _, _, features = data
    frame = features.assign(purchase_date=features["purchase_date"], target=np.arange(len(features)) % 2)
    names, excluded = ml._features(frame[[*NAMES, "target"]], "target", vetted=frozenset(NAMES))
    assert "seller_prior_late_rate" in names
    names, excluded = ml._features(frame[[*NAMES, "target"]], "target")
    assert {"feature": "seller_prior_late_rate", "reason": "post-outcome field; unavailable at order time"} in excluded


def test_inconsistent_outcomes_are_rejected(data):
    cohort, tables, _ = data
    bad = cohort.copy()
    bad.loc[5, "outcome_available_date"] = pd.NaT
    with pytest.raises(ValueError, match="all present or all missing"):
        build_features(bad, tables)
