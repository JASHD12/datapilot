import pytest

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
