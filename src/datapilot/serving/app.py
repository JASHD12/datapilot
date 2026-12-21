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
from typing import Any, Literal

import pandas as pd
from fastapi import APIRouter, Depends, FastAPI, File, Header, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Gauge, Histogram, generate_latest
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded

from .. import __version__
from ..analyst.responses import Ready
from .body_limit import ServingBodyLimit
from .bundle import TASKS, ModelBundle, load_or_train
from .models import BatchIn, BatchOut, BatchRow, DeliveryDaysOut, LateDeliveryOut, ModelRef, OrderIn
from .monitoring import Channel, Event, PredictionLog, drift_report
from .security import SECURITY_HEADERS, ClientKeys, cache_control, content_security_policy
from .settings import ServingSettings

logger = logging.getLogger("datapilot.serving")
if not logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


# What an MCP client in a browser sends besides the content type.
MCP_HEADERS = ("Mcp-Protocol-Version", "Mcp-Session-Id", "Mcp-Method", "Mcp-Name")


def risk_band(probability: float) -> Literal["low", "medium", "high"]:
    return "low" if probability < 0.2 else "medium" if probability < 0.5 else "high"


class Metrics:
    """Per-app registry so repeated app creation (tests) never collides on metric names."""

    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "datapilot_http_requests_total", "HTTP requests", ["method", "path", "status"], registry=self.registry
        )
        self.latency = Histogram(
            "datapilot_http_request_duration_seconds",
            "Request latency",
            ["path"],
            registry=self.registry,
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
        )
        self.predictions = Counter(
            "datapilot_predictions_total", "Predictions served", ["model"], registry=self.registry
        )
        self.late_probability = Histogram(
            "datapilot_late_probability",
            "Distribution of uncalibrated late-delivery scores",
            registry=self.registry,
            buckets=(0.05, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9, 1.0),
        )


class ServingState:
    def __init__(self, bundle: ModelBundle, log: PredictionLog | None, settings: ServingSettings, metrics: Metrics):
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
        data_source=bundle.manifest["data_source"],
        artifact_sha256=bundle.manifest.get("artifact_sha256"),
    )


def _frame(bundle: ModelBundle, orders: list[OrderIn]) -> pd.DataFrame:
    if bundle.manifest.get("artifact_sha256"):
        expected = set(bundle.features)
        for order in orders:
            if order.model_fields_set != expected or set(order.model_dump(exclude_none=True)) != expected:
                raise HTTPException(422, "Olist requires exactly these inputs: " + ", ".join(bundle.features))
    return pd.DataFrame([o.model_dump() for o in orders])


def _warnings(bundle: ModelBundle, order: OrderIn, days: float | None = None) -> list[str]:
    ranges = bundle.models["late_delivery"].meta.get("feature_ranges", {})
    outside = [name for name, bounds in ranges.items() if not bounds["min"] <= getattr(order, name) <= bounds["max"]]
    result = ["Inputs outside training ranges: " + ", ".join(outside)] if outside else []
    if days is not None and days < 0:
        result.append("Invalid negative duration from extrapolation. Do not use this estimate.")
    if bundle.synthetic:
        result.append("Synthetic demonstration only.")
    return result


