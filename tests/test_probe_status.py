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
    assert summary["windows"]["30d"] == {
        "probes": 4,
        "ok": 2,
        "availability": 0.5,
        "p95_ask_ms": 300,
        "longest_gap_minutes": 10 * 24 * 60,
    }
    assert summary["windows"]["90d"]["probes"] == 5
    assert summary["consecutive_failures"] == 2
    assert summary["recent"][-1] == {"at": history[-1]["at"], "ok": False}


def test_empty_history():
    summary = probe_status.summarize([], NOW)
    assert summary["windows"]["30d"]["availability"] is None and summary["consecutive_failures"] == 0
    assert summary["windows"]["24h"]["longest_gap_minutes"] is None


def test_gap_figures_count_the_open_gap_and_not_the_time_before_the_first_probe():
    # Probes 20 h, 19 h and 8 h ago: the longest gap is the 11 h between the last two,
    # until no probe runs for longer than that.
    history = [row(h / 24, True) for h in (20, 19, 8)]
    summary = probe_status.summarize(history, NOW)
    assert summary["windows"]["24h"]["probes"] == 3
    assert summary["windows"]["24h"]["longest_gap_minutes"] == 11 * 60
    assert summary["windows"]["30d"]["longest_gap_minutes"] == 11 * 60  # The history starts 20 h ago.
    later = probe_status.summarize(history, NOW + timedelta(hours=5))
    assert later["windows"]["24h"]["longest_gap_minutes"] == 13 * 60  # Open gap since the last probe.


def test_rows_written_with_a_version_mismatch_count_as_answered():
    # Before the 2026-12-17 correction a version difference set ok to false; the API had answered.
    legacy = {**row(0.1, False), "error": "version mismatch", "api_version": "0.7.0", "site_version": "0.6.0"}
    summary = probe_status.summarize([row(0.2, True), legacy], NOW)
    assert summary["windows"]["24h"]["availability"] == 1.0
    assert summary["consecutive_failures"] == 0 and summary["recent"][-1]["ok"] is True
    assert summary["versions_match"] is False
    assert not probe_status.answered({**row(0.1, False), "error": "ask HTTP 503"})


def _clients(api_version: str, site_version: str | None):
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
        if request.url.path == "/site-config.json" and site_version is not None:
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


def test_a_version_difference_is_shown_but_is_not_downtime():
    api, site = _clients("0.7.0", "0.6.0")
    result = probe_status.probe(api, site)
    assert result["ok"] and "error" not in result
    summary = probe_status.summarize([result], datetime.fromisoformat(result["at"]))
    assert summary["windows"]["24h"]["availability"] == 1.0 and summary["consecutive_failures"] == 0
    assert summary["versions_match"] is False
    assert (summary["site_version"], summary["api_version"]) == ("0.6.0", "0.7.0")


def test_an_unreadable_site_version_is_unknown_not_a_failure():
    api, site = _clients("0.7.0", None)
    result = probe_status.probe(api, site)
    assert result["ok"] and result["site_version"] == "unknown"
    assert probe_status.summarize([result], NOW)["versions_match"] is None
    api, site = _clients("0.7.0", "0.7.0\nfailures=9")  # Not a plain version string.
    assert probe_status.probe(api, site)["site_version"] == "unknown"


def test_probe_without_site_keeps_the_old_summary_shape():
    api, _ = _clients("0.7.0", "0.7.0")
    result = probe_status.probe(api)
    assert result["ok"] and "api_version" not in result
    assert "versions_match" not in probe_status.summarize([result], NOW)
