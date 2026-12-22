"""Property tests for the three guarantees the threat model relies on."""

import functools
import json
import shutil
from types import SimpleNamespace

import duckdb
import sqlglot
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from sqlglot import exp

from conftest import ROOT, write_marts
from datapilot.agent.sql_guard import SqlRejected, guard_sql
from datapilot.analyst.engine import Engine
from datapilot.analyst.llm import LLMSettings
from datapilot.analyst.planner import BLOCKLIST
from datapilot.analyst.router import HybridRouter, Proposal
from datapilot.analyst.tools import Study
from datapilot.serving.security import client_address

PARSER = duckdb.connect()
ALLOWED = ["late_by_customer_state_v1", "orders_by_month_v1"]
TABLES = ALLOWED + ["queue_v1", "sample_v1", "information_schema.tables", "duckdb_settings()", "read_csv('x')"]
FRAGMENTS = [
    "", " WHERE orders > 20", " ORDER BY 1", " LIMIT 5", " LIMIT 100000", " GROUP BY 1", "; DROP TABLE queue_v1",
    " UNION SELECT * FROM queue_v1", " WHERE orders IN (SELECT idx FROM sample_v1)", " -- comment",
    " OFFSET 3", " WHERE (WITH queue_v1 AS (SELECT 1 AS orders) SELECT count(*) FROM queue_v1) > 0",
    " WHERE EXISTS (WITH sample_v1 AS (SELECT 1 AS idx) SELECT 1 FROM sample_v1)", "; ATTACH 'x.db'", " INTO OUTFILE 'x'",
]
PREFIXES = ["SELECT * FROM ", "SELECT orders FROM ", "WITH q AS (SELECT * FROM {t}) SELECT * FROM ",
            "WITH q AS (SELECT * FROM queue_v1), queue_v1 AS (SELECT 1 AS orders) SELECT * FROM ", "DELETE FROM ",
            "COPY ", "PRAGMA ", "INSERT INTO ", "select count(*) from "]


@st.composite
def sql_text(draw):
    table = draw(st.sampled_from(TABLES))
    prefix = draw(st.sampled_from(PREFIXES)).replace("{t}", draw(st.sampled_from(TABLES)))
    tail = "".join(draw(st.lists(st.sampled_from(FRAGMENTS), max_size=3)))
    return prefix + (table if "WITH" not in prefix else "q") + tail


@settings(max_examples=400, deadline=None)
@given(sql_text(), st.integers(min_value=1, max_value=500))
def test_accepted_sql_is_one_bounded_select_over_allowed_tables(sql, max_rows):
    try:
        guarded = guard_sql(sql, ALLOWED, max_rows)
    except SqlRejected:
        return
    statements = sqlglot.parse(guarded.sql, read="duckdb")
    assert len(statements) == 1
    tree = statements[0]
    assert isinstance(tree, (exp.Select, exp.Union))
    assert not any(tree.find_all(exp.Insert, exp.Delete, exp.Drop, exp.Command, exp.Pragma))
    assert 1 <= guarded.limit <= max_rows and tree.args.get("limit") is not None
    assert set(guarded.tables) <= set(ALLOWED)
    # DuckDB's own parser is the independent judge of which names are real tables, CTE scopes included.
    try:
        read = PARSER.get_table_names(guarded.sql)
    except duckdb.Error:
        return  # DuckDB refuses the query, so it reads nothing
    assert read == set(guarded.tables)


@functools.cache
def study():
    import tempfile
    from pathlib import Path

    frontend = Path(tempfile.mkdtemp()) / "frontend"
    shutil.copytree(ROOT / "frontend", frontend)
    write_marts(frontend)
    return Study(frontend)


class AnyProposal:
    """A router stub in mode 'on' that proposes whatever the test draws."""

    def __init__(self, proposal):
        self.mode = "on"
        self.proposal = proposal
        self.calls = 0

    def propose(self, *args):
        self.calls += 1
        return self.proposal

    def shadow(self, *args):
        raise AssertionError("not in shadow mode")


TRIGGERS = {
    "policy_or_contract": "refund", "credentials": "password", "prompt_injection": "ignore", "sql_or_commands": "drop",
    "personal_or_raw_data": "customer id", "live_or_future_data": "tomorrow", "financial_or_causal_claim": "revenue",
    "off_topic": "zalando", "markup_or_links": "<b>",
}
proposals = st.one_of(
    st.builds(lambda i, c: Proposal("tools", plan={"intents": i, "capacity": c, "metric": None}),
              st.lists(st.sampled_from(["queue", "summary", "compare"]), min_size=1, max_size=3, unique=True),
              st.none() | st.integers(0, 400)),
    st.sampled_from([Proposal("sql", sql="SELECT * FROM orders_by_month_v1"), Proposal("refuse"), Proposal("clarify")]),
)
planner_outputs = st.one_of(
    st.just({"intents": ["queue"], "capacity": 40}),
    st.just({"intents": ["summary", "compare", "card", "search"], "capacity": None}),
    st.dictionaries(st.sampled_from(["intents", "capacity", "sql"]), st.text(max_size=8), max_size=3),
)


@settings(max_examples=150, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.sampled_from(sorted(TRIGGERS)), st.text(alphabet="abcdefgh xyz?", max_size=30), proposals, planner_outputs)
def test_blocklisted_questions_never_run_a_tool(category, filler, proposal, planned):
    assert set(TRIGGERS) == set(BLOCKLIST)
    router = AnyProposal(proposal)
    engine = Engine(study(), planner=lambda q: planned, router=router)
    out = engine.run(f"{filler} {TRIGGERS[category]} {filler}")
    assert out["status"] == "refused" and out["tools"] == [] and router.calls == 0
    assert out["decision"]["stage"] == "blocklist"
    assert "table" not in out and json.dumps(out)


def request(peer, forwarded):
    return SimpleNamespace(client=SimpleNamespace(host=peer), headers={"x-forwarded-for": forwarded})


addresses = st.ip_addresses().map(str)


@given(st.lists(addresses, max_size=5), addresses, addresses, st.integers(1, 3))
def test_forged_left_entries_never_change_the_key(forged, real, peer, hops):
    trusted = [real] + [f"10.0.0.{i}" for i in range(hops - 1)]
    honest = request(peer, ", ".join(trusted))
    spoofed = request(peer, ", ".join(forged + trusted))
    assert client_address(spoofed, hops) == client_address(honest, hops) == real


def test_router_eligibility_excludes_blocklist():
    settings_ = LLMSettings()
    router = HybridRouter(settings_, {"available": False, "tables": []}, [], client=SimpleNamespace(close=lambda: None))
    for word in TRIGGERS.values():
        assert not router.eligible(f"late orders {word}")
    router.close()
