"""The MCP endpoint: the SDK's own client, limits, allowed origins and privacy."""

import asyncio
import json
import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp import Client

from datapilot.analyst.api import create_public_app

STUDY = {
    "get_dataset_summary",
    "compare_delivery_models",
    "simulate_review_queue",
    "query_delivery_metrics",
    "search_evidence",
    "get_model_card",
    "score_order",
}
HEADERS = {"Accept": "application/json, text/event-stream"}


def rpc(method, **params):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


@pytest.fixture
def make(monkeypatch, tmp_path):
    apps = []

    def build(**env):
        for name in ("DATAPILOT_RETRIEVAL_DIR", "SPACE_HOST"):
            monkeypatch.delenv(name, raising=False)
        values = {"DATAPILOT_STATE_DIR": tmp_path, "DATAPILOT_LOG_PREDICTIONS": 0, "DATAPILOT_MCP": 1, **env}
        for name, value in values.items():
            monkeypatch.setenv(name, str(value))
        apps.append(create_public_app())
        return apps[-1]

    yield build
    for app in apps:
        app.state.analyst.pool.shutdown()
        if app.state.sandbox:
            app.state.sandbox.pool.shutdown()


@pytest.fixture
def serve():
    servers = []

    def start(app):
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        servers.append((server, thread))
        deadline = time.monotonic() + 20
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        return f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}/mcp"

    yield start
    for server, thread in servers:
        server.should_exit = True
        thread.join(10)


def test_the_sdk_client_lists_and_calls_every_tool(make, serve, capfd):
    app = make(DATAPILOT_SQL_SANDBOX=1)
    url = serve(app)
    calls = {
        "get_dataset_summary": {},
        "compare_delivery_models": {},
        "simulate_review_queue": {"capacity": 40},
        "query_delivery_metrics": {"metric": "orders"},
        "search_evidence": {"question": "Which license xyzzy does the data use?"},
        "get_model_card": {},
        "score_order": {
            "order_value": 59.99,
            "freight_value": 7.39,
            "promised_days": 24.237465277777776,
            "items_count": 1,
        },
        "query_tables": {"sql": "SELECT sum(late) AS xyzzy FROM sample_v1"},
    }

    async def session():
        async with Client(url) as client:
            tools = (await client.list_tools()).tools
            return tools, {name: await client.call_tool(name, values) for name, values in calls.items()}

    tools, results = asyncio.run(session())
    assert {tool.name for tool in tools} == STUDY | {"query_tables"} == set(calls)
    assert all(tool.description and tool.annotations.read_only_hint for tool in tools)
    assert not any(result.is_error for result in results.values())
    data = {name: json.loads(result.content[0].text) for name, result in results.items()}
    assert data["simulate_review_queue"]["result"]["promise_hits"] == 6
    assert data["score_order"]["late_probability"] == pytest.approx(0.44949980603152817, abs=1e-9)
    assert data["query_tables"]["rows"] == [{"xyzzy": 11}]
    metrics = app.state.serving.metrics.registry
    assert metrics.get_sample_value("datapilot_mcp_calls_total", {"tool": "query_tables", "outcome": "ok"}) == 1
    from prometheus_client import generate_latest

    out = capfd.readouterr()
    assert "xyzzy" not in generate_latest(metrics).decode() + out.out + out.err


def test_arguments_are_validated_and_refused_sql_is_a_result(make):
    with TestClient(make(DATAPILOT_SQL_SANDBOX=1), base_url="http://127.0.0.1") as client:

        def call(name, **arguments):
            response = client.post("/mcp", json=rpc("tools/call", name=name, arguments=arguments), headers=HEADERS)
            assert response.status_code == 200
            return response.json()["result"]

        for capacity in (401, -1, "40", 40.5, True):
            assert call("simulate_review_queue", capacity=capacity)["isError"], capacity
        assert call("query_delivery_metrics", metric="revenue")["isError"]
        assert call("search_evidence", question="x")["isError"]
        refused = json.loads(call("query_tables", sql="SELECT * FROM read_csv('/etc/passwd')")["content"][0]["text"])
        assert refused["status"] == "rejected" and refused["reason"]


def test_switches_and_path(make):
    with TestClient(make(DATAPILOT_MCP=0), base_url="http://127.0.0.1") as client:
        assert client.post("/mcp", json=rpc("tools/list"), headers=HEADERS).status_code in (404, 405)
        assert client.get("/v1/analyst/version").json()["mcp"] is False
    with TestClient(make(), base_url="http://127.0.0.1") as client:
        response = client.post("/mcp", json=rpc("tools/list"), headers=HEADERS, follow_redirects=False)
        assert response.status_code == 200
        assert {tool["name"] for tool in response.json()["result"]["tools"]} == STUDY
        assert client.get("/v1/analyst/version").json()["mcp"] is True


def test_only_allowed_pages_may_call(make):
    body = rpc("tools/list")
    with TestClient(make(), base_url="http://127.0.0.1") as client:
        for origin, code in (("https://datapilot-analyst.pages.dev", 200), ("https://example.com", 403)):
            assert client.post("/mcp", json=body, headers={**HEADERS, "Origin": origin}).status_code == code
        assert client.post("/mcp", json=body, headers={**HEADERS, "Host": "evil.example"}).status_code == 421
        preflight = client.options(
            "/mcp",
            headers={
                "Origin": "https://datapilot-analyst.pages.dev",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,mcp-protocol-version,mcp-method,mcp-name",
            },
        )
        assert preflight.status_code == 200
    app = make(DATAPILOT_PROXY_HOPS=1, SPACE_HOST="space.example")
    with TestClient(app, base_url="http://space.example") as client:
        for origin, code in (("https://space.example", 200), ("https://example.com", 403)):
            assert client.post("/mcp", json=body, headers={**HEADERS, "Origin": origin}).status_code == code


def test_limits_are_those_of_the_api(make):
    app = make(DATAPILOT_ANALYST_RATE_LIMIT="2/minute", DATAPILOT_PROXY_HOPS=1, DATAPILOT_ANALYST_QUEUE_WAIT=0)
    call = rpc("tools/call", name="get_model_card", arguments={})
    with TestClient(app, base_url="http://127.0.0.1") as client:

        def post(visitor):
            return client.post("/mcp", json=call, headers={**HEADERS, "X-Forwarded-For": visitor})

        assert [post("1.1.1.1").status_code for _ in range(3)] == [200, 200, 429]
        slots = app.state.analyst.slots
        assert slots.acquire(blocking=False) and slots.acquire(blocking=False)
        busy = post("2.2.2.2").json()["result"]
        assert busy["isError"] and "busy" in busy["content"][0]["text"]
        slots.release()
        slots.release()
        assert not post("2.2.2.2").json()["result"].get("isError")
