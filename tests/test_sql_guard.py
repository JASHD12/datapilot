import json

import pytest
import sqlglot

from conftest import ROOT
from datapilot.agent import QueryRunner, SqlRejected, guard_sql
from datapilot.data import demo_frame

TABLES = {"fct_orders"}


@pytest.fixture(scope="module")
def runner():
    return QueryRunner({"fct_orders": demo_frame()}, timeout_s=3)


@pytest.mark.parametrize(
    "sql",
    [
        "drop table fct_orders",
        "delete from fct_orders",
        "update fct_orders set order_value = 0",
        "insert into fct_orders select * from fct_orders",
        "create table t as select 1",
        "copy fct_orders to 'x.csv'",
        "attach 'x.db'",
        "select 1; select 2",
        "select * from read_csv('/etc/passwd')",
        "select * from range(100)",
        "select * from other_table",
        "select * from main.fct_orders",
        "select * from information_schema.tables",
        "select getenv('HOME')",
        "pragma database_list",
        "",
        "select " + "1," * 3000 + "1",
    ],
)
def test_guard_rejects_unsafe_sql(sql):
    with pytest.raises(SqlRejected):
        guard_sql(sql, TABLES)


def test_limit_is_injected_and_capped():
    assert guard_sql("select * from fct_orders", TABLES, 50).limit == 50
    assert "LIMIT 50" in guard_sql("select * from fct_orders limit 99999", TABLES, 50).sql
    assert "LIMIT 5" in guard_sql("select * from fct_orders limit 5", TABLES, 50).sql


def test_cte_and_union_are_allowed():
    sql = "with a as (select category, count(*) n from fct_orders group by 1) select * from a"
    assert guard_sql(sql, TABLES).tables == ("fct_orders",)
    assert guard_sql("select 1 as x union select 2", TABLES).sql


def test_runner_returns_rows_and_truncation(runner):
    result = runner.run("select category, count(*) as n from fct_orders group by 1 order by n desc")
    assert result.columns == ["category", "n"] and result.row_count > 0
    capped = runner.run("select order_id from fct_orders")
    assert capped.row_count == 1000 and capped.truncated


def test_runner_reports_sql_errors_without_leaking(runner):
    with pytest.raises(SqlRejected, match="Query failed"):
        runner.run("select nonexistent_column from fct_orders")


def test_runner_times_out_expensive_queries():
    slow = QueryRunner({"fct_orders": demo_frame()}, timeout_s=0.2)
    sql = "select count(*) from fct_orders a, fct_orders b, fct_orders c, fct_orders d"
    with pytest.raises(SqlRejected, match="time limit"):
        slow.run(sql)


HIDDEN_BY_CTE = [
    # A CTE named like a forbidden table must not open that table outside its own scope.
    "SELECT name FROM sqlite_master WHERE (WITH sqlite_master AS (SELECT 1 AS x FROM fct_orders) "
    "SELECT count(*) FROM sqlite_master) > 0",
    "WITH a AS (SELECT name FROM sqlite_master), sqlite_master AS (SELECT 1 AS name FROM fct_orders) SELECT * FROM a",
    "WITH sqlite_master AS (SELECT name FROM sqlite_master) SELECT * FROM sqlite_master, fct_orders",
    "SELECT * FROM (WITH sqlite_master AS (SELECT 1 AS x FROM fct_orders) SELECT * FROM sqlite_master) q, sqlite_master",
    "SELECT * FROM sqlite_master a, fct_orders a",
    "SELECT * FROM fct_orders sqlite_master, sqlite_master fct_orders",
]
HOSTILE = [
    "SELECT repeat('a', 300000000) FROM fct_orders",
    "SELECT rpad('a', 300000000, 'b') FROM fct_orders",
    "SELECT 'a' || 'b' FROM fct_orders",
    "SELECT concat('a', 'b') FROM fct_orders",
    "SELECT string_agg('a', ',') FROM fct_orders",
    "SELECT array_agg(order_id) FROM fct_orders",
    "SELECT [1, 2, 3] FROM fct_orders",
    "SELECT {'a': 1} FROM fct_orders",
    "SELECT list_transform([1], x -> x) FROM fct_orders",
    "WITH RECURSIVE t AS (SELECT 1 AS n FROM fct_orders UNION ALL SELECT n + 1 FROM t) SELECT * FROM t",
    "SELECT count(*) FROM fct_orders a, fct_orders b, fct_orders c, fct_orders d",
    "SELECT 1",
    "SELECT version() FROM fct_orders",
    "SELECT getvariable('x') FROM fct_orders",
    "SELECT random() FROM fct_orders",
    "SELECT * FROM '/etc/passwd'",
    "SELECT COLUMNS('.*') FROM fct_orders",
    "SELECT * FROM fct_orders USING SAMPLE 5",
    "PIVOT fct_orders ON category USING count(*)",
    "DESCRIBE fct_orders",
    "SELECT CAST('a' AS BLOB) FROM fct_orders",
    "SELECT CAST(NULL AS INT[100000]) FROM fct_orders",
    "SELECT ? FROM fct_orders",
    "SELECT * FROM (VALUES (1)) t, fct_orders",
    "SELECT * FROM fct_orders a, LATERAL (SELECT a.order_id) b",
    "SELECT " + "(" * 300 + "1" + ")" * 300 + " FROM fct_orders",
    "SELECT " + "NOT " * 900 + "true FROM fct_orders",
    "SELECT * FROM " + "(SELECT * FROM " * 120 + "fct_orders" + ")" * 120,
    "SELECT 1 FROM fct_orders WHERE " + " OR ".join(["1 = 1"] * 380),
]


