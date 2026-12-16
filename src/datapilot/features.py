"""Point-in-time delivery features for the v2 experiment (see docs/EXPERIMENT_PROTOCOL.md).

Every feature is registered with the moment it becomes known. Order-time
features come from the order itself and static reference tables. History
features for an order purchased at time t use only outcomes whose
``outcome_available_date`` is strictly before t, and only purchases strictly
before t. ``tests/test_features.py`` checks this by recomputing features on data
truncated at t.

Input is the cohort from ``olist.load_olist_zip`` plus the raw tables from
``olist.load_olist_tables``. A cohort row whose outcome is not known yet (all of
``delivery_late``, ``delivery_days`` and ``outcome_available_date`` missing)
counts as a purchase and as open backlog, never as an outcome.
"""

from __future__ import annotations

from dataclasses import dataclass

import duckdb
import numpy as np
import pandas as pd

SMOOTHING = 20.0
TRAILING_DAYS = 30

# Brazilian national holidays and Black Friday, 2016-2018 (the archive's range).
HOLIDAYS = pd.to_datetime(
    [
        f"{year}-{md}"
        for year in (2016, 2017, 2018, 2019)
        for md in ("01-01", "04-21", "05-01", "09-07", "10-12", "11-02", "11-15", "12-25")
    ]
    + [
        "2016-02-09",  # Carnival
        "2017-02-28",
        "2018-02-13",
        "2016-03-25",  # Good Friday
        "2017-04-14",
        "2018-03-30",
        "2016-05-26",  # Corpus Christi
        "2017-06-15",
        "2018-05-31",
        "2016-11-25",  # Black Friday
        "2017-11-24",
        "2018-11-23",
    ]
).sort_values()


@dataclass(frozen=True)
class Feature:
    name: str
    available: str  # "order_time" or "as_of_purchase"
    kind: str  # "numeric" or "categorical"
    description: str


REGISTRY: tuple[Feature, ...] = (
    Feature("promised_days", "order_time", "numeric", "Days from purchase to the promised delivery date"),
    Feature("freight_value", "order_time", "numeric", "Freight charged, BRL"),
    Feature("order_value", "order_time", "numeric", "Item prices, BRL, excluding freight"),
    Feature("items_count", "order_time", "numeric", "Items in the order"),
    Feature("freight_ratio", "order_time", "numeric", "Freight divided by item value"),
    Feature("weight_g", "order_time", "numeric", "Summed product weight from the product catalogue"),
    Feature("volume_cm3", "order_time", "numeric", "Summed product volume from the product catalogue"),
    Feature("category", "order_time", "categorical", "Product category, or (multiple)"),
    Feature("customer_state", "order_time", "categorical", "Customer state"),
    Feature("seller_state", "order_time", "categorical", "Seller state, or (multiple)"),
    Feature("distance_km", "order_time", "numeric", "Great-circle distance between zip-prefix centroids"),
    Feature("purchase_hour", "order_time", "numeric", "Hour of purchase"),
    Feature("purchase_weekday", "order_time", "categorical", "Day of week of purchase"),
    Feature("days_to_holiday", "order_time", "numeric", "Days from purchase to the next national holiday"),
    Feature("payment_type", "order_time", "categorical", "Payment type with the largest value"),
    Feature("seller_prior_orders", "as_of_purchase", "numeric", "Seller's purchases strictly before this one"),
    Feature("seller_open_backlog", "as_of_purchase", "numeric", "Seller's earlier orders not yet delivered"),
    Feature("seller_prior_outcomes", "as_of_purchase", "numeric", "Seller's orders delivered before this purchase"),
    Feature("seller_prior_late_rate", "as_of_purchase", "numeric", "Smoothed late share of those deliveries"),
    Feature("seller_prior_mean_days", "as_of_purchase", "numeric", "Mean delivery days of those deliveries"),
    Feature(
        "route_prior_late_rate", "as_of_purchase", "numeric", "Smoothed late share, same seller and customer state"
    ),
    Feature("category_prior_late_rate", "as_of_purchase", "numeric", "Smoothed late share, same category"),
    Feature("platform_trailing_late_rate", "as_of_purchase", "numeric", "Late share of deliveries in the last 30 days"),
)
NAMES = tuple(f.name for f in REGISTRY)
CATEGORICAL = tuple(f.name for f in REGISTRY if f.kind == "categorical")
NUMERIC = tuple(f.name for f in REGISTRY if f.kind == "numeric")


