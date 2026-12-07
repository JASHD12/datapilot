"""Declarative data contracts for order frames (pandera).

Checks apply to the columns that are present, so generic CSV uploads still work,
while recognised order columns must satisfy basic physical and logical rules.
"""

from __future__ import annotations

import pandas as pd
import pandera.pandas as pa
from pandera.errors import SchemaErrors

ORDER_SCHEMA = pa.DataFrameSchema(
    {
        "order_id": pa.Column(str, nullable=False, unique=True, required=False),
        "purchase_date": pa.Column("datetime64[ns]", nullable=False, coerce=True, required=False),
        "order_value": pa.Column(float, pa.Check.ge(0), nullable=True, coerce=True, required=False),
        "freight_value": pa.Column(float, pa.Check.ge(0), nullable=True, coerce=True, required=False),
        "distance_km": pa.Column(float, pa.Check.in_range(0, 20_000), nullable=True, coerce=True, required=False),
        "promised_days": pa.Column(float, pa.Check.in_range(0, 365), nullable=True, coerce=True, required=False),
        "items_count": pa.Column(float, pa.Check.ge(0), nullable=True, coerce=True, required=False),
        "delivery_days": pa.Column(float, pa.Check.ge(0), nullable=True, coerce=True, required=False),
        "delivery_late": pa.Column(float, pa.Check.isin([0, 1]), nullable=True, coerce=True, required=False),
        "review_rating": pa.Column(float, pa.Check.in_range(1, 5), nullable=True, coerce=True, required=False),
    },
    checks=[
        pa.Check(
            lambda df: (
                (df["outcome_available_date"] >= df["purchase_date"]) | df["outcome_available_date"].isna()
                if {"outcome_available_date", "purchase_date"} <= set(df.columns)
                else pd.Series(True, index=df.index)
            ),
            error="outcome_available_date must not precede purchase_date",
        ),
    ],
    strict=False,
    coerce=False,
)


def _applicable(frame: pd.DataFrame) -> pa.DataFrameSchema:
    """Restrict the schema to recognised columns and coerce only where it is safe."""
    columns = {name: col for name, col in ORDER_SCHEMA.columns.items() if name in frame.columns}
    return pa.DataFrameSchema(columns, checks=ORDER_SCHEMA.checks, strict=False)


def validate_orders(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a validated copy or raise ``ValueError`` with a readable summary."""
    work = frame.copy()
    if "outcome_available_date" in work:
        work["outcome_available_date"] = pd.to_datetime(work["outcome_available_date"], errors="coerce")
    try:
        return _applicable(work).validate(work, lazy=True)
    except SchemaErrors as exc:
        cases = exc.failure_cases
        lines = [f"{row.column}: {row.check} (e.g. {row.failure_case!r})" for row in cases.head(5).itertuples()]
        extra = f" (+{len(cases) - 5} more)" if len(cases) > 5 else ""
        raise ValueError("Data contract violated: " + "; ".join(lines) + extra) from exc
