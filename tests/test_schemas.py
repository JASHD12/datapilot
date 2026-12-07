import pandas as pd
import pytest

from datapilot.data import demo_frame
from datapilot.schemas import validate_orders


def test_demo_frame_satisfies_contract():
    assert len(validate_orders(demo_frame())) == 1400


def test_generic_csv_passes_untouched_columns():
    frame = pd.DataFrame({"x": [1, 2], "y": ["a", "b"]})
    assert list(validate_orders(frame).columns) == ["x", "y"]


@pytest.mark.parametrize(
    ("column", "value"),
    [("order_value", -5.0), ("delivery_late", 2), ("review_rating", 9), ("promised_days", 4000)],
)
def test_violations_are_reported_readably(column, value):
    frame = demo_frame().head(10)
    frame.loc[3, column] = value
    with pytest.raises(ValueError, match="Data contract violated"):
        validate_orders(frame)


def test_outcome_before_purchase_is_rejected():
    frame = demo_frame().head(10)
    frame.loc[2, "outcome_available_date"] = frame.loc[2, "purchase_date"] - pd.Timedelta(days=1)
    with pytest.raises(ValueError, match="must not precede"):
        validate_orders(frame)


def test_duplicate_order_ids_rejected():
    frame = demo_frame().head(10)
    frame.loc[1, "order_id"] = frame.loc[0, "order_id"]
    with pytest.raises(ValueError, match="Data contract violated"):
        validate_orders(frame)
