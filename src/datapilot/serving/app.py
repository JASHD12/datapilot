"""Versioned prediction API plus operational endpoints (health, readiness, metrics, drift)."""

from __future__ import annotations

import json
import logging
import secrets
import sys
import time
import uuid
from collections.abc import Awaitable, Callable
from io import BytesIO
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from .bundle import ModelBundle, load_or_train
from .models import BatchIn, BatchOut, BatchRow, DeliveryDaysOut, LateDeliveryOut, ModelRef, OrderIn
from .monitoring import PredictionLog, drift_report
from .settings import ServingSettings

logger = logging.getLogger("datapilot.serving")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def risk_band(probability: float) -> str:
    return "low" if probability < 0.2 else "medium" if probability < 0.5 else "high"


class Metrics:
    """Per-app registry so repeated app creation (tests) never collides on metric names."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter("datapilot_http_requests_total", "HTTP requests", ["method", "path", "status"], registry=self.registry)
        self.latency = Histogram(
            "datapilot_http_request_duration_seconds", "Request latency", ["path"], registry=self.registry,
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
        )
        self.predictions = Counter("datapilot_predictions_total", "Predictions served", ["model"], registry=self.registry)
        self.late_probability = Histogram(
            "datapilot_late_probability", "Distribution of served late-delivery probabilities", registry=self.registry,
            buckets=(0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0),
        )


class ServingState:
    def __init__(self, bundle: ModelBundle, log: PredictionLog, settings: ServingSettings, metrics: Metrics):
        self.bundle = bundle
        self.log = log
        self.settings = settings
        self.metrics = metrics


def _model_ref(bundle: ModelBundle, name: str) -> ModelRef:
    return ModelRef(
        name=name,
        bundle_version=bundle.version,
        estimator=bundle.models[name].meta["estimator"],
        synthetic=bundle.synthetic,
    )


def _frame(orders: list[OrderIn]) -> pd.DataFrame:
    return pd.DataFrame([o.model_dump() for o in orders])


def build_router(settings: ServingSettings, limiter: Limiter) -> APIRouter:
    router = APIRouter()

    def state_of(request: Request) -> ServingState:
        state: ServingState = request.app.state.serving
        return state

    def require_key(x_api_key: str | None = Header(default=None)) -> None:
        if settings.api_key and not (x_api_key and secrets.compare_digest(x_api_key, settings.api_key)):
            raise HTTPException(401, "A valid X-API-Key header is required.")

    def record(state: ServingState, model: str, order: dict[str, Any], output: float) -> None:
        state.metrics.predictions.labels(model).inc()
        if settings.log_predictions:
            clean = {k: (None if v is None or v != v else v) for k, v in order.items()}
            state.log.record(model, state.bundle.version, clean, output)

    @router.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/ready", tags=["ops"])
    def ready(request: Request) -> JSONResponse:
        state = state_of(request)
        ok = state.log.writable() and bool(state.bundle.models)
        return JSONResponse({"ready": ok, "bundle_version": state.bundle.version}, status_code=200 if ok else 503)

    @router.get("/metrics", tags=["ops"], include_in_schema=False)
    def metrics(request: Request) -> Response:
        return Response(generate_latest(state_of(request).metrics.registry), media_type=CONTENT_TYPE_LATEST)

    @router.get("/v1/models", tags=["models"])
    def models(request: Request) -> dict[str, Any]:
        return state_of(request).bundle.describe()

    @router.post("/v1/predict/late-delivery", response_model=LateDeliveryOut, tags=["predict"])
    @limiter.limit(settings.rate_limit)
    def late_delivery(request: Request, order: OrderIn) -> LateDeliveryOut:
        state = state_of(request)
        result = state.bundle.predict("late_delivery", _frame([order]))[0]
        probability = min(max(result["value"], 0.0), 1.0)
        state.metrics.late_probability.observe(probability)
        record(state, "late_delivery", order.model_dump(), probability)
        return LateDeliveryOut(
            request_id=request.state.request_id,
            model=_model_ref(state.bundle, "late_delivery"),
            late_probability=round(probability, 4),
            risk_band=risk_band(probability),  # type: ignore[arg-type]
            reasons=result["reasons"],
        )

    @router.post("/v1/predict/delivery-days", response_model=DeliveryDaysOut, tags=["predict"])
    @limiter.limit(settings.rate_limit)
    def delivery_days(request: Request, order: OrderIn) -> DeliveryDaysOut:
        state = state_of(request)
        result = state.bundle.predict("delivery_days", _frame([order]))[0]
        days = max(result["value"], 0.0)
        record(state, "delivery_days", order.model_dump(), days)
        return DeliveryDaysOut(
            request_id=request.state.request_id,
            model=_model_ref(state.bundle, "delivery_days"),
            predicted_days=round(days, 2),
            reasons=result["reasons"],
        )

    def run_batch(request: Request, orders: list[OrderIn]) -> BatchOut:
        state = state_of(request)
        if len(orders) > settings.max_batch_rows:
            raise HTTPException(413, f"At most {settings.max_batch_rows} orders per batch.")
        frame = _frame(orders)
        late = state.bundle.predict("late_delivery", frame, top_k=0)
        days = state.bundle.predict("delivery_days", frame, top_k=0)
        rows = []
        for late_result, days_result in zip(late, days):
            p = min(max(late_result["value"], 0.0), 1.0)
            rows.append(BatchRow(late_probability=round(p, 4), risk_band=risk_band(p), predicted_days=round(max(days_result["value"], 0.0), 2)))  # type: ignore[arg-type]
        state.metrics.predictions.labels("batch").inc(len(rows))
        return BatchOut(request_id=request.state.request_id, model_version=state.bundle.version, count=len(rows), predictions=rows)

    @router.post("/v1/predict/batch", response_model=BatchOut, tags=["predict"], dependencies=[Depends(require_key)])
    @limiter.limit(settings.rate_limit)
    def batch(request: Request, body: BatchIn) -> BatchOut:
        return run_batch(request, body.orders)

    @router.post("/v1/predict/batch/csv", response_model=BatchOut, tags=["predict"], dependencies=[Depends(require_key)])
    @limiter.limit(settings.rate_limit)
    def batch_csv(request: Request, file: UploadFile = File(...)) -> BatchOut:
        content = file.file.read(settings.max_body_bytes + 1)
        if len(content) > settings.max_body_bytes:
            raise HTTPException(413, "CSV exceeds the size limit.")
        try:
            frame = pd.read_csv(BytesIO(content), nrows=settings.max_batch_rows + 1)
            orders = [OrderIn.model_validate({k: (None if pd.isna(v) else v) for k, v in row.items()}) for row in frame.to_dict("records")]
        except Exception as exc:  # noqa: BLE001 - surface any parse/validation problem as one 422
            raise HTTPException(422, f"Invalid CSV: {str(exc).splitlines()[0][:200]}") from exc
        if not orders:
            raise HTTPException(422, "CSV contains no rows.")
        return run_batch(request, orders)

    @router.get("/v1/monitoring/drift", tags=["monitoring"])
    def drift(request: Request) -> dict[str, Any]:
        state = state_of(request)
        return drift_report(state.log, state.bundle.manifest["reference"])

    return router


def install_serving(app: FastAPI, settings: ServingSettings | None = None, state_dir: Path | None = None) -> ServingState:
    """Attach the serving API, middleware and state to an existing FastAPI app."""
    settings = settings or ServingSettings.from_env(state_dir)
    bundle = load_or_train(settings.model_dir, settings.state_dir)
    metrics = Metrics()
    limiter = Limiter(key_func=get_remote_address, default_limits=[])
    state = ServingState(bundle, PredictionLog(settings.state_dir / "predictions.sqlite"), settings, metrics)
    app.state.serving = state
    app.state.limiter = limiter

    async def rate_limited(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": "Rate limit exceeded. Retry later."}, status_code=429, headers={"Retry-After": "60"})

    app.add_exception_handler(RateLimitExceeded, rate_limited)
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST"],
                           allow_headers=["Content-Type", "X-API-Key", "X-Request-ID"])

    @app.middleware("http")
    async def operations(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        request_id = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
        declared = request.headers.get("content-length")
        if declared and declared.isdigit() and int(declared) > settings.max_body_bytes:
            response: Response = JSONResponse({"detail": "Request body too large."}, status_code=413)
        else:
            try:
                response = await call_next(request)
            except Exception:  # noqa: BLE001
                logger.exception(json.dumps({"event": "unhandled_error", "request_id": request_id}))
                response = JSONResponse({"detail": "Internal server error.", "request_id": request_id}, status_code=500)
        elapsed = time.perf_counter() - started
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        metrics.requests.labels(request.method, path, str(response.status_code)).inc()
        metrics.latency.labels(path).observe(elapsed)
        response.headers["X-Request-ID"] = request_id
        if path not in ("/metrics", "/health"):
            logger.info(json.dumps({"event": "request", "request_id": request_id, "method": request.method, "path": path,
                                    "status": response.status_code, "ms": round(elapsed * 1000, 2)}))
        return response

    app.include_router(build_router(settings, limiter))
    return state


def create_serving_app(settings: ServingSettings | None = None) -> FastAPI:
    app = FastAPI(
        title="DataPilot Serving API",
        version="0.5.0",
        description="Versioned order-time delivery predictions with reasons, monitoring and metrics.",
    )
    install_serving(app, settings)

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/docs")

    return app