def _order_time(cohort: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    con = duckdb.connect()
    con.execute("SET threads=1")
    orders = tables["orders"][["order_id", "customer_id"]].drop_duplicates("order_id")
    items = tables["items"][["order_id", "product_id", "seller_id"]]
    products = tables["products"].reindex(
        columns=["product_id", "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"]
    )
    customers = tables["customers"][["customer_id", "customer_zip_code_prefix", "customer_state"]]
    sellers = tables["sellers"][["seller_id", "seller_zip_code_prefix", "seller_state"]]
    payments = tables["payments"][["order_id", "payment_type", "payment_value"]]
    geo = tables.get("geolocation")
    if geo is None:
        geo = pd.DataFrame({"geolocation_zip_code_prefix": [], "geolocation_lat": [], "geolocation_lng": []})
    base = cohort[
        ["order_id", "purchase_date", "promised_days", "freight_value", "order_value", "items_count", "category"]
    ]
    for name, frame in {
        "base": base,
        "orders": orders,
        "items": items,
        "products": products,
        "customers": customers,
        "sellers": sellers,
        "payments": payments,
        "geo": geo[["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"]],
    }.items():
        con.register(name, frame)
    out = con.execute(
        """
        WITH centroid AS (
            SELECT geolocation_zip_code_prefix AS zip, avg(geolocation_lat) AS lat, avg(geolocation_lng) AS lng
            FROM geo GROUP BY 1
        ),
        per_order AS (
            SELECT i.order_id,
                   sum(p.product_weight_g) AS weight_g,
                   sum(p.product_length_cm * p.product_height_cm * p.product_width_cm) AS volume_cm3,
                   CASE WHEN count(DISTINCT s.seller_state) = 1 THEN any_value(s.seller_state)
                        ELSE '(multiple)' END AS seller_state,
                   CASE WHEN count(DISTINCT i.seller_id) = 1 THEN any_value(s.seller_zip_code_prefix) END AS seller_zip
            FROM items i
            LEFT JOIN products p USING (product_id)
            LEFT JOIN sellers s USING (seller_id)
            GROUP BY 1
        ),
        pay AS (
            SELECT order_id, arg_max(payment_type, payment_value) AS payment_type FROM payments GROUP BY 1
        )
        SELECT b.order_id,
               b.freight_value / nullif(b.order_value, 0) AS freight_ratio,
               po.weight_g, po.volume_cm3,
               c.customer_state, po.seller_state,
               2 * 6371 * asin(sqrt(
                   pow(sin(radians(sc.lat - cc.lat) / 2), 2)
                   + cos(radians(cc.lat)) * cos(radians(sc.lat)) * pow(sin(radians(sc.lng - cc.lng) / 2), 2)
               )) AS distance_km,
               pay.payment_type
        FROM base b
        LEFT JOIN orders o USING (order_id)
        LEFT JOIN customers c USING (customer_id)
        LEFT JOIN per_order po USING (order_id)
        LEFT JOIN pay USING (order_id)
        LEFT JOIN centroid cc ON cc.zip = c.customer_zip_code_prefix
        LEFT JOIN centroid sc ON sc.zip = po.seller_zip
        """
    ).df()
    con.close()
    frame = base.merge(out, on="order_id", how="left", validate="one_to_one")
    when = pd.to_datetime(frame["purchase_date"])
    frame["purchase_hour"] = when.dt.hour
    frame["purchase_weekday"] = when.dt.day_name()
    nxt = np.searchsorted(HOLIDAYS.values, when.dt.normalize().values, side="left")
    nxt = np.minimum(nxt, len(HOLIDAYS) - 1)
    frame["days_to_holiday"] = (HOLIDAYS.values[nxt] - when.dt.normalize().values) / np.timedelta64(1, "D")
    return frame


def _history(cohort: pd.DataFrame, seller_state: pd.Series, customer_state: pd.Series) -> pd.DataFrame:
    """As-of aggregates with strict inequalities: an event at exactly the purchase time is not yet known."""
    con = duckdb.connect()
    con.execute("SET threads=1")
    seller = cohort["seller_id"].where(cohort["seller_id"] != "(multiple)")
    category = cohort["category"].where(cohort["category"] != "(multiple)")
    rows = pd.DataFrame(
        {
            "order_id": cohort["order_id"],
            "t": pd.to_datetime(cohort["purchase_date"]),
            "done": pd.to_datetime(cohort["outcome_available_date"]),
            "late": cohort["delivery_late"].astype(float),
            "days": cohort["delivery_days"].astype(float),
            "seller": seller,
            "route": seller_state.fillna("?") + ">" + customer_state.fillna("?"),
            "category": category,
            "all": "all",
        }
    )
    con.register("r", rows)
    con.execute(
        """
        CREATE TABLE outcomes AS
        SELECT seller, route, category, "all", done, late, days FROM r WHERE done IS NOT NULL
        """
    )

    def asof(group: str, events: str, cols: str, time_col: str, shift: str = "") -> pd.DataFrame:
        # Cumulative sums per group, then the latest event strictly before the purchase time.
        cumulative = ", ".join(
            f"sum({c}) OVER (PARTITION BY {group} ORDER BY {time_col} ROWS UNBOUNDED PRECEDING) AS cum_{c}"
            for c in cols.split()
        )
        picked = ", ".join(f"e.cum_{c} AS {c}" for c in cols.split())
        return con.execute(
            f"""
            WITH ev AS (
                SELECT {group} AS g, {time_col} AS et, {cumulative}
                FROM {events} WHERE {group} IS NOT NULL
            ),
            last_per_time AS (
                SELECT g, et, {", ".join(f"max(cum_{c}) AS cum_{c}" for c in cols.split())} FROM ev GROUP BY g, et
            )
            SELECT r.order_id, {picked}
            FROM r ASOF LEFT JOIN last_per_time e ON r.{group} = e.g AND r.t{shift} > e.et
            """
        ).df()

    con.execute("CREATE TABLE purchases AS SELECT seller, t, 1 AS one FROM r")
    con.execute("ALTER TABLE outcomes ADD COLUMN one INTEGER DEFAULT 1")
    seller_purchases = asof("seller", "purchases", "one", "t").rename(columns={"one": "seller_prior_orders"})
    seller_out = asof("seller", "outcomes", "one late days", "done")
    route_out = asof("route", "outcomes", "one late", "done")
    category_out = asof("category", "outcomes", "one late", "done")
    platform = asof('"all"', "outcomes", "one late", "done")
    trailing = asof('"all"', "outcomes", "one late", "done", shift=f" - INTERVAL {TRAILING_DAYS} DAY")
    con.close()

    def by_id(frame: pd.DataFrame) -> pd.DataFrame:
        return frame.set_index("order_id").reindex(cohort["order_id"])

    sp, so, ro, co, pl, tr = (
        by_id(f) for f in (seller_purchases, seller_out, route_out, category_out, platform, trailing)
    )
    prior = (pl["late"] / pl["one"]).to_numpy()

    def smoothed(group: pd.DataFrame) -> np.ndarray:
        n = group["one"].fillna(0).to_numpy()
        late = group["late"].fillna(0).to_numpy()
        with np.errstate(invalid="ignore", divide="ignore"):
            return (late + SMOOTHING * prior) / (n + SMOOTHING)

    has_seller = seller.notna().to_numpy()
    prior_orders = np.where(has_seller, sp["seller_prior_orders"].fillna(0).to_numpy(), np.nan)
    prior_outcomes = np.where(has_seller, so["one"].fillna(0).to_numpy(), np.nan)
    with np.errstate(invalid="ignore", divide="ignore"):
        mean_days = so["days"].to_numpy() / so["one"].to_numpy()
        trailing_rate = (pl["late"].fillna(0).to_numpy() - tr["late"].fillna(0).to_numpy()) / (
            pl["one"].fillna(0).to_numpy() - tr["one"].fillna(0).to_numpy()
        )
    return pd.DataFrame(
        {
            "order_id": cohort["order_id"].to_numpy(),
            "seller_prior_orders": prior_orders,
            "seller_open_backlog": prior_orders - prior_outcomes,
            "seller_prior_outcomes": prior_outcomes,
            "seller_prior_late_rate": np.where(has_seller, smoothed(so), np.nan),
            "seller_prior_mean_days": np.where(has_seller, mean_days, np.nan),
            "route_prior_late_rate": smoothed(ro),
            "category_prior_late_rate": np.where(category.notna().to_numpy(), smoothed(co), np.nan),
            "platform_trailing_late_rate": trailing_rate,
        }
    )


def build_features(cohort: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per cohort order: order_id, purchase_date and every registered feature, in REGISTRY order."""
    required = {"order_id", "purchase_date", "outcome_available_date", "delivery_late", "delivery_days", "seller_id"}
    missing = required.difference(cohort.columns)
    if missing:
        raise ValueError(f"Cohort is missing columns: {', '.join(sorted(missing))}.")
    pending = cohort["outcome_available_date"].isna()
    if (cohort.loc[pending, ["delivery_late", "delivery_days"]].notna().any(axis=None)) or (
        cohort.loc[~pending, "delivery_late"].isna().any()
    ):
        raise ValueError("Outcome columns must be all present or all missing for each order.")
    cohort = cohort.reset_index(drop=True)
    order_time = _order_time(cohort, tables)
    history = _history(cohort, order_time["seller_state"], order_time["customer_state"])
    frame = order_time.merge(history, on="order_id", how="left", validate="one_to_one")
    return frame[["order_id", "purchase_date", *NAMES]]


def truncate_at(cohort: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """What the platform knew at ``cutoff``: earlier purchases, with outcomes only if delivered before it."""
    known = cohort.loc[pd.to_datetime(cohort["purchase_date"]) < cutoff].copy()
    unknown = ~(pd.to_datetime(known["outcome_available_date"]) < cutoff)
    known.loc[unknown, ["delivery_late", "delivery_days"]] = np.nan
    known.loc[unknown, "outcome_available_date"] = pd.NaT
    return known.reset_index(drop=True)
