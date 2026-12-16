"""Per-visitor rate-limit keys, response hardening and privacy of client addresses."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from datapilot.analyst.api import create_public_app
from datapilot.serving.security import (
    ClientKeys,
    KeyTracker,
    cache_control,
    client_address,
    content_security_policy,
)


def request(xff: str | None = None, peer: str = "10.0.0.9") -> Request:
    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234), "method": "GET", "path": "/"})


@pytest.mark.parametrize(
    ("hops", "xff", "expected"),
    [
        (0, "1.1.1.1, 2.2.2.2", "10.0.0.9"),  # no trusted proxy: socket peer only
        (1, "1.1.1.1, 2.2.2.2", "2.2.2.2"),  # right-most entry was written by our proxy
        (2, "1.1.1.1, 2.2.2.2", "1.1.1.1"),
        (1, None, "10.0.0.9"),  # header missing: fall back to the peer
        (2, "2.2.2.2", "10.0.0.9"),  # fewer entries than trusted hops
    ],
)
def test_client_address(hops, xff, expected):
    assert client_address(request(xff), hops) == expected


def test_forged_left_entries_cannot_change_the_key():
    keys = ClientKeys(proxy_hops=1)
    honest = keys(request("203.0.113.7"))
    for forged in ("6.6.6.6, 203.0.113.7", "a, b, c, 203.0.113.7", "203.0.113.8,203.0.113.7"):
        assert keys(request(forged)) == honest
    assert keys(request("198.51.100.1")) != honest
    assert "203.0.113.7" not in honest and len(honest) == 24
    assert ClientKeys(proxy_hops=1).digest("203.0.113.7") != keys.digest("203.0.113.7")  # per-process salt


def test_key_tracker_window():
    tracker = KeyTracker(window_seconds=10)
    tracker.touch("a", now=0)
    tracker.touch("b", now=5)
    tracker.touch("a", now=6)
    assert tracker.count(now=9) == 2
    assert tracker.count(now=15.5) == 1
    assert tracker.count(now=30) == 0


def csp_sources(policy: str, directive: str) -> list[str]:
    """Sources listed for one CSP directive, parsed rather than matched as a substring."""
    for part in policy.split(";"):
        name, *sources = part.split()
        if name == directive:
            return sources
    return []


def test_policy_and_cache_rules():
    policy = content_security_policy(["https://api.example.hf.space"])
    assert "default-src 'self'" in policy and "object-src 'none'" in policy
    assert csp_sources(policy, "connect-src").count("https://api.example.hf.space") == 1
    assert "'unsafe-eval'" not in csp_sources(policy, "script-src")
    assert "frame-ancestors 'self' https://huggingface.co" in policy
    assert cache_control("/v1/analyst/ask", "") == "no-store"
    assert cache_control("/app.js", "v=0.7.0") == "public, max-age=31536000, immutable"
    assert cache_control("/index.html", "") == "no-cache"


@pytest.fixture
def public(monkeypatch, tmp_path):
    monkeypatch.delenv("DATAPILOT_RETRIEVAL_DIR", raising=False)
    monkeypatch.setenv("DATAPILOT_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("DATAPILOT_LOG_PREDICTIONS", "0")
    monkeypatch.setenv("DATAPILOT_PROXY_HOPS", "1")
    monkeypatch.setenv("DATAPILOT_ANALYST_RATE_LIMIT", "2/minute")
    app = create_public_app()
    with TestClient(app) as client:
        yield client
    app.state.analyst.pool.shutdown()


def test_each_visitor_gets_a_budget_and_no_address_is_exported(public, capfd):
    body = {"question": "How many orders were delivered late?"}
    first = {"X-Forwarded-For": "6.6.6.6, 203.0.113.7"}
    second = {"X-Forwarded-For": "198.51.100.1"}
    codes = [public.post("/v1/analyst/ask", json=body, headers=first).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert public.post("/v1/analyst/ask", json=body, headers=second).status_code == 200
    metrics = public.get("/metrics").text
    assert "datapilot_rate_limit_keys 2.0" in metrics
    output = capfd.readouterr().out + metrics
    for address in ("203.0.113.7", "198.51.100.1", "6.6.6.6"):
        assert address not in output


def test_security_headers_on_app_and_api(public):
    page = public.get("/")
    assert "default-src 'self'" in page.headers["content-security-policy"]
    assert page.headers["x-content-type-options"] == "nosniff"
    assert page.headers["cache-control"] == "no-cache"
    api = public.get("/v1/analyst/version")
    assert api.headers["cache-control"] == "no-store"
    assert "content-security-policy" not in public.get("/docs").headers


def test_invalid_proxy_hops(monkeypatch):
    from datapilot.serving.settings import ServingSettings

    for value in ("-1", "9", "one"):
        monkeypatch.setenv("DATAPILOT_PROXY_HOPS", value)
        with pytest.raises(ValueError, match="PROXY_HOPS"):
            ServingSettings.from_env()
