"""The mart builder on a synthetic Olist-format archive: small cells merge, no identifiers, loadable."""

import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pytest

from datapilot.analyst.marts import MIN_CELL, load_marts

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_marts", ROOT / "scripts" / "build_marts.py")
build_marts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_marts)


def archive(path: Path) -> Path:
    orders, items, customers = [], [], []
    states = ["SP"] * 120 + ["RJ"] * 40 + ["AC"] * 5 + ["RR"] * 4
    for i, state in enumerate(states):
        day = pd.Timestamp("2018-01-01") + pd.Timedelta(days=i % 200)
        late = i % 7 == 0
        orders.append(
            {
                "order_id": f"o{i}",
                "customer_id": f"c{i}",
                "order_status": "delivered",
                "order_purchase_timestamp": day,
                "order_estimated_delivery_date": day + pd.Timedelta(days=10),
                "order_delivered_customer_date": day + pd.Timedelta(days=12 if late else 6),
            }
        )
        items.append(
            {
                "order_id": f"o{i}",
                "order_item_id": 1,
                "product_id": "p1",
                "seller_id": f"s{i % 3}",
                "price": 50 + i,
                "freight_value": 10,
            }
        )
        customers.append({"customer_id": f"c{i}", "customer_zip_code_prefix": 1000 + i, "customer_state": state})
    frames = {
        "olist_orders_dataset.csv": pd.DataFrame(orders),
        "olist_order_items_dataset.csv": pd.DataFrame(items),
        "olist_products_dataset.csv": pd.DataFrame([{"product_id": "p1", "product_category_name": "livros"}]),
        "olist_customers_dataset.csv": pd.DataFrame(customers),
        "olist_sellers_dataset.csv": pd.DataFrame(
            [{"seller_id": f"s{k}", "seller_zip_code_prefix": 2000 + k, "seller_state": "SP"} for k in range(3)]
        ),
        "olist_order_reviews_dataset.csv": pd.DataFrame(
            [{"order_id": f"o{i}", "review_score": 1 + i % 5} for i in range(len(states))]
        ),
    }
    with ZipFile(path, "w") as zf:
        for name, frame in frames.items():
            zf.writestr(name, frame.to_csv(index=False))
    return path


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    path = archive(tmp_path_factory.mktemp("olist") / "olist.zip")
    frame, sha = build_marts.cohort(path, pd.Timestamp("2018-05-01T00:00:00+00:00"))
    return build_marts.build(frame, sha, "2018-05-01T00:00:00+00:00"), sha


def test_small_cells_merge_and_no_cell_is_below_the_minimum(built):
    data, _ = built
    states = {
        (r["split"], r["customer_state"]): r["orders"] for r in data["tables"]["late_by_customer_state_v1"]["rows"]
    }
    assert ("all", "AC") not in states and ("all", "RR") not in states
    assert states[("all", "SP")] == 120 and states[("all", "RJ")] == 40
    assert all(r["orders"] >= MIN_CELL for t in data["tables"].values() for r in t["rows"])
    assert data["suppressed_orders"]["late_by_customer_state_v1"] > 0  # AC + RR (9) is still below 20


def test_no_identifiers_and_splits_add_up(built):
    data, _ = built
    text = json.dumps(data)
    assert '"o1"' not in text and "customer_id" not in text and "seller_id" not in text
    rows = data["tables"]["late_by_weekday_v1"]["rows"]
    total = {s: sum(r["orders"] for r in rows if r["split"] == s) for s in ("train_period", "holdout", "all")}
    assert total["all"] == total["train_period"] + total["holdout"]
    late = data["tables"]["late_by_promise_bucket_v1"]["rows"]
    assert all(0 <= r["late_rate"] <= 1 for r in late)


def test_output_is_accepted_by_the_service_loader(built, tmp_path):
    data, sha = built
    (tmp_path / "analyst-marts.json").write_text(json.dumps(data))
    marts = load_marts(tmp_path, sha)
    assert marts.available and len(marts.names) == 7
    assert not load_marts(tmp_path, "0" * 64).available
