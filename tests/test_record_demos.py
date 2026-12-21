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


def test_prepared_queries_run_and_hostile_ones_do_not():
    record = json.loads(demos.RECORDS.read_text())["tables"]
    outcomes = [item["result"]["status"] for item in record["results"]]
    assert outcomes == ["ok"] * 6 + ["rejected"] * 10
    first = record["results"][0]["result"]["rows"]
    assert first == [{"shortest_promise": 6, "logistic_model": 1, "highest_freight": 1}]


def test_search_record_shows_a_hit_a_rejection_a_miss_and_a_wrong_acceptance():
    record = json.loads(demos.RECORDS.read_text())["search"]
    assert [item["result"]["accepted"] for item in record["results"]] == [True, False, False, True]
    for item in record["results"]:
        ranks = [passage["ranks"]["rerank"] for passage in item["result"]["passages"]]
        assert ranks == list(range(1, 11))