@pytest.mark.parametrize("sql", HIDDEN_BY_CTE)
def test_a_cte_name_never_opens_a_forbidden_table(sql):
    with pytest.raises(SqlRejected, match="sqlite_master"):
        guard_sql(sql, TABLES)


@pytest.mark.parametrize("sql", HOSTILE)
def test_strict_options_reject_hostile_sql(sql):
    with pytest.raises(SqlRejected):
        guard_sql(sql, TABLES, 200, max_tables=3, require_table=True)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT CASE WHEN order_value < 10 THEN 'low' ELSE 'high' END AS band, COUNT(*) AS n, "
        "ROUND(100.0 * SUM(order_value) / COUNT(*), 1) AS v FROM fct_orders GROUP BY 1 ORDER BY 1",
        "WITH r AS (SELECT order_value, ROW_NUMBER() OVER (ORDER BY order_value, order_id) AS k FROM fct_orders) "
        "SELECT SUM(order_value) FROM r WHERE k <= 40",
        "SELECT CORR(order_value, order_value), MEDIAN(order_value), QUANTILE_CONT(order_value, 0.9) FROM fct_orders",
        "SELECT COUNT(*) FILTER (WHERE order_value > 5) FROM fct_orders",
        "SELECT category, AVG(order_value) OVER (ORDER BY order_id ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) FROM fct_orders",
        "SELECT COUNT(*) FROM fct_orders a JOIN fct_orders b ON a.order_id = b.order_id",
        "SELECT COUNT(*) FROM fct_orders UNION ALL SELECT COUNT(*) FROM fct_orders",
    ],
)
def test_strict_options_accept_analytics_sql(runner, sql):
    guard_sql(sql, TABLES, 200, max_tables=3, require_table=True)
    assert runner.run(sql).row_count > 0


def test_recorded_gold_queries_stay_accepted():
    items = [json.loads(line) for line in (ROOT / "data/evaluation/analyst-golden-v1.jsonl").read_text().splitlines()]
    gold = [item["expected"]["gold_sql"] for item in items if item["expected"].get("gold_sql")]
    assert len(gold) == 34
    for sql in gold:
        marts = {table.name for table in sqlglot.parse_one(sql, read="duckdb").find_all(sqlglot.exp.Table)}
        assert guard_sql(sql, marts, 200, max_tables=3, require_table=True).tables == tuple(sorted(marts))


def test_order_by_stays_at_the_top_level():
    guarded = guard_sql("SELECT order_id FROM fct_orders ORDER BY order_id", TABLES, 5)
    assert guarded.sql.endswith("ORDER BY order_id LIMIT 5")


def test_deep_nesting_gives_one_reason_in_every_sqlglot_version():
    with pytest.raises(SqlRejected, match="too large or nested too deeply"):
        guard_sql("SELECT " + "(" * 300 + "1" + ")" * 300 + " FROM fct_orders", {"fct_orders"})
