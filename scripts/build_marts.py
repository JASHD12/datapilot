"""Build the public aggregate marts that guarded SQL may query.

Reads the recorded Olist archive, keeps the published delivered-order cohort
(``load_olist_zip``), and writes ``frontend/analyst-marts.json`` with seven
tables. No identifiers are kept. Every cell covers at least ``MIN_CELL``
orders: smaller cells merge into ``other`` and a merged cell that is still too
small is dropped and counted as suppressed. A ``split`` column separates the
training period (purchases before the published cutoff), the holdout and all.

The service serves marts only when ``archive_sha256`` equals the snapshot's,
so a build from another download is refused unless ``--allow-other-archive``
is given, and even then the service will not load it.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from datapilot.analyst.marts import MART_FILE, MIN_CELL, content_digest  # noqa: E402
from datapilot.olist import load_olist_tables, load_olist_zip  # noqa: E402

VERSION = "marts-v1"
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
PROMISE_BUCKETS = [
    (0, 7, "0-7 days"),
    (8, 14, "8-14 days"),
    (15, 21, "15-21 days"),
    (22, 28, "22-28 days"),
    (29, 35, "29-35 days"),
    (36, 10_000, "36+ days"),
]
DELAY_BUCKETS = [
    (-10_000, -8, "8+ days early"),
    (-7, -1, "1-7 days early"),
    (0, 0, "on the promised day"),
    (1, 3, "1-3 days late"),
    (4, 7, "4-7 days late"),
    (8, 10_000, "8+ days late"),
]
COUNT = {
    "orders": {"type": "integer", "description": "Delivered orders in the cell (at least 20)"},
    "late_orders": {"type": "integer", "description": "Orders delivered on a later calendar date than promised"},
}
SPLIT = {
    "split": {"type": "string", "description": "train_period (purchased before the published cutoff), holdout or all"}
}


def snapshot() -> dict:
    return json.loads((ROOT / "frontend" / "olist-snapshot.json").read_text())


def cohort(archive: Path, cutoff: pd.Timestamp) -> tuple[pd.DataFrame, str]:
    """The published cohort plus customer and seller states. Identifiers are dropped before return."""
    frame = load_olist_zip(archive)
    source = frame.attrs["source"]
    tables = load_olist_tables(archive, ("orders", "items", "customers", "sellers"))
    missing = {"orders", "items", "customers", "sellers"} - set(tables)
    if missing:
        raise ValueError(f"The archive lacks {sorted(missing)}.")
    customer = tables["orders"][["order_id", "customer_id"]].merge(
        tables["customers"][["customer_id", "customer_state"]], on="customer_id", how="left", validate="many_to_one"
    )
    sellers = tables["items"][["order_id", "seller_id"]].merge(
        tables["sellers"][["seller_id", "seller_state"]], on="seller_id", how="left", validate="many_to_one"
    )
    seller_state = sellers.groupby("order_id")["seller_state"].agg(
        lambda s: s.dropna().iloc[0] if s.dropna().nunique() == 1 else "(multiple)"
    )
    frame = frame.merge(customer[["order_id", "customer_state"]], on="order_id", how="left", validate="one_to_one")
    frame["seller_state"] = frame["order_id"].map(seller_state).fillna("(unknown)")
    frame["customer_state"] = frame["customer_state"].fillna("(unknown)")
    purchase = pd.to_datetime(frame["purchase_date"])
    delivered = (purchase + pd.to_timedelta(frame["delivery_days"], unit="D")).dt.normalize()
    promised = (purchase + pd.to_timedelta(frame["promised_days"], unit="D")).dt.normalize()
    frame["days_vs_promise"] = (delivered - promised).dt.days
    frame["promised_whole_days"] = (promised - purchase.dt.normalize()).dt.days
    naive_cutoff = cutoff.tz_localize(None) if cutoff.tzinfo else cutoff
    frame["split"] = (purchase < naive_cutoff).map({True: "train_period", False: "holdout"})
    frame["month"] = purchase.dt.to_period("M").dt.to_timestamp().dt.date.astype(str)
    frame["weekday"] = purchase.dt.day_of_week.map(dict(enumerate(WEEKDAYS)))
    frame["category"] = frame["category"].fillna("(unknown)").astype(str)
    keep = [
        "split",
        "month",
        "weekday",
        "category",
        "customer_state",
        "seller_state",
        "delivery_late",
        "delivery_days",
        "promised_days",
        "promised_whole_days",
        "days_vs_promise",
        "review_rating",
    ]
    return frame[[c for c in keep if c in frame]].copy(), source["archive_sha256"]


def _bucket(value: int, buckets: list[tuple[int, int, str]]) -> tuple[int, str]:
    for i, (low, high, label) in enumerate(buckets):
        if low <= value <= high:
            return i, label
    raise ValueError(f"No bucket for {value}")


def with_all(frame: pd.DataFrame) -> pd.DataFrame:
    return pd.concat([frame, frame.assign(split="all")], ignore_index=True)


def counts(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    return (
        with_all(frame)
        .groupby(["split", *keys], sort=True)
        .agg(orders=("delivery_late", "size"), late_orders=("delivery_late", "sum"))
        .reset_index()
    )


def merge_small(table: pd.DataFrame, keys: list[str], suppressed: dict, name: str) -> pd.DataFrame:
    """Cells under MIN_CELL merge into 'other' per split; an 'other' still under MIN_CELL is dropped."""
    small = table["orders"] < MIN_CELL
    big = table.loc[~small]
    other = table.loc[small].groupby("split", sort=True)[["orders", "late_orders"]].sum().reset_index()
    for key in keys:
        other[key] = "other"
    for column in big.columns:
        if column not in other:
            other[column] = -1  # integer sort keys of merged cells
    dropped = other.loc[other["orders"] < MIN_CELL]
    suppressed[name] = int(dropped["orders"].sum())
    other = other.loc[other["orders"] >= MIN_CELL]
    return pd.concat([big, other[big.columns]], ignore_index=True)


def records(table: pd.DataFrame, columns: dict) -> list[dict]:
    rows = []
    for row in table[list(columns)].to_dict("records"):
        clean = {}
        for column, meta in columns.items():
            value = row[column]
            if meta["type"] == "integer":
                value = int(value)
            elif meta["type"] == "number":
                value = None if pd.isna(value) else round(float(value), 4)
            else:
                value = str(value)
            clean[column] = value
        rows.append(clean)
    return rows


def build(frame: pd.DataFrame, archive_sha256: str, cutoff: str) -> dict:
    suppressed: dict[str, int] = {}
    tables: dict[str, dict] = {}

    def add(name, description, keys, columns, table, examples):
        table = merge_small(table, keys, suppressed, name) if keys else table
        if "late_orders" in table and "orders" in table:
            table = table.assign(late_rate=table["late_orders"] / table["orders"])
            columns = {**columns, "late_rate": {"type": "number", "description": "late_orders / orders"}}
        sort = [c for c in ["split", *keys] if c in table]
        tables[name] = {
            "description": description,
            "columns": columns,
            "rows": records(table.sort_values(sort, kind="stable"), columns),
            "examples": examples,
        }

    month = counts(frame, ["month"])
    dropped = month.loc[month["orders"] < MIN_CELL]
    suppressed["orders_by_month_v1"] = int(dropped["orders"].sum())
    month = month.loc[month["orders"] >= MIN_CELL]
    tables["orders_by_month_v1"] = {
        "description": "Delivered orders and late deliveries by purchase month. Months under 20 orders are omitted.",
        "columns": {
            **SPLIT,
            "month": {"type": "date", "description": "First day of the purchase month"},
            **COUNT,
            "late_rate": {"type": "number", "description": "late_orders / orders"},
        },
        "rows": records(
            month.assign(late_rate=month["late_orders"] / month["orders"]),
            {**SPLIT, "month": {"type": "date"}, **COUNT, "late_rate": {"type": "number"}},
        ),
        "examples": ["How did the late rate change by month?"],
    }
    add(
        "late_by_customer_state_v1",
        "Late deliveries by customer state (two-letter code).",
        ["customer_state"],
        {**SPLIT, "customer_state": {"type": "string", "description": "Customer state code or other"}, **COUNT},
        counts(frame, ["customer_state"]),
        ["Which customer states have the highest late rate?"],
    )
    add(
        "late_by_category_v1",
        "Late deliveries by product category (original Portuguese names).",
        ["category"],
        {**SPLIT, "category": {"type": "string", "description": "Product category, (multiple) or other"}, **COUNT},
        counts(frame, ["category"]),
        ["Which product categories are most often late?"],
    )
    promise = frame.assign(
        promise_bucket=frame["promised_whole_days"].map(lambda d: _bucket(int(d), PROMISE_BUCKETS)[1]),
        bucket_order=frame["promised_whole_days"].map(lambda d: _bucket(int(d), PROMISE_BUCKETS)[0]),
    )
    add(
        "late_by_promise_bucket_v1",
        "Late deliveries by the promised delivery window at purchase.",
        ["promise_bucket"],
        {
            **SPLIT,
            "promise_bucket": {"type": "string", "description": "Promised days from purchase"},
            "bucket_order": {"type": "integer", "description": "Sort key, shortest window first"},
            **COUNT,
        },
        counts(promise, ["bucket_order", "promise_bucket"]),
        ["Are short delivery promises late more often?"],
    )
    add(
        "late_by_weekday_v1",
        "Late deliveries by purchase weekday.",
        ["weekday"],
        {**SPLIT, "weekday": {"type": "string", "description": "Purchase weekday"}, **COUNT},
        counts(frame, ["weekday"]),
        ["Which purchase weekday has the most late deliveries?"],
    )
    route = frame.assign(route=frame["seller_state"] + " to " + frame["customer_state"])
    add(
        "late_by_route_v1",
        "Late deliveries by seller state to customer state.",
        ["route"],
        {**SPLIT, "route": {"type": "string", "description": "Seller state to customer state, or other"}, **COUNT},
        counts(route, ["route"]),
        ["Which seller-to-customer routes are late most often?"],
    )
    reviewed = frame.loc[frame["review_rating"].notna()].copy() if "review_rating" in frame else frame.iloc[0:0]
    reviewed["delay_bucket"] = reviewed["days_vs_promise"].map(lambda d: _bucket(int(d), DELAY_BUCKETS)[1])
    reviewed["bucket_order"] = reviewed["days_vs_promise"].map(lambda d: _bucket(int(d), DELAY_BUCKETS)[0])
    reviews = (
        with_all(reviewed)
        .groupby(["split", "bucket_order", "delay_bucket"], sort=True)
        .agg(
            orders=("review_rating", "size"),
            mean_review_score=("review_rating", "mean"),
            low_score_share=("review_rating", lambda s: float((s <= 2).mean())),
        )
        .reset_index()
    )
    small = reviews["orders"] < MIN_CELL
    suppressed["reviews_by_delay_v1"] = int(reviews.loc[small, "orders"].sum())
    reviews = reviews.loc[~small]
    columns = {
        **SPLIT,
        "delay_bucket": {"type": "string", "description": "Delivery date relative to the promised date"},
        "bucket_order": {"type": "integer", "description": "Sort key, earliest first"},
        "orders": {"type": "integer", "description": "Delivered orders with a valid review (at least 20)"},
        "mean_review_score": {"type": "number", "description": "Mean first review score, 1 to 5"},
        "low_score_share": {"type": "number", "description": "Share of reviews scored 1 or 2"},
    }
    tables["reviews_by_delay_v1"] = {
        "description": "Review scores by delivery date relative to the promise. Association only, not an effect.",
        "columns": columns,
        "rows": records(reviews, columns),
        "examples": ["How do review scores change when deliveries are late?"],
    }
    return {
        "schema": 1,
        "version": VERSION,
        "built_at": datetime.now(UTC).date().isoformat(),
        "archive_sha256": archive_sha256,
        "cutoff": cutoff,
        "min_cell": MIN_CELL,
        "suppressed_orders": suppressed,
        "tables": tables,
        "content_sha256": content_digest(tables),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", type=Path, required=True, help="Olist archive (Kaggle download)")
    parser.add_argument("--out", type=Path, default=ROOT / "frontend" / MART_FILE)
    parser.add_argument(
        "--allow-other-archive",
        action="store_true",
        help="Dry run on another download. The service will not load the result.",
    )
    parser.add_argument("--check", action="store_true", help="Rebuild and compare tables with --out")
    args = parser.parse_args()
    snap = snapshot()
    cutoff = snap["browser_models"]["classification"]["cutoff"]
    frame, archive_sha256 = cohort(args.zip, pd.Timestamp(cutoff))
    if archive_sha256 != snap["source"]["archive_sha256"] and not args.allow_other_archive:
        raise SystemExit(
            "This archive is not the recorded Olist release. Use the archive pinned in olist-snapshot.json."
        )
    if len(frame) != snap["source"]["eligible_orders"] and not args.allow_other_archive:
        raise SystemExit("Eligible order count differs from the published snapshot.")
    data = build(frame, archive_sha256, cutoff)
    if args.check:
        saved = json.loads(args.out.read_text())
        if saved.get("content_sha256") != data["content_sha256"]:
            raise SystemExit("Stale marts: rebuild with scripts/build_marts.py.")
        print(json.dumps({"checked": True, "content_sha256": data["content_sha256"]}))
        return
    args.out.write_text(json.dumps(data, indent=1, ensure_ascii=False, allow_nan=False) + "\n")
    print(
        json.dumps(
            {
                "tables": {k: len(v["rows"]) for k, v in data["tables"].items()},
                "suppressed_orders": data["suppressed_orders"],
                "content_sha256": data["content_sha256"],
            }
        )
    )


if __name__ == "__main__":
    main()
