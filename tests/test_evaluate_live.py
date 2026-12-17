"""The nightly live evaluation compares like with like (issue #38)."""

import importlib.util

from conftest import ROOT

spec = importlib.util.spec_from_file_location("evaluate_live", ROOT / "scripts" / "evaluate_live.py")
assert spec and spec.loader
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


def search(method: str, accepted: bool) -> dict:
    return {
        "name": "search_evidence",
        "arguments": {"method": method, "top_k": 3},
        "result": {"score": 0.0, "threshold": 0.0, "accepted": accepted},
    }


def test_search_method_is_read_from_the_trace():
    assert live.search_method({"tools": [{"name": "queue_simulation"}, search("rerank", False)]}) == "rerank"
    assert live.search_method({"tools": [{"name": "queue_simulation"}]}) is None
    assert live.search_method({"status": "refused"}) is None


def test_a_search_with_another_method_is_not_comparable_not_a_regression():
    # g051 on 2026-12-17: the Space reranked and refused; the local run searched by keywords and answered.
    scored = [{"id": "g051", "correct": False}, {"id": "g053", "correct": False}, {"id": "g056", "correct": True}]
    local = {"g051": True, "g053": True, "g056": True}
    methods = {"g051": "rerank", "g053": None, "g056": "rerank"}
    worse, not_comparable = live.item_differences(scored, local, methods, local_method="bm25")
    assert worse == ["g053"]  # No search: a real difference.
    assert not_comparable == ["g051", "g056"]


def test_with_the_same_models_a_search_difference_is_a_regression():
    scored = [{"id": "g051", "correct": False}]
    worse, not_comparable = live.item_differences(scored, {"g051": True}, {"g051": "rerank"}, local_method="rerank")
    assert (worse, not_comparable) == (["g051"], [])
    # Both refused: no difference to report.
    assert live.item_differences(scored, {"g051": False}, {"g051": "rerank"}, "rerank") == ([], [])


def test_the_local_run_uses_the_models_named_by_the_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("DATAPILOT_RETRIEVAL_DIR", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["evaluate_live.py", "--url", "https://x.test", "--out", str(tmp_path / "o.json")])
    seen = {}

    class Stop(Exception):
        pass

    def fake_study(frontend, models=None):
        seen["models"] = models
        raise Stop

    class Client:
        def __init__(self, *a, **k):
            pass

        def get(self, path):
            class R:
                def json(self):
                    return {"release_id": "r", "planner": {"llm_mode": "off"}}

            return R()

    monkeypatch.setattr(live.httpx, "Client", Client)
    monkeypatch.setattr(live.offline, "Study", fake_study)
    try:
        live.main()
    except Stop:
        pass
    assert seen["models"] == tmp_path
