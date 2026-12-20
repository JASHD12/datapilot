import io
import json
import math
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from datapilot.data import demo_frame
from datapilot.ml import _prepare
from datapilot.serving import create_serving_app
from datapilot.serving.bundle import OLIST_MODEL_SHA256, BundleError, ModelBundle, train_bundle
from datapilot.serving.monitoring import psi
from datapilot.serving.settings import ServingSettings

ORDER = {
    "order_value": 120,
    "freight_value": 15.5,
    "distance_km": 900,
    "promised_days": 4,
    "items_count": 2,
    "category": "home",
}


PUBLIC_ORDER = {"order_value": 120, "freight_value": 15.5, "promised_days": 14, "items_count": 2}
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"


def make_client(tmp_path, **overrides):
    settings = ServingSettings(
        state_dir=tmp_path,
        model_mode=overrides.pop("model_mode", "synthetic"),
        rate_limit=overrides.pop("rate_limit", "1000/minute"),
        **overrides,
    )
    return TestClient(create_serving_app(settings))


@pytest.fixture
def client(tmp_path):
    return make_client(tmp_path)


def test_health_ready_and_models(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/ready").json()["ready"] is True
    body = client.get("/v1/models").json()
    assert body["synthetic"] is True
    late = body["models"]["late_delivery"]["metrics"]
    assert {"roc_auc", "brier", "baseline_brier"} <= late.keys()
    assert body["models"]["delivery_days"]["metrics"]["mae"] > 0


def test_late_delivery_prediction_contract(client):
    r = client.post("/v1/predict/late-delivery", json=ORDER, headers={"X-Request-ID": "abc123"})
    assert r.status_code == 200 and r.headers["X-Request-ID"] == "abc123"
    body = r.json()
    assert 0 <= body["late_probability"] <= 1 and body["risk_band"] in {"low", "medium", "high"}
    assert body["model"]["synthetic"] is True and body["request_id"] == "abc123"
    assert 1 <= len(body["reasons"]) <= 4 and {"feature", "contribution", "direction"} <= body["reasons"][0].keys()


def test_longer_distance_and_tighter_promise_raise_risk(client):
    near = client.post("/v1/predict/late-delivery", json={**ORDER, "distance_km": 50, "promised_days": 9}).json()
    far = client.post("/v1/predict/late-delivery", json={**ORDER, "distance_km": 1800, "promised_days": 3}).json()
    assert far["late_probability"] > near["late_probability"]


def test_delivery_days_and_missing_fields(client):
    r = client.post("/v1/predict/delivery-days", json={"distance_km": 500})
    assert r.status_code == 200 and r.json()["predicted_days"] > 0


@pytest.mark.parametrize(
    "payload",
    [
        {**ORDER, "order_value": -1},
        {**ORDER, "delivery_days": 3},
        {**ORDER, "review_rating": 5},
        {"distance_km": "far"},
    ],
)
def test_invalid_or_outcome_inputs_are_rejected(client, payload):
    assert client.post("/v1/predict/late-delivery", json=payload).status_code == 422


def test_batch_json_and_csv(client):
    r = client.post("/v1/predict/batch", json={"orders": [ORDER, {**ORDER, "distance_km": 10}]})
    assert r.status_code == 200 and r.json()["count"] == 2
    assert r.json()["synthetic"] and all(m["synthetic"] for m in r.json()["models"].values())
    csv = b"order_value,distance_km,promised_days,category\n100,300,5,home\n80,1500,3,books\n"
    up = client.post("/v1/predict/batch/csv", files={"file": ("o.csv", io.BytesIO(csv), "text/csv")})
    assert up.status_code == 200 and up.json()["count"] == 2
    bad = client.post("/v1/predict/batch/csv", files={"file": ("o.csv", b"secret_col\n1\n", "text/csv")})
    assert bad.status_code == 422


def test_batch_limits(tmp_path):
    small = make_client(tmp_path, max_batch_rows=2)
    assert small.post("/v1/predict/batch", json={"orders": [ORDER] * 3}).status_code == 413
    tiny = make_client(tmp_path / "b", max_body_bytes=200)
    assert tiny.post("/v1/predict/batch", json={"orders": [ORDER] * 5}).status_code == 413


def test_api_key_protects_batch_only(tmp_path):
    c = make_client(tmp_path, api_key="s3cret")
    body = {"orders": [ORDER]}
    assert c.post("/v1/predict/batch", json=body).status_code == 401
    assert c.post("/v1/predict/batch", json=body, headers={"X-API-Key": "wrong"}).status_code == 401
    assert c.post("/v1/predict/batch", json=body, headers={"X-API-Key": "s3cret"}).status_code == 200
    assert c.post("/v1/predict/late-delivery", json=ORDER).status_code == 200


def test_rate_limit(tmp_path):
    c = make_client(tmp_path, rate_limit="3/minute")
    codes = [c.post("/v1/predict/late-delivery", json=ORDER).status_code for _ in range(5)]
    assert codes[:3] == [200, 200, 200] and codes[3] == 429


def test_metrics_expose_requests_and_predictions(client):
    client.post("/v1/predict/late-delivery", json=ORDER)
    text = client.get("/metrics").text
    assert 'datapilot_predictions_total{model="late_delivery"} 1.0' in text
    assert 'path="/v1/predict/late-delivery"' in text and "datapilot_http_request_duration_seconds_bucket" in text


@pytest.mark.parametrize("origin", ["https://jashdeep-datapilot.pages.dev", "https://datapilot-analyst.pages.dev"])
def test_cors_allows_pages_origin_only(client, origin):
    ok = client.options(
        "/v1/predict/late-delivery",
        headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
    )
    assert ok.headers.get("access-control-allow-origin") == origin
    other = client.options(
        "/v1/predict/late-delivery", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in other.headers


def test_drift_needs_data_then_detects_shift(tmp_path):
    c = make_client(tmp_path)
    assert c.get("/v1/monitoring/drift").json()["status"] == "insufficient_data"
    for i in range(40):
        c.post("/v1/predict/late-delivery", json={**ORDER, "distance_km": 300 + i % 5, "category": "home"})
    shifted = c.get("/v1/monitoring/drift").json()
    assert shifted["status"] == "significant_shift" and shifted["features"]["distance_km"]["psi"] > 0.25
    assert "order_id" not in str(shifted)


def test_no_drift_for_reference_like_traffic(tmp_path):
    c = make_client(tmp_path)
    sample = demo_frame(seed=7, rows=400).dropna().sample(200, random_state=1)
    for row in sample.to_dict("records"):
        order = {k: row[k] for k in ORDER}
        order["items_count"] = int(order["items_count"])
        c.post("/v1/predict/late-delivery", json=order)
    report = c.get("/v1/monitoring/drift").json()
    assert report["max_psi"] < 0.25


def test_bundle_integrity_is_verified(tmp_path):
    create = make_client(tmp_path)
    models_dir = tmp_path / "models"
    ModelBundle(models_dir)
    artifact = models_dir / "late_delivery.joblib"
    artifact.write_bytes(artifact.read_bytes() + b"tamper")
    with pytest.raises(BundleError, match="Integrity"):
        ModelBundle(models_dir)
    assert create is not None


def test_psi_basics():
    assert psi([0.5, 0.5], [0.5, 0.5]) == pytest.approx(0, abs=1e-9)
    assert psi([0.5, 0.5], [0.9, 0.1]) > 0.25


def test_workbench_app_also_serves_v1(tmp_path):
    from datapilot.api import create_app

    c = TestClient(create_app(tmp_path / "state"))
    assert c.post("/v1/predict/late-delivery", json=PUBLIC_ORDER).status_code == 200
    assert c.get("/api/health").status_code == 200


def test_default_reference_parity_and_provenance(tmp_path):
    """Independently apply the browser's four-term formula to the complete 400-row test sample."""
    c = TestClient(create_serving_app(ServingSettings(state_dir=tmp_path)))
    snapshot = json.loads((FRONTEND / "olist-snapshot.json").read_text())
    sample = json.loads((FRONTEND / "olist-training-sample.json").read_text())
    model_info = c.get("/v1/models").json()
    assert model_info["synthetic"] is False
    assert model_info["artifact_sha256"] == OLIST_MODEL_SHA256
    assert model_info["archive_sha256"] == sample["source"]["archive_sha256"]
    assert c.get("/ready").json()["bundle_version"] == model_info["bundle_version"]
    assert not (tmp_path / "models").exists()
    assert c.post("/api/datasets/upload").status_code == 404
    assert c.post("/api/knowledge/upload").status_code == 404
    assert c.post("/api/models/train").status_code == 404
    task = sample["tasks"]["classification"]
    assert task["test"]["x"] == sample["tasks"]["regression"]["test"]["x"]
    orders = [dict(zip(task["features"], row, strict=True)) for row in task["test"]["x"]]
    # Reverse key order to catch positional mappings. Keep the datatypes emitted by the sample.
    r = c.post("/v1/predict/batch", json={"orders": [dict(reversed(row.items())) for row in orders]})
    assert r.status_code == 200, r.text
    result = r.json()
    assert result["count"] == len(orders) == 400
    assert result["synthetic"] is False and result["model_version"] == model_info["bundle_version"]
    for task_name, model_name, output in (
        ("classification", "late_delivery", "late_probability"),
        ("regression", "delivery_days", "predicted_days"),
    ):
        model = snapshot["browser_models"][task_name]
        assert model["features"] == task["features"]
        assert model_info["models"][model_name]["metrics"] == model["metrics"]
        assert result["models"][model_name]["artifact_sha256"] == OLIST_MODEL_SHA256
        for row, got in zip(orders, result["predictions"], strict=True):
            raw = model["intercept"] + sum(
                (row[key] - model["mean"][i]) * model["coefficients"][i] / model["scale"][i]
                for i, key in enumerate(model["features"])
            )
            expected = 1 / (1 + math.exp(-raw)) if task_name == "classification" else raw
            assert got[output] == pytest.approx(expected, rel=0, abs=1e-9)
        for example in model["validation_examples"]:
            prediction = c.post("/v1/predict/" + model_name.replace("_", "-"), json=example["input"]).json()
            assert prediction["model"] == result["models"][model_name]
            assert prediction[output] == pytest.approx(example["expected"], rel=0, abs=1e-9)
    csv = ",".join(reversed(task["features"])) + "\n" + ",".join(str(v) for v in reversed(orders[0].values()))
    uploaded = c.post("/v1/predict/batch/csv", files={"file": ("sample.csv", csv.encode(), "text/csv")}).json()
    assert uploaded["models"] == result["models"] and not uploaded["synthetic"]
    assert uploaded["predictions"][0]["late_probability"] == pytest.approx(result["predictions"][0]["late_probability"])
    assert uploaded["predictions"][0]["predicted_days"] == pytest.approx(result["predictions"][0]["predicted_days"])
    for model in result["models"]:
        drift = c.get("/v1/monitoring/drift", params={"model": model, "channel": "batch"}).json()
        assert drift["status"] == "reference_unavailable" and drift["logged_predictions"] == 401
        assert drift["features"] == {} and drift["synthetic"] is False


def test_public_reference_rejects_missing_or_unused_features_and_warns_on_extrapolation(tmp_path):
    c = make_client(tmp_path, model_mode="olist")
    for invalid in (
        {},
        ORDER,
        {**PUBLIC_ORDER, "category": None},
        {**PUBLIC_ORDER, "items_count": 0},
        {**PUBLIC_ORDER, "promised_days": None},
    ):
        assert c.post("/v1/predict/late-delivery", json=invalid).status_code == 422
        assert c.post("/v1/predict/batch", json={"orders": [PUBLIC_ORDER, invalid]}).status_code == 422
    assert c.get("/v1/monitoring/drift?channel=batch").json()["logged_predictions"] == 0
    outside = c.post("/v1/predict/delivery-days", json={**PUBLIC_ORDER, "items_count": 100}).json()
    assert outside["predicted_days"] < 0 and "negative" in str(outside["warnings"])


def test_missing_or_changed_reference_cannot_fall_back(tmp_path):
    target = tmp_path / "snapshot.json"
    settings = ServingSettings(state_dir=tmp_path, snapshot_path=target)
    with pytest.raises(BundleError, match="missing"):
        create_serving_app(settings)
    snapshot = json.loads((FRONTEND / "olist-snapshot.json").read_text())
    snapshot["browser_models"]["classification"]["intercept"] += 0.001
    target.write_text(json.dumps(snapshot))
    with pytest.raises(BundleError, match="Integrity"):
        create_serving_app(settings)
    assert not (tmp_path / "models").exists()


def test_reference_ignores_holdout_and_purged_rows_for_each_task(tmp_path):
    frame = demo_frame()
    frame.loc[2:9, "delivery_days"] = None  # force different row sets for each model
    original = train_bundle(frame, tmp_path / "first", synthetic=True, source="fixture")
    for name in ("late_delivery", "delivery_days"):
        meta = original["models"][name]
        _, x, _, _, _, _, train, _, _ = _prepare(frame, meta["target"], None, name == "late_delivery")
        assert meta["reference"]["order_value"]["mean"] == pytest.approx(x.iloc[train]["order_value"].mean())
        assert len(train) == meta["train_rows"]
    altered = frame.copy()
    altered.loc[altered.index[-30:], "order_value"] *= 1_000
    changed = train_bundle(altered, tmp_path / "second", synthetic=True, source="fixture")
    for name, metadata in original["models"].items():
        assert metadata["reference"] == changed["models"][name]["reference"]


def test_drift_filters_bundle_model_synthetic_and_channel(client):
    state = client.app.state.serving
    version = state.bundle.version
    log = state.log
    event = ("late_delivery", ORDER, 0.2)
    log.record_many([event] * 100, "previous", True, "single")
    log.record_many([event] * 100, version, False, "single")
    log.record_many([("delivery_days", ORDER, 2.0)] * 100, version, True, "single")
    log.record_many([event] * 29, version, True, "single")
    assert client.post("/v1/predict/batch", json={"orders": [ORDER] * 40}).status_code == 200
    single = client.get("/v1/monitoring/drift").json()
    assert single["status"] == "insufficient_data" and single["logged_predictions"] == 29
    assert single["synthetic"] is True and single["bundle_version"] == version
    assert client.get("/v1/monitoring/drift?model=delivery_days").json()["logged_predictions"] == 100
    batch = client.get("/v1/monitoring/drift?model=delivery_days&channel=batch").json()
    assert batch["status"] == "significant_shift" and batch["logged_predictions"] == 40
    assert client.get("/v1/monitoring/drift?channel=typo").status_code == 422


def test_readiness_checks_real_write_and_analyst(client, monkeypatch):
    state = client.app.state.serving
    monkeypatch.setattr(client.app.state.analyst, "ready", False)
    response = client.get("/ready")
    assert response.status_code == 503 and not response.json()["analyst_ready"]
    assert client.get("/health").status_code == 200
    client.app.state.analyst.ready = True
    assert state.log.writable()
    with sqlite3.connect(state.log.path) as db:
        assert db.execute("SELECT COUNT(*) FROM prediction_events").fetchone()[0] == 0
        db.execute(
            "CREATE TRIGGER readonly BEFORE INSERT ON prediction_events BEGIN SELECT RAISE(FAIL,'read only'); END"
        )
    response = client.get("/ready")
    assert response.status_code == 503 and not response.json()["log_writable"]


def test_logging_disabled_skips_predictions_and_reports_its_status(tmp_path):
    c = make_client(tmp_path, log_predictions=False)
    assert c.app.state.serving.log is None
    assert c.get("/ready").json()["log_writable"] is None
    assert c.post("/v1/predict/late-delivery", json=ORDER).status_code == 200
    assert c.get("/v1/monitoring/drift").json()["status"] == "logging_disabled"
    assert not (tmp_path / "predictions.sqlite").exists()


def test_streamed_body_limit_without_content_length(tmp_path):
    c = make_client(tmp_path, max_body_bytes=100)
    response = c.post(
        "/v1/predict/batch", content=iter([b" " * 90, b" " * 90]), headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 413


def test_synthetic_mode_requires_explicit_selection(monkeypatch, tmp_path):
    monkeypatch.delenv("DATAPILOT_MODEL_DIR", raising=False)
    monkeypatch.delenv("DATAPILOT_MODEL_MODE", raising=False)
    assert ServingSettings.from_env(tmp_path).model_mode == "olist"
    monkeypatch.setenv("DATAPILOT_MODEL_MODE", "synthetic")
    assert ServingSettings.from_env(tmp_path).model_mode == "synthetic"
    monkeypatch.setenv("DATAPILOT_MODEL_MODE", "typo")
    with pytest.raises(ValueError, match="MODEL_MODE"):
        ServingSettings.from_env(tmp_path)
