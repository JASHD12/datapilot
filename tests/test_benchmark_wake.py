"""The wake benchmark counts only an answer from the restarted process."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import httpx
import pytest

PATH = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_wake.py"
spec = importlib.util.spec_from_file_location("benchmark_wake", PATH)
assert spec and spec.loader
wake = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wake)

OLD, NEW, RELEASE = "2026-12-18T00:44:00+00:00", "2026-12-18T00:45:40+00:00", "r1"


def client_for(states: list[str | None]) -> httpx.Client:
    """Each /ready poll moves to the next state: a start time, or None for "not answering"."""
    position = {"i": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state = states[min(position["i"], len(states) - 1)]
        if request.url.path == "/ready":
            position["i"] += 1
            return httpx.Response(200, json={"ready": True, "release_id": RELEASE}) if state else httpx.Response(503)
        if request.url.path == "/v1/ops/summary":
            state = states[min(position["i"] - 1, len(states) - 1)]
            return httpx.Response(200, json={"started_at": state}) if state else httpx.Response(503)
        return httpx.Response(404)

    return httpx.Client(base_url="https://space.example", transport=httpx.MockTransport(handler))


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wake.time, "sleep", lambda _seconds: None)


def test_answers_from_the_old_process_do_not_count() -> None:
    # The old process answers twice after the restart call, then stops; the new one answers later.
    client = client_for([OLD, OLD, None, None, NEW])
    result = wake.wait_ready(client, RELEASE, wake.time.monotonic(), OLD)
    assert result is not None
    assert result[1] == NEW


def test_old_process_only_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wake, "LIMIT", 0.05)
    assert wake.wait_ready(client_for([OLD]), RELEASE, wake.time.monotonic(), OLD) is None


def test_other_release_does_not_count(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wake, "LIMIT", 0.05)
    assert wake.wait_ready(client_for([NEW]), "other-release", wake.time.monotonic(), OLD) is None


def test_process_start_reads_the_ops_summary() -> None:
    client = client_for([OLD])
    client.get("/ready")
    assert wake.process_start(client) == OLD
    assert wake.process_start(client_for([None])) is None
