"""Aggregate marts and the guarded SQL tool."""

import json

import pytest

from conftest import ARCHIVE, synthetic_marts, write_marts
from datapilot.agent.sql_guard import SqlRejected
from datapilot.analyst.marts import load_marts
from datapilot.analyst.tools import Study


def test_shipped_placeholder_is_unavailable(tmp_path):
    (tmp_path / "analyst-marts.json").write_text(json.dumps({"schema": 1, "status": "not_built"}))
    marts = load_marts(tmp_path, ARCHIVE)
    assert not marts.available and marts.names == [] and marts.schema_card()["tables"] == []
    assert not load_marts(tmp_path / "missing", ARCHIVE).available


def test_marts_from_another_release_are_not_served(tmp_path):
    write_marts(tmp_path, archive="0" * 64)
    marts = load_marts(tmp_path, ARCHIVE)
    assert not marts.available and "different data release" in marts.reason


def test_digest_and_schema_are_enforced(tmp_path):
    data = write_marts(tmp_path)
    data["tables"]["orders_by_month_v1"]["rows"][0]["orders"] = 999
    (tmp_path / "analyst-marts.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="digest"):
        load_marts(tmp_path, ARCHIVE)
    small = synthetic_marts()
    small["orders_by_month_v1"]["rows"][0]["orders"] = 5
    write_marts(tmp_path, tables=small)
    with pytest.raises(ValueError, match="minimum"):
        load_marts(tmp_path, ARCHIVE)
    bad = synthetic_marts()
    bad["Orders; DROP"] = bad.pop("orders_by_month_v1")
    write_marts(tmp_path, tables=bad)
    with pytest.raises(ValueError, match="Invalid mart name"):
        load_marts(tmp_path, ARCHIVE)


def test_schema_card_lists_tables_and_provenance(tmp_path):
    write_marts(tmp_path)
    card = load_marts(tmp_path, ARCHIVE).schema_card()
    assert card["available"] and card["provenance"]["archive_sha256"] == ARCHIVE
    names = [t["name"] for t in card["tables"]]
    assert names == ["late_by_customer_state_v1", "orders_by_month_v1"]
    assert {c["name"] for c in card["tables"][0]["columns"]} >= {"customer_state", "orders"}


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    import shutil

    from conftest import ROOT

    frontend = tmp_path_factory.mktemp("marts") / "frontend"
    shutil.copytree(ROOT / "frontend", frontend)
    write_marts(frontend)
    return Study(frontend)


def test_guarded_query_answers_from_marts(study):
    out = study.guarded_query(
        "SELECT customer_state, late_orders * 1.0 / orders AS late_rate FROM late_by_customer_state_v1 "
        "WHERE split = 'all' ORDER BY late_rate DESC"
    )
    assert out["table"]["columns"] == ["customer_state", "late_rate"]
    assert out["table"]["rows"][0]["customer_state"] == "RJ"
    assert out["trace"]["name"] == "query_aggregate_marts" and "LIMIT" in out["trace"]["sql"].upper()
    assert out["citations"][0]["id"] == "mart:late_by_customer_state_v1"
    assert out["chart"] and out["chart"]["type"] == "bar"
    months = study.guarded_query("SELECT month, orders FROM orders_by_month_v1 ORDER BY month")
    assert months["chart"]["type"] == "line" and months["table"]["rows"][0]["month"] == "2018-01-01"


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM queue_v1",
        "SELECT * FROM sample_v1",
        "DELETE FROM orders_by_month_v1",
        "SELECT * FROM read_csv('x.csv')",
        "SELECT 1; SELECT 2",
        "COPY orders_by_month_v1 TO 'out.csv'",
        "SELECT 1",
        "SELECT count(*) FROM queue_v1 WHERE (WITH queue_v1 AS (SELECT 1 AS x) SELECT count(*) FROM queue_v1) > 0",
        "SELECT orders / 0 AS v FROM orders_by_month_v1",
    ],
)
def test_guarded_query_rejects_everything_else(study, sql):
    with pytest.raises(SqlRejected):
        study.guarded_query(sql)


def test_row_cap_applies(study):
    out = study.guarded_query("SELECT * FROM orders_by_month_v1 LIMIT 1000", max_rows=2)
    assert len(out["table"]["rows"]) == 2 and out["trace"]["arguments"]["limit"] == 2
