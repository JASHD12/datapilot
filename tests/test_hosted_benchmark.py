"""The release benchmark must respect service backpressure and check the returned facts."""

import importlib.util
import json
from pathlib import Path

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_hosted_analyst.py"
spec = importlib.util.spec_from_file_location("benchmark_hosted_analyst", SCRIPT)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)


def test_paced_measurement(monkeypatch):
    sleeps = []
    monkeypatch.setattr(bench.time, "sleep", sleeps.append)
    workload = json.loads(bench.LOCAL.read_text())["workload"]
    replays = json.loads((SCRIPT.parents[1] / "frontend/analyst-replays.json").read_text())
    answers = {item["question"]: item["response"] for item in replays["examples"]}

    def handle(request):
        assert request.url.path == "/v1/analyst/ask"
        return httpx.Response(200, json=answers[json.loads(request.content)["question"]])

    with httpx.Client(base_url=bench.ORIGIN, transport=httpx.MockTransport(handle)) as client:
        for threads in (1, 2):
            run = bench.measure(client, workload, threads)
            assert run["passed"] and run["n"] == 100 and run["errors"] == 0
    assert len(sleeps) == 150
    assert max(sleeps) <= 2.6


@pytest.mark.parametrize("status", [429, 503, 504])
def test_backpressure_stops_without_retry(status):
    with httpx.Client(
        base_url=bench.ORIGIN, transport=httpx.MockTransport(lambda _: httpx.Response(status, json={}))
    ) as client:
        run = bench.measure(client, ["public example"] * 5, 1)
    assert not run["passed"] and run["n"] == 1 and run["errors"] == 1


def test_wrong_queue_values_fail_even_on_http_200():
    item = {
        "status": "answered",
        "tools": [{"result": {"capacity": 40, "model_hits": 6, "promise_hits": 1}}],
        "citations": [{"id": "test"}],
    }
    with httpx.Client(
        base_url=bench.ORIGIN, transport=httpx.MockTransport(lambda _: httpx.Response(200, json=item))
    ) as client:
        assert not bench.run(client, 0, ["review 40 orders"])["passed"]


def test_non_object_response_is_recorded_as_a_failed_sample():
    with httpx.Client(
        base_url=bench.ORIGIN, transport=httpx.MockTransport(lambda _: httpx.Response(200, json=[]))
    ) as client:
        sample = bench.run(client, 0, ["review 40 orders"])
    assert sample["http_status"] == 200 and not sample["passed"]
