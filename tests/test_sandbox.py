"""Visitor SQL: what runs, what is refused and what a query can never reach."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from datapilot.analyst.api import create_public_app
from datapilot.analyst.sandbox import MAX_CHARS, TABLES, SqlSandbox
from datapilot.analyst.tools import Study
from test_record_demos import demos
from test_sql_guard import HIDDEN_BY_CTE, HOSTILE


@pytest.fixture(scope="module")
def sandbox():
    box = SqlSandbox(Study(demos.FRONTEND).frames(TABLES))
    yield box
    box.pool.shutdown()


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.delenv("DATAPILOT_RETRIEVAL_DIR", raising=False)
    monkeypatch.setenv("DATAPILOT_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("DATAPILOT_LOG_PREDICTIONS", "0")
    monkeypatch.setenv("DATAPILOT_SQL_SANDBOX", "1")
    app = create_public_app()
    yield app
    app.state.analyst.pool.shutdown()
    app.state.sandbox.pool.shutdown()


def test_it_holds_the_published_tables_and_nothing_else(sandbox):
    rows = {table["name"]: table["rows"] for table in sandbox.schema()}
    assert rows == {"sample_v1": 400, "queue_v1": 400, "volume_v1": 365, "scores_v1": 6, "reviews_v1": 3, "cohort_v1": 1}
    found = sandbox.db.cursor().execute("SELECT table_name FROM information_schema.tables").fetchall()
    assert {name for (name,) in found} == set(TABLES)


@pytest.mark.parametrize("sql", [sql.replace("fct_orders", "sample_v1") for sql in HOSTILE + HIDDEN_BY_CTE])
def test_hostile_sql_is_refused_by_the_guard(sandbox, sql):
    result = sandbox.run(sql)
    assert result["status"] == "rejected" and result["stage"] == "guard" and result["reason"]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM read_csv('/etc/passwd')",
        "SELECT * FROM '/etc/passwd'",
        "SELECT * FROM frame",
        "SET memory_limit = '8GB'",
        "SET enable_external_access = true",
        "COPY sample_v1 TO '/tmp/sandbox.csv'",
        "ATTACH '/tmp/sandbox.db'",
        "INSTALL httpfs",
    ],
)
def test_the_database_refuses_too_when_the_guard_is_bypassed(sandbox, sql):
    frame = object()  # A Python variable must not be readable as a table.
    assert frame
    with pytest.raises(Exception, match="(?i)disabled|locked|not exist|cannot|permission"):
        sandbox.db.cursor().execute(sql)


def test_slow_and_unusual_results_are_stopped(sandbox):
    started = time.perf_counter()
    slow = SqlSandbox(Study(demos.FRONTEND).frames(TABLES), timeout=0.05).run(
        "SELECT sum(a.score * b.score * c.score) AS s FROM sample_v1 a, sample_v1 b, sample_v1 c"
    )
    assert slow["status"] == "rejected" and slow["stage"] == "database" and "stopped after 0.05 s" in slow["reason"]
    assert time.perf_counter() - started < 5
    assert "finite" in sandbox.run("SELECT 1 / 0 AS x FROM cohort_v1")["reason"]
    assert "30 columns" in sandbox.run("SELECT " + ", ".join(["*"] * 7) + " FROM sample_v1")["reason"]
    assert "not found" in sandbox.run("SELECT nothing FROM sample_v1")["reason"]


def test_results_are_bounded_plain_json(sandbox):
    result = sandbox.run("SELECT late, late, 1.5 AS half FROM sample_v1 LIMIT 100000")
    assert result["columns"] == ["late", "late_2", "half"] and len(result["rows"]) == result["row_limit"] == 200
    assert result["rows"][0]["half"] == 1.5 and "LIMIT 200" in result["sql"]
    json.dumps(result, allow_nan=False)


def test_route_reports_both_outcomes_and_keeps_no_text(app, capfd):
    with TestClient(app) as client:
        good = client.post("/v1/analyst/sql", json={"sql": "SELECT sum(late) AS xyzzy FROM sample_v1"}).json()
        assert good["status"] == "ok" and good["rows"] == [{"xyzzy": 11}] and good["tables"] == ["sample_v1"]
        bad = client.post("/v1/analyst/sql", json={"sql": "DROP TABLE xyzzy"})
        assert bad.status_code == 200 and bad.json()["status"] == "rejected"
        assert client.post("/v1/analyst/sql", json={"sql": "x" * (MAX_CHARS + 1)}).status_code == 422
        assert client.post("/v1/analyst/sql", json={"sql": "SELECT 1", "extra": 1}).status_code == 422
        metrics = client.get("/metrics").text
        assert 'datapilot_sql_sandbox_total{outcome="ok"} 1.0' in metrics
        assert 'datapilot_sql_sandbox_total{outcome="rejected"} 1.0' in metrics
        assert "xyzzy" not in metrics and "xyzzy" not in capfd.readouterr().out
        assert client.get("/v1/analyst/version").json()["sql_sandbox"] is True
        assert "/v1/analyst/sql" in client.get("/openapi.json").json()["paths"]


def test_a_busy_sandbox_never_takes_an_analyst_slot(app):
    with TestClient(app) as client:
        assert app.state.sandbox.slot.acquire(blocking=False)
        app.state.sandbox.waiting = 4
        busy = client.post("/v1/analyst/sql", json={"sql": "SELECT late FROM sample_v1"})
        assert busy.status_code == 503 and busy.headers["retry-after"] == "2"
        assert client.post("/v1/analyst/ask", json={"question": "Review 40 orders"}).json()["status"] == "answered"


def test_requests_are_limited_per_visitor(app):
    with TestClient(app) as client:
        codes = [client.post("/v1/analyst/sql", json={"sql": "SELECT late FROM sample_v1"}).status_code for _ in range(11)]
    assert codes == [200] * 10 + [429]


def test_the_switch_is_off_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("DATAPILOT_SQL_SANDBOX", raising=False)
    monkeypatch.setenv("DATAPILOT_STATE_DIR", str(tmp_path))
    app = create_public_app()
    with TestClient(app) as client:
        assert client.post("/v1/analyst/sql", json={"sql": "SELECT late FROM sample_v1"}).status_code == 404
        assert client.get("/v1/analyst/version").json()["sql_sandbox"] is False
        assert "/v1/analyst/sql" not in client.get("/openapi.json").json()["paths"]
    app.state.analyst.pool.shutdown()
