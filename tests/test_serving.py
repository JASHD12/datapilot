import io

import pytest
from fastapi.testclient import TestClient

from datapilot.serving import create_serving_app
from datapilot.serving.bundle import BundleError, ModelBundle
from datapilot.serving.monitoring import psi
from datapilot.serving.settings import ServingSettings

ORDER = {"order_value": 120, "freight_value": 15.5, "distance_km": 900, "promised_days": 4, "items_count": 2, "category": "home"}


@pytest.fixture(scope="module")
def shared_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("serving")


def make_client(tmp_path, **overrides):
    settings = ServingSettings(state_dir=tmp_path, rate_limit=overrides.pop("rate_limit", "1000/minute"), **overrides)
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
    [{**ORDER, "order_value": -1}, {**ORDER, "delivery_days": 3}, {**ORDER, "review_rating": 5}, {"distance_km": "far"}],
)
def test_invalid_or_outcome_inputs_are_rejected(client, payload):
    assert client.post("/v1/predict/late-delivery", json=payload).status_code == 422


def test_batch_json_and_csv(client):
    r = client.post("/v1/predict/batch", json={"orders": [ORDER, {**ORDER, "distance_km": 10}]})
    assert r.status_code == 200 and r.json()["count"] == 2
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


def test_cors_allows_pages_origin_only(client):
    ok = client.options("/v1/predict/late-delivery", headers={"Origin": "https://jashdeep-datapilot.pages.dev", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "https://jashdeep-datapilot.pages.dev"
    other = client.options("/v1/predict/late-delivery", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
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
    from datapilot.data import demo_frame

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
    assert c.post("/v1/predict/late-delivery", json=ORDER).status_code == 200
    assert c.get("/api/health").status_code == 200
