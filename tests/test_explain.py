"""The search inspector shows the same decision as the search itself."""

import hashlib
import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from conftest import ROOT
from datapilot.analyst.api import create_public_app
from datapilot.analyst.retrieval import METHODS, EvidenceIndex, corpus

FRONTEND = ROOT / "frontend"
CASES = [c for c in json.loads((FRONTEND / "retrieval-study.json").read_text())["cases"] if c["split"] == "test"]


def numbers(text: str, size: int) -> np.ndarray:
    seed = int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big")
    return np.random.default_rng(seed).normal(size=size)


class Encoder:
    def encode(self, texts, prefix):
        rows = np.stack([numbers(text, 16) for text in texts])
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)


class Reranker:
    def score(self, query, candidates):
        return np.array([numbers(query + text, 1)[0] for text in candidates])


@pytest.fixture(scope="module")
def index():
    return EvidenceIndex(corpus(FRONTEND), encoder=Encoder(), reranker=Reranker())


@pytest.mark.parametrize("method", METHODS)
def test_explain_agrees_with_rank_on_every_test_question(index, method):
    assert len(CASES) == 24
    for case in CASES:
        order, score = index.rank(case["query"], method)
        for threshold in (score, np.nextafter(score, np.inf)):
            shown = index.explain(case["query"], method, threshold)
            assert [index.passages[i]["id"] for i in order] == [p["id"] for p in shown["passages"][:3]]
            assert shown["score"] == score and shown["accepted"] == (score >= threshold)
        assert len(shown["passages"]) == 10
        json.dumps(shown, allow_nan=False)


def test_each_stage_reports_its_own_rank(index):
    shown = index.explain(CASES[0]["query"], "rerank", 0.0)
    assert shown["stages"] == ["keyword", "embedding", "fused", "rerank"]
    assert sorted(p["ranks"]["fused"] for p in shown["passages"]) == list(range(1, 11))
    assert [p["ranks"]["rerank"] for p in shown["passages"]] == list(range(1, 11))


def test_evidence_route_keeps_no_text(monkeypatch, tmp_path, capfd):
    monkeypatch.delenv("DATAPILOT_RETRIEVAL_DIR", raising=False)
    monkeypatch.setenv("DATAPILOT_STATE_DIR", str(tmp_path))
    app = create_public_app()
    with TestClient(app) as client:
        body = {"question": "Which license xyzzy does the data use?"}
        data = client.post("/v1/analyst/evidence", json=body).json()
        assert data["method"] == "bm25" and data["stages"] == ["keyword"] and len(data["passages"]) == 10
        assert client.post("/v1/analyst/evidence", json={"question": "x"}).status_code == 422
        assert "xyzzy" not in client.get("/metrics").text + capfd.readouterr().out + json.dumps(data)
        app.state.analyst.ready = False
        assert client.post("/v1/analyst/evidence", json=body).status_code == 503
    app.state.analyst.pool.shutdown()
