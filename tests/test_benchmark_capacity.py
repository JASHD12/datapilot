"""The capacity test stays on this machine and counts busy answers apart from errors."""

from __future__ import annotations

import importlib.util
import itertools
from pathlib import Path

import httpx
import pytest

PATH = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_capacity.py"
spec = importlib.util.spec_from_file_location("benchmark_capacity", PATH)
assert spec and spec.loader
capacity = importlib.util.module_from_spec(spec)
spec.loader.exec_module(capacity)


@pytest.mark.parametrize(
    "url",
    [
        "https://jash700-datapilot-api.hf.space",
        "http://jash700-datapilot-api.hf.space",
        "http://127.0.0.1.example.com",
        "http://127.0.0.1@example.com",
        "http://10.0.0.5:7860",
        "http://0.0.0.0:7860",
        "127.0.0.1:7860",
    ],
)
def test_refuses_every_other_machine(url):
    with pytest.raises(SystemExit, match="Refused"):
        capacity.require_local(url)


@pytest.mark.parametrize("url", ["http://127.0.0.1:7860", "http://localhost:7860", "http://[::1]:7860"])
def test_accepts_this_machine(url):
    assert capacity.require_local(url) == url


def client_for(status_of) -> httpx.Client:
    turn = itertools.count()

    def handler(request: httpx.Request) -> httpx.Response:
        status = status_of(next(turn))
        refused = b"refund policy" in request.content
        body = {"status": "refused" if refused else "answered", "timings": {"queue_ms": 2.0}}
        return httpx.Response(status, json=body if status == 200 else {"detail": "busy"})

    return httpx.Client(transport=httpx.MockTransport(handler), base_url="http://127.0.0.1")


def test_a_step_separates_answers_busy_and_errors():
    with client_for(lambda i: {3: 503, 7: 500}.get(i, 200)) as client:
        samples, elapsed = capacity.run_step(client, 2, 0.2, backoff=0.01)
    step = capacity.summarize(2, samples, elapsed)
    assert (step["busy_503"], step["errors"]) == (1, 1)
    assert step["error_kinds"] == {"http_500": 1}
    assert step["answers"] == step["requests"] - 2 > 0
    assert step["queue_p95_ms"] == 2.0 and step["p50_ms"] <= step["p95_ms"]


def test_the_visitor_limit_ends_a_step():
    with client_for(lambda i: 429) as client:
        samples, _ = capacity.run_step(client, 3, 5)
    assert [s["error"] for s in samples] == ["http_429"] * 3


def test_idle_connections_end_before_the_server_closes_them():
    assert capacity.IDLE < 5 <= capacity.BACKOFF  # 5 s is uvicorn's keep-alive.


def test_a_step_without_answers_has_no_latency():
    step = capacity.summarize(1, [{"status": 503, "queue_ms": None, "error": None, "ms": 1.0}], 1.0)
    assert step["p50_ms"] is None and step["busy_share"] == 1.0
