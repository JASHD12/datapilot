"""The documented response shapes name every field that the API returns, and change none."""

import json

import pytest
from fastapi.testclient import TestClient

from conftest import ROOT
from datapilot.analyst import responses
from datapilot.analyst.api import create_public_app
from datapilot.analyst.planner import Plan


def assert_complete(model, data):
    """The model accepts the data and gives back the same data: nothing is missing, dropped or converted."""
    assert model.model_validate(data).model_dump(exclude_unset=True) == data


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.delenv("DATAPILOT_RETRIEVAL_DIR", raising=False)
    monkeypatch.setenv("DATAPILOT_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("DATAPILOT_LOG_PREDICTIONS", "0")
    app = create_public_app()
    with TestClient(app) as test:
        yield test
    app.state.analyst.pool.shutdown()


def test_saved_answers_fit_the_schema():
    examples = json.loads((ROOT / "frontend" / "analyst-replays.json").read_text())["examples"]
    assert len(examples) >= 11
    for example in examples:
        assert_complete(responses.Answer, example["response"])
    assert_complete(responses.Evaluation, json.loads((ROOT / "frontend" / "analyst-evaluation.json").read_text()))


def test_live_responses_fit_the_schema(client):
    ask = lambda question: client.post("/v1/analyst/ask", json={"question": question})
    for question in ("Review 40 orders", "What is the refund policy?", "Review 40 or 80 orders"):
        answer = ask(question)
        # The bytes on the wire are the plain JSON of the result.
        assert answer.content == json.dumps(answer.json(), ensure_ascii=False, separators=(",", ":")).encode()
        assert_complete(responses.Answer, answer.json())
    trace = client.get("/v1/traces/" + answer.json()["trace_id"]).json()
    assert_complete(responses.Trace, trace)
    assert_complete(responses.Ready, client.get("/ready").json())
    rating = {"request_id": answer.json()["request_id"], "rating": "up"}
    assert_complete(responses.FeedbackOut, client.post("/v1/feedback", json=rating).json())
    client.app.state.analyst.ready = False
    busy = ask("Review 40 orders")
    assert busy.status_code == 503
    assert_complete(responses.Answer, busy.json())


def test_openapi_describes_each_response(client):
    paths = client.get("/openapi.json").json()["paths"]
    for path, method, name in (
        ("/v1/analyst/ask", "post", "Answer"),
        ("/ready", "get", "Ready"),
        ("/v1/evaluations/latest", "get", "Evaluation"),
        ("/v1/traces/{trace_id}", "get", "Trace"),
        ("/v1/feedback", "post", "FeedbackOut"),
    ):
        schema = paths[path][method]["responses"]["200"]["content"]["application/json"]["schema"]
        assert schema == {"$ref": f"#/components/schemas/{name}"}, path


def test_a_plan_from_an_answer_is_valid_context(client):
    plan = client.post("/v1/analyst/ask", json={"question": "Review 40 orders"}).json()["plan"]
    assert Plan.model_validate(plan).capacity == 40
    follow = client.post("/v1/analyst/ask", json={"question": "and at 80?", "context": {"previous_plan": plan}}).json()
    assert follow["plan"]["capacity"] == 80
