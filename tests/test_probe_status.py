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
