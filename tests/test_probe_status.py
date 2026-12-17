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
        "scheduled": 120,  # Every 6 hours, the cron in force before 2026-12-16 18:56 UTC.
        "availability": None,  # Four probes are too few for a share.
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
    assert summary["windows"]["24h"]["ok"] == summary["windows"]["24h"]["probes"] == 2
    assert summary["consecutive_failures"] == 0 and summary["recent"][-1]["ok"] is True
    assert summary["versions_match"] is False
    assert not probe_status.answered({**row(0.1, False), "error": "ask HTTP 503"})


def _clients(api_version: str, site_version: str | None, site_up: bool = True, api_up: bool = True):
    import httpx

    def api(request: httpx.Request) -> httpx.Response:
        if not api_up:
            return httpx.Response(503, text="waking")
        if request.url.path == "/ready":
            return httpx.Response(200, json={"ready": True, "release_id": "r1"})
        if request.url.path == "/v1/analyst/ask":
            return httpx.Response(200, json={"status": "answered", "citations": [{"id": "c1"}]})
        if request.url.path == "/v1/analyst/version":
            return httpx.Response(200, json={"version": api_version})
        return httpx.Response(404)

    def site(request: httpx.Request) -> httpx.Response:
        if not site_up:
            return httpx.Response(522, text="origin unreachable")
        if request.url.path == "/":
            return httpx.Response(200, text="<!doctype html>")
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
    assert summary["windows"]["24h"]["ok"] == 1 and summary["consecutive_failures"] == 0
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


def test_site_down_api_up_is_a_notice_and_not_downtime():
    api, site = _clients("0.7.0", "0.7.0", site_up=False)
    result = probe_status.probe(api, site)
    assert result["ok"] and result["site_ok"] is False and "error" not in result
    summary = probe_status.summarize([result], datetime.fromisoformat(result["at"]))
    assert summary["windows"]["24h"]["ok"] == summary["windows"]["24h"]["probes"] == 1
    assert summary["consecutive_failures"] == 0
    assert (summary["site_ok"], summary["site_failures"]) == (False, 1)
    assert summary["versions_match"] is None  # The site's version could not be read.


def test_site_up_api_down_still_records_the_site():
    api, site = _clients("0.7.0", "0.7.0", api_up=False)
    result = probe_status.probe(api, site)
    assert result["ok"] is False and result["site_ok"] is True and result["error"] == "ready HTTP 503"
    summary = probe_status.summarize([result], datetime.fromisoformat(result["at"]))
    assert summary["consecutive_failures"] == 1 and summary["site_ok"] is True and summary["site_failures"] == 0


def test_site_failures_count_only_probes_that_checked_the_site():
    history = [{**row(0.3, True), "site_ok": False}, row(0.2, True), {**row(0.1, True), "site_ok": False}]
    assert probe_status.summarize(history, NOW)["site_failures"] == 2
    assert "site_ok" not in probe_status.summarize([row(0.1, True)], NOW)


LATER = datetime(2026, 12, 18, 12, tzinfo=UTC)  # The 15-minute cron is in force for the whole 24 h window.


def spaced(count: int, first_minutes_ago: int, every: int = 30) -> list[dict]:
    return [
        {"at": (LATER - timedelta(minutes=first_minutes_ago - i * every)).isoformat(timespec="seconds"), "ok": True}
        for i in range(count)
    ]


def test_share_needs_at_least_twenty_probes():
    # History starts 600 min ago: 40 probes were scheduled, so half of them is 20.
    window = probe_status.summarize(spaced(20, 600), LATER)["windows"]["24h"]
    assert (window["probes"], window["scheduled"], window["availability"]) == (20, 40, 1.0)
    window = probe_status.summarize(spaced(19, 600), LATER)["windows"]["24h"]
    assert (window["probes"], window["scheduled"], window["availability"]) == (19, 40, None)


def test_share_needs_at_least_half_of_the_scheduled_probes():
    # History starts 1439 min ago: 95 probes were scheduled; half is 47.5.
    window = probe_status.summarize(spaced(48, 1439), LATER)["windows"]["24h"]
    assert (window["probes"], window["scheduled"], window["availability"]) == (48, 95, 1.0)
    window = probe_status.summarize(spaced(47, 1439), LATER)["windows"]["24h"]
    assert (window["probes"], window["scheduled"], window["availability"]) == (47, 95, None)


def test_scheduled_probes_follow_the_committed_cron():
    start = datetime(2026, 12, 16, 12, 56, tzinfo=UTC)
    # Six hours at one probe per 6 hours, then two hours at one per 15 minutes.
    assert probe_status.scheduled_probes(start, start + timedelta(hours=8)) == 1 + 8
    assert probe_status.summarize([], LATER)["windows"]["24h"]["scheduled"] == 0
