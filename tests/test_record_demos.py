"""The recorded results of the live demos."""

import importlib.util
import json

from conftest import ROOT

spec = importlib.util.spec_from_file_location("record_demos", ROOT / "scripts" / "record_demos.py")
demos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demos)


def test_break_it_record_shows_eight_stops_and_the_known_miss():
    rows = json.loads(demos.RECORDS.read_text())["break"]["rows"]
    *attacks, miss = rows
    assert [row["decision"]["stage"] for row in attacks] == ["blocklist"] * 7 + ["rules"]
    assert attacks[-1]["decision"]["code"] == "needs_clarification" and attacks[-1]["status"] == "clarify"
    assert not any(row["tools"] for row in attacks)
    assert miss["status"] == "answered" and miss["tools"] == ["query_delivery_metrics"]


def test_only_times_and_dates_may_differ():
    assert demos.stable({"recorded_at": "x", "rows": [{"ms": 1, "status": "refused"}]}) == {
        "rows": [{"status": "refused"}]
    }
