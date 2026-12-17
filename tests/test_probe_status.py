"""Status summary built by the uptime workflow, from a synthetic probe history."""

import importlib.util
from datetime import UTC, datetime, timedelta

from conftest import ROOT

spec = importlib.util.spec_from_file_location("probe_status", ROOT / "scripts" / "probe_status.py")
assert spec and spec.loader
probe_status = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe_status)

NOW = datetime(2026, 12, 16, 12, tzinfo=UTC)


def row(days_ago: float, ok: bool, ask_ms: int | None = 100) -> dict:
    out = {"at": (NOW - timedelta(days=days_ago)).isoformat(timespec="seconds"), "ok": ok}
    if ask_ms is not None:
        out["ask_ms"] = ask_ms
    return out


def test_windows_count_only_probes_that_ran():
    history = [row(60, False, None), row(20, True, 300), row(10, True, 200), row(1, False, None), row(0.5, False, None)]
    summary = probe_status.summarize(history, NOW)
    assert summary["windows"]["30d"] == {"probes": 4, "ok": 2, "availability": 0.5, "p95_ask_ms": 300}
    assert summary["windows"]["90d"]["probes"] == 5
    assert summary["consecutive_failures"] == 2
    assert summary["recent"][-1] == {"at": history[-1]["at"], "ok": False}


def test_empty_history():
    summary = probe_status.summarize([], NOW)
    assert summary["windows"]["30d"]["availability"] is None and summary["consecutive_failures"] == 0


def _clients(api_version: str, site_version: str):
    import httpx

    def api(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/ready":
            return httpx.Response(200, json={"ready": True, "release_id": "r1"})
        if request.url.path == "/v1/analyst/ask":
            return httpx.Response(200, json={"status": "answered", "citations": [{"id": "c1"}]})
        if request.url.path == "/v1/analyst/version":
            return httpx.Response(200, json={"version": api_version})
        return httpx.Response(404)

    def site(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/site-config.json":
            return httpx.Response(200, json={"version": site_version})
        return httpx.Response(404)

    return (
        httpx.Client(base_url="https://api.test", transport=httpx.MockTransport(api)),
        httpx.Client(base_url="https://site.test", transport=httpx.MockTransport(site)),
    )


def test_probe_passes_when_site_and_api_serve_one_version():
    api, site = _clients("0.7.0", "0.7.0")
    result = probe_status.probe(api, site)
    assert result["ok"] and result["api_version"] == result["site_version"] == "0.7.0"
    summary = probe_status.summarize([result], NOW)
    assert summary["versions_match"] is True and summary["site_version"] == "0.7.0"


def test_probe_fails_when_the_site_is_behind_the_api():
    api, site = _clients("0.7.0", "0.6.0")
    result = probe_status.probe(api, site)
    assert not result["ok"] and result["error"] == "version mismatch"
    summary = probe_status.summarize([result], NOW)
    assert summary["versions_match"] is False and summary["consecutive_failures"] == 1
    assert (summary["site_version"], summary["api_version"]) == ("0.6.0", "0.7.0")


def test_probe_without_site_keeps_the_old_summary_shape():
    api, _ = _clients("0.7.0", "0.7.0")
    result = probe_status.probe(api)
    assert result["ok"] and "api_version" not in result
    assert "versions_match" not in probe_status.summarize([result], NOW)
