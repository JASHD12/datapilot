"""Feedback, traces, follow-ups, the admission queue and the ops summary through the public API."""

import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from datapilot.analyst.api import create_public_app
from datapilot.analyst.feedback import FeedbackIn, FeedbackStore


@pytest.fixture
def public(monkeypatch, tmp_path):
    monkeypatch.delenv("DATAPILOT_RETRIEVAL_DIR", raising=False)
    monkeypatch.delenv("DATAPILOT_FEEDBACK_REPO", raising=False)
    monkeypatch.setenv("DATAPILOT_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("DATAPILOT_LOG_PREDICTIONS", "0")
    app = create_public_app()
    with TestClient(app) as client:
        yield client
    app.state.analyst.pool.shutdown()


QUESTION = "What happens if we review 40 orders?"


def test_feedback_counts_once_per_real_answer_and_keeps_no_text(public, tmp_path, capfd):
    answer = public.post("/v1/analyst/ask", json={"question": QUESTION}).json()
    notice = public.get("/v1/feedback").json()
    assert notice["stores_rows"] is False and "No IP address" in notice["notice"]
    body = {"request_id": answer["request_id"], "rating": "down", "reason": "wrong_numbers",
            "include_question": True, "question": QUESTION}
    first = public.post("/v1/feedback", json=body)
    assert first.status_code == 200 and first.json() == {"recorded": True, "stored_row": False, "question_stored": False}
    assert public.post("/v1/feedback", json=body).status_code == 404
    assert public.post("/v1/feedback", json={**body, "request_id": "never-issued-id"}).status_code == 404
    assert public.post("/v1/feedback", json={**body, "rating": "meh"}).status_code == 422
    metrics = public.get("/metrics").text
    assert 'datapilot_feedback_total{rating="down"} 1.0' in metrics
    assert QUESTION not in metrics and QUESTION not in capfd.readouterr().out
    assert not list(tmp_path.rglob("feedback-*.jsonl"))


def test_feedback_rows_hold_question_only_when_ticked(tmp_path, monkeypatch):
    store = FeedbackStore(tmp_path)
    store.enabled = True  # Storage configured, without uploading anywhere.
    meta = {"status": "answered", "route": "rules", "decision": {"stage": "rules", "code": "answered"}}
    base = {"request_id": "abcdefgh12", "rating": "up", "question": "Review 40 orders"}
    store.record(FeedbackIn(**base), meta)
    store.record(FeedbackIn(**{**base, "include_question": True}), meta)
    rows = [json.loads(line) for line in store.path.read_text().splitlines()]
    assert [r["question"] for r in rows] == [None, "Review 40 orders"]
    assert all(set(r) == {"date", "request_id", "rating", "reason", "status", "route", "decision",
                          "model_version", "release_id", "question"} for r in rows)


def test_trace_is_served_by_server_id_without_text(public):
    response = public.post("/v1/analyst/ask", json={"question": QUESTION}, headers={"X-Request-ID": "client-chosen"})
    data = response.json()
    trace_id = data["trace_id"]
    assert len(trace_id) == 32 and trace_id != "client-chosen"
    assert public.get("/v1/traces/client-chosen").status_code == 404
    trace = public.get(f"/v1/traces/{trace_id}").json()
    names = [s["name"] for s in trace["spans"]]
    assert names[0] == "queue_wait" and {"propose", "validate", "execute", "compose"} <= set(names)
    assert "tool:simulate_review_queue" in names and trace["status"] == "answered"
    assert QUESTION not in json.dumps(trace) and data["answer"] not in json.dumps(trace)
    assert data["timings"]["stages"]["execute"] >= 0 and "queue_ms" in data["timings"]


def test_followup_context_carries_only_a_validated_plan(public):
    first = public.post("/v1/analyst/ask", json={"question": QUESTION}).json()
    assert first["plan"] == {"intents": ["queue"], "capacity": 40, "metric": None}
    out = public.post("/v1/analyst/ask", json={"question": "and at 80?", "context": {"previous_plan": first["plan"]}})
    data = out.json()
    assert data["status"] == "answered" and data["route"] == "followup"
    assert data["tools"][0]["arguments"] == {"capacity": 80}
    alone = public.post("/v1/analyst/ask", json={"question": "and at 80?"}).json()
    assert alone["status"] == "clarify"
    for context in [{"previous_plan": {"intents": ["queue"], "capacity": 9999}}, {"previous_question": QUESTION},
                    {"previous_plan": {"intents": ["drop"]}}]:
        assert public.post("/v1/analyst/ask", json={"question": "and at 80?", "context": context}).status_code == 422


def test_admission_queue_waits_then_sheds(public):
    analyst = public.app.state.analyst
    analyst.queue_wait = 2.0
    assert analyst.slots.acquire(blocking=False) and analyst.slots.acquire(blocking=False)

    def release_once_queued():
        # Counting from the request's arrival in the queue: on a slow machine it can arrive late.
        deadline = time.monotonic() + 30
        while not analyst.waiting and time.monotonic() < deadline:
            time.sleep(0.005)
        time.sleep(0.2)
        analyst.slots.release()

    threading.Thread(target=release_once_queued, daemon=True).start()
    waited = public.post("/v1/analyst/ask", json={"question": QUESTION})
    assert waited.status_code == 200 and waited.json()["timings"]["queue_ms"] >= 150
    analyst.queue_wait = 0.05
    assert analyst.slots.acquire(blocking=False)
    shed = public.post("/v1/analyst/ask", json={"question": QUESTION})
    assert shed.status_code == 503 and shed.json()["reason"] == "busy"
    analyst.queue_size = 0
    assert public.post("/v1/analyst/ask", json={"question": QUESTION}).status_code == 503
    analyst.slots.release()
    analyst.slots.release()


def test_ops_summary_and_schema(public):
    public.post("/v1/analyst/ask", json={"question": QUESTION})
    public.post("/v1/analyst/ask", json={"question": "What is the refund policy?"})
    summary = public.get("/v1/ops/summary").json()
    assert summary["outcomes"] == {"answered": 1.0, "refused": 1.0}
    assert summary["planner"] == {"rules": "rules-v1", "llm_mode": "off", "prompt_version": "hybrid-planner-v1"}
    assert summary["latency"]["count"] == 2 and summary["latency"]["p95_seconds_at_most"] > 0
    assert summary["queue"]["depth"] == 0 and summary["uptime_seconds"] >= 0 and summary["marts"] is True
    assert public.get("/v1/ops/summary").headers["cache-control"] == "no-store"
    schema = public.get("/v1/analyst/schema").json()
    assert schema["available"] is True and len(schema["tables"]) == 7
    refused = public.post("/v1/analyst/ask", json={"question": "What is the refund policy?"}).json()
    assert refused["decision"] == {"stage": "blocklist", "code": "policy_or_contract"} and refused["tools"] == []


@pytest.mark.parametrize("name,value", [("DATAPILOT_ANALYST_QUEUE", "99"), ("DATAPILOT_ANALYST_QUEUE_WAIT", "-1")])
def test_queue_settings_are_bounded(monkeypatch, tmp_path, name, value):
    monkeypatch.setenv("DATAPILOT_STATE_DIR", str(tmp_path))
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        create_public_app()