def build_router(settings: ServingSettings, limiter: Limiter) -> APIRouter:
    router = APIRouter()

    def state_of(request: Request) -> ServingState:
        state: ServingState = request.app.state.serving
        return state

    def require_key(x_api_key: str | None = Header(default=None)) -> None:
        if settings.api_key and not (x_api_key and secrets.compare_digest(x_api_key, settings.api_key)):
            raise HTTPException(401, "A valid X-API-Key header is required.")

    def record(state: ServingState, channel: Channel, events: list[Event]) -> None:
        if state.log is not None:
            clean: list[Event] = []
            for model, order, output in events:
                metadata = state.bundle.models[model].meta
                inputs = {k: order.get(k) for k in metadata["features"]}
                # Never store arbitrary free text supplied as a category.
                if "category" in inputs and inputs["category"] is not None:
                    known = metadata.get("reference", {}).get("category", {}).get("proportions", {})
                    if inputs["category"] not in known:
                        inputs["category"] = "(other)"
                clean.append((model, inputs, output))
            state.log.record_many(clean, state.bundle.version, state.bundle.synthetic, channel)
        for model, _, output in events:
            state.metrics.predictions.labels(model).inc()
            if model == "late_delivery":
                state.metrics.late_probability.observe(output)

    @router.get("/health", tags=["ops"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/ready", tags=["ops"], response_model=Ready, responses={503: {"model": Ready}})
    def ready(request: Request) -> JSONResponse:
        state = state_of(request)
        analyst_ready = bool(request.app.state.analyst.ready)
        models_ready = set(state.bundle.models) == set(TASKS)
        log_ready = state.log is None or state.log.writable()
        ok = models_ready and log_ready and analyst_ready
        return JSONResponse(
            {
                "ready": ok,
                "release_id": settings.release_id,
                "bundle_version": state.bundle.version,
                "synthetic": state.bundle.synthetic,
                "models_ready": models_ready,
                "analyst_ready": analyst_ready,
                "logging_enabled": settings.log_predictions,
                "log_writable": log_ready if settings.log_predictions else None,
            },
            status_code=200 if ok else 503,
        )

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
        result = state.bundle.predict("late_delivery", _frame(state.bundle, [order]))[0]
        probability = min(max(result["value"], 0.0), 1.0)
        record(state, "single", [("late_delivery", order.model_dump(), probability)])
        return LateDeliveryOut(
            request_id=request.state.request_id,
            model=_model_ref(state.bundle, "late_delivery"),
            late_probability=probability,
            warnings=_warnings(state.bundle, order),
            risk_band=risk_band(probability),
            reasons=result["reasons"],
        )

    @router.post("/v1/predict/delivery-days", response_model=DeliveryDaysOut, tags=["predict"])
    @limiter.limit(settings.rate_limit)
    def delivery_days(request: Request, order: OrderIn) -> DeliveryDaysOut:
        state = state_of(request)
        result = state.bundle.predict("delivery_days", _frame(state.bundle, [order]))[0]
        days = result["value"]
        record(state, "single", [("delivery_days", order.model_dump(), days)])
        return DeliveryDaysOut(
            request_id=request.state.request_id,
            model=_model_ref(state.bundle, "delivery_days"),
            predicted_days=days,
            warnings=_warnings(state.bundle, order, days),
            reasons=result["reasons"],
        )

    def run_batch(request: Request, orders: list[OrderIn]) -> BatchOut:
        state = state_of(request)
        if len(orders) > settings.max_batch_rows:
            raise HTTPException(413, f"At most {settings.max_batch_rows} orders per batch.")
        frame = _frame(state.bundle, orders)
        late = state.bundle.predict("late_delivery", frame, top_k=0)
        days = state.bundle.predict("delivery_days", frame, top_k=0)
        rows = []
        events: list[Event] = []
        for order, late_result, days_result in zip(orders, late, days, strict=True):
            p = min(max(late_result["value"], 0.0), 1.0)
            duration = days_result["value"]
            rows.append(
                BatchRow(
                    late_probability=p,
                    risk_band=risk_band(p),
                    predicted_days=duration,
                    warnings=_warnings(state.bundle, order, duration),
                )
            )
            values = order.model_dump()
            events.extend([("late_delivery", values, p), ("delivery_days", values, duration)])
        record(state, "batch", events)
        return BatchOut(
            request_id=request.state.request_id,
            model_version=state.bundle.version,
            synthetic=state.bundle.synthetic,
            models={task: _model_ref(state.bundle, task) for task in TASKS},
            count=len(rows),
            predictions=rows,
        )

    @router.post("/v1/predict/batch", response_model=BatchOut, tags=["predict"], dependencies=[Depends(require_key)])
    @limiter.limit(settings.rate_limit)
    def batch(request: Request, body: BatchIn) -> BatchOut:
        return run_batch(request, body.orders)

    @router.post(
        "/v1/predict/batch/csv", response_model=BatchOut, tags=["predict"], dependencies=[Depends(require_key)]
    )
    @limiter.limit(settings.rate_limit)
    def batch_csv(request: Request, file: UploadFile = File(...)) -> BatchOut:
        content = file.file.read(settings.max_body_bytes + 1)
        if len(content) > settings.max_body_bytes:
            raise HTTPException(413, "CSV exceeds the size limit.")
        try:
            frame = pd.read_csv(BytesIO(content), nrows=settings.max_batch_rows + 1)
            orders = [
                OrderIn.model_validate({k: (None if pd.isna(v) else v) for k, v in row.items()})
                for row in frame.to_dict("records")
            ]
        except Exception as exc:  # noqa: BLE001 - surface any parse/validation problem as one 422
            raise HTTPException(422, f"Invalid CSV: {str(exc).splitlines()[0][:200]}") from exc
        if not orders:
            raise HTTPException(422, "CSV contains no rows.")
        return run_batch(request, orders)

    @router.get("/v1/monitoring/drift", tags=["monitoring"])
    def drift(
        request: Request,
        model: Literal["late_delivery", "delivery_days"] = "late_delivery",
        channel: Channel = "single",
    ) -> dict[str, Any]:
        state = state_of(request)
        if state.log is None:
            return {
                "status": "logging_disabled",
                "model": model,
                "channel": channel,
                "bundle_version": state.bundle.version,
                "synthetic": state.bundle.synthetic,
                "features": {},
            }
        return drift_report(
            state.log,
            state.bundle.models[model].meta.get("reference"),
            model,
            state.bundle.version,
            state.bundle.synthetic,
            channel,
        )

    return router


def install_serving(
    app: FastAPI, settings: ServingSettings | None = None, state_dir: Path | None = None
) -> ServingState:
    """Attach the serving API, middleware and state to an existing FastAPI app."""
    settings = settings or ServingSettings.from_env(state_dir)
    bundle = load_or_train(settings)
    metrics = Metrics()
    keys = ClientKeys(settings.proxy_hops)
    limiter = Limiter(key_func=keys, default_limits=[])
    Gauge(
        "datapilot_rate_limit_keys",
        "Distinct rate-limit keys in the last hour. One or two under real traffic means a proxy hides clients.",
        registry=metrics.registry,
    ).set_function(keys.tracker.count)
    app.state.client_keys = keys
    policy = content_security_policy()
    log = PredictionLog(settings.state_dir / "predictions.sqlite") if settings.log_predictions else None
    state = ServingState(bundle, log, settings, metrics)
    app.state.serving = state
    app.state.limiter = limiter

    async def rate_limited(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            {"detail": "Rate limit exceeded. Retry later."}, status_code=429, headers={"Retry-After": "60"}
        )

    app.add_exception_handler(RateLimitExceeded, rate_limited)
    app.add_middleware(ServingBodyLimit, max_bytes=settings.max_body_bytes)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type", "X-API-Key", "X-Request-ID", *(MCP_HEADERS if settings.mcp else ())],
            expose_headers=["Mcp-Session-Id"] if settings.mcp else [],
        )

    @app.middleware("http")
    async def operations(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        request_id = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex
        request.state.request_id = request_id
        started = time.perf_counter()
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
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if not request.url.path.startswith(("/docs", "/redoc")):  # Swagger UI loads scripts from a CDN.
            response.headers.setdefault("Content-Security-Policy", policy)
        cache = cache_control(request.url.path, request.url.query)
        if cache:
            response.headers.setdefault("Cache-Control", cache)
        if path not in ("/metrics", "/health"):
            logger.info(
                json.dumps(
                    {
                        "event": "request",
                        "request_id": request_id,
                        "method": request.method,
                        "path": path,
                        "status": response.status_code,
                        "ms": round(elapsed * 1000, 2),
                    }
                )
            )
        return response

    app.include_router(build_router(settings, limiter))
    from ..analyst.api import install_analyst

    install_analyst(app, settings, limiter)
    return state


def create_serving_app(settings: ServingSettings | None = None) -> FastAPI:
    app = FastAPI(
        title="DataPilot Serving API",
        version=__version__,
        description="Versioned order-time delivery predictions with reasons, monitoring and metrics.",
    )
    install_serving(app, settings)

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/docs")

    return app
