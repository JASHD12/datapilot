"""Public, aggregate-only analyst and optional same-origin static frontend."""

import asyncio
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import Counter, Gauge
from pydantic import BaseModel, ConfigDict, Field
from slowapi import Limiter
from starlette.middleware.gzip import GZipMiddleware

from .. import __version__
from ..serving.security import client_address
from ..serving.settings import ServingSettings
from .engine import Engine, LocalPlanner
from .feedback import FeedbackIn, FeedbackStore
from .llm import LLMSettings
from .observability import RecentRequests, TraceStore, counter_values, histogram_quantiles, trace_record
from .planner import RULES_VERSION, Plan
from .prompts import PROMPT_VERSION, prompt_digest
from .responses import Answer, Evaluation, FeedbackOut, Message, Trace
from .router import HybridRouter
from .sandbox import MAX_CHARS, TABLES, SqlSandbox
from .suggestions import Suggester, may_suggest
from .tools import Study

EXAMPLES = [
    {"question": q, "language": lang}
    for q, lang in [
        ("What happens if we review 40 orders?", "en"),
        ("Compare the delivery models.", "en"),
        ("How many orders were delivered late?", "en"),
        ("What are the limitations of the model?", "en"),
        ("What is the refund policy?", "en"),
        ("Quantos pedidos foram entregues com atraso?", "pt"),
        ("Wie viele Bestellungen wurden verspätet geliefert?", "de"),
        ("Which public data source and redistribution license does this workspace use?", "en"),
        ("Summarize the dataset and compare the models.", "en"),
        ("How many reviews are in each rating group?", "en"),
        ("What is the delivery duration error?", "en"),
    ]
]
MODEL_VERSION = RULES_VERSION


class Context(BaseModel):
    """What a follow-up may carry from the previous answer: its validated plan, never its text."""

    model_config = ConfigDict(extra="forbid", strict=True)
    previous_plan: Plan | None = None


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    question: str = Field(min_length=2, max_length=512, examples=[EXAMPLES[0]["question"]])
    language: Literal["en", "pt", "de", "hi"] = "en"
    context: Context | None = None


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    question: str = Field(min_length=2, max_length=512, examples=["Which license does the data use?"])


class Sql(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    sql: str = Field(min_length=1, max_length=MAX_CHARS, examples=["SELECT late, count(*) AS orders FROM sample_v1 GROUP BY late"])


def frontend_dir() -> Path:
    return Path(os.getenv("DATAPILOT_ROOT", Path(__file__).resolve().parents[3])) / "frontend"


def _bounded(name: str, default: str, low: float, high: float) -> float:
    value = float(os.environ.get(name, default))
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low:g} and {high:g}.")
    return value


class Analyst:
    def __init__(self, frontend: Path, release_id: str = "", on_event: Any = None):
        models = os.environ.get("DATAPILOT_RETRIEVAL_DIR")
        self.study = Study(frontend, Path(models) if models else None)
        manifest = os.environ.get("DATAPILOT_PLANNER_MANIFEST")
        self.model_version = MODEL_VERSION
        self.llm = LLMSettings.from_env()
        card = self.study.marts.schema_card()
        self.prompt_sha256 = prompt_digest(card)
        self.router: HybridRouter | None = None
        if self.llm.mode != "off":
            self.router = HybridRouter(self.llm, card, self.study.marts.names, release_id, on_event=on_event)
        if manifest:
            planner = LocalPlanner(Path(manifest), frontend.parent / "training" / "prompt.txt")
            self.engine = Engine(self.study, planner)
            self.model_version = planner.version
        else:
            self.engine = Engine(self.study, router=self.router)
        report = json.loads((frontend / "analyst-suggestions.json").read_text())
        thresholds = {name: row["tuned_threshold"] if row["on"] else None for name, row in report["methods"].items()}
        self.suggester = Suggester(self.study.index.encoder, thresholds)
        self.slots = threading.BoundedSemaphore(2)
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analyst")
        self.ready = True
        self.timeout = 30.0
        # Bounded admission queue: a few requests may wait briefly for a slot before a 503.
        self.queue_size = int(_bounded("DATAPILOT_ANALYST_QUEUE", "4", 0, 32))
        self.queue_wait = _bounded("DATAPILOT_ANALYST_QUEUE_WAIT", "5", 0, 30)
        self.waiting = 0
        self.started_at = datetime.now(UTC)

    def planner_info(self) -> dict[str, Any]:
        if self.router is None:
            return {"rules": self.model_version, "llm_mode": "off", "prompt_version": PROMPT_VERSION}
        info = self.router.describe()
        return {"rules": self.model_version, "llm_mode": info["mode"], "prompt_version": PROMPT_VERSION, "llm": info}

    def version(self) -> dict:
        return {
            "version": __version__,
            "model_version": self.model_version,
            "retrieval": self.study.method,
            "passages": len(self.study.index.passages),
            "tool_schema": "v1",
            "max_tools": 4,
            "timeout_seconds": self.timeout,
            "marts": self.study.marts.available,
            "llm_mode": self.router.mode if self.router else "off",
            "prompt_sha256": self.prompt_sha256,
        }

    def run(self, body: Question, request_id: str, visitor: str = "local") -> dict:
        started = time.monotonic()
        previous = body.context.previous_plan if body.context else None
        result = self.engine.run(body.question, body.language, started + self.timeout, previous, visitor)
        stages = result.pop("stage_ms", {})
        if may_suggest(result):
            began = time.monotonic()
            if close := self.suggester.suggest(body.question):
                result["suggestions"] = close
            stages["suggest"] = round((time.monotonic() - began) * 1000, 3)
        return {
            **result,
            "request_id": request_id,
            "model_version": self.model_version,
            "planner": self.planner_info(),
            "estimated_cost_eur": 0.0,
            "cost_scope": "No metered inference calls. Hosting and hardware excluded."
            if result.get("route") != "llm"
            else "Free-tier provider quota. Hosting and hardware excluded.",
            "timings": {"total_ms": round((time.monotonic() - started) * 1000, 3), "stages": stages},
        }

    def explain(self, body: Evidence) -> dict:
        started = time.monotonic()
        result = self.study.index.explain(body.question, self.study.method, self.study.threshold)
        return {**result, "ms": round((time.monotonic() - started) * 1000, 3)}

    async def admit(self) -> tuple[bool, float]:
        """Take a slot, waiting up to ``queue_wait`` seconds if at most ``queue_size`` others wait."""
        started = time.monotonic()
        if self.slots.acquire(blocking=False):
            return True, 0.0
        if self.waiting >= self.queue_size or self.queue_wait <= 0:
            return False, 0.0
        self.waiting += 1
        try:
            while time.monotonic() - started < self.queue_wait:
                await asyncio.sleep(0.02)
                if self.slots.acquire(blocking=False):
                    return True, (time.monotonic() - started) * 1000
            return False, (time.monotonic() - started) * 1000
        finally:
            self.waiting -= 1


def install_analyst(app: FastAPI, settings: ServingSettings, limiter: Limiter) -> None:
    frontend = frontend_dir()
    registry = app.state.serving.metrics.registry
    agreement = Counter(
        "datapilot_planner_agreement",
        "Shadow comparison of the LLM proposal with the rule outcome. Counts only, never text.",
        ["result"],
        registry=registry,
    )
    analyst = Analyst(frontend, settings.release_id or "", on_event=lambda kind, label: agreement.labels(label).inc())
    app.state.analyst = analyst
    outcomes = Counter(
        "datapilot_analyst_outcomes",
        "Analyst decisions and service errors",
        ["outcome"],
        registry=registry,
    )
    feedback_total = Counter("datapilot_feedback", "Answer ratings", ["rating"], registry=registry)
    Gauge("datapilot_analyst_queue_depth", "Requests waiting for an analyst slot", registry=registry).set_function(
        lambda: analyst.waiting
    )
    traces = TraceStore()
    recent = RecentRequests()
    store = FeedbackStore(settings.state_dir)
    app.state.feedback = store

    @app.get("/v1/analyst/examples", tags=["analyst"])
    def examples() -> dict:
        return {"examples": EXAMPLES}

    @app.get("/v1/analyst/version", tags=["analyst"])
    def version() -> dict:
        return {**analyst.version(), "sql_sandbox": settings.sql_sandbox, "mcp": settings.mcp}

    install_sandbox(app, settings, limiter)

    @app.get("/v1/analyst/schema", tags=["analyst"])
    def schema() -> dict:
        """Aggregate tables that guarded SQL may read, with definitions and build provenance."""
        return analyst.study.marts.schema_card()

    @app.get("/v1/evaluations/latest", tags=["analyst"], response_model=Evaluation)
    def evaluation() -> JSONResponse:
        report = frontend / "analyst-evaluation.json"
        if not report.is_file():
            return JSONResponse({"detail": "No evaluation published."}, status_code=503)
        return JSONResponse(json.loads(report.read_text()))

    @app.get(
        "/v1/traces/{trace_id}", tags=["operations"], response_model=Trace, responses={404: {"model": Message}}
    )
    def trace(trace_id: str) -> JSONResponse:
        record = traces.get(trace_id) if len(trace_id) == 32 and trace_id.isalnum() else None
        if record is None:
            return JSONResponse({"detail": "Unknown or expired trace."}, status_code=404)
        return JSONResponse(record)

    @app.get("/v1/feedback", tags=["analyst"])
    def feedback_notice() -> dict:
        return store.describe()

    @app.post("/v1/feedback", tags=["analyst"], response_model=FeedbackOut, responses={404: {"model": Message}})
    @limiter.limit(settings.analyst_rate_limit)
    def feedback(request: Request, body: FeedbackIn) -> JSONResponse:
        meta = recent.claim(body.request_id)
        if meta is None:
            return JSONResponse({"detail": "Unknown, expired or already rated request id."}, status_code=404)
        feedback_total.labels(body.rating).inc()
        stored = store.record(body, {**meta, "release_id": settings.release_id})
        return JSONResponse({"recorded": True, "stored_row": stored, "question_stored": stored and body.include_question})

    @app.get("/v1/ops/summary", tags=["operations"])
    def ops_summary() -> dict:
        now = datetime.now(UTC)
        return {
            "version": __version__,
            "release_id": settings.release_id,
            "started_at": analyst.started_at.isoformat(timespec="seconds"),
            "uptime_seconds": round((now - analyst.started_at).total_seconds()),
            "ready": analyst.ready,
            "planner": analyst.planner_info(),
            "marts": analyst.study.marts.available,
            "outcomes": counter_values(registry, "datapilot_analyst_outcomes", "outcome"),
            "planner_agreement": counter_values(registry, "datapilot_planner_agreement", "result"),
            "feedback": counter_values(registry, "datapilot_feedback", "rating"),
            "latency": histogram_quantiles(registry, "datapilot_http_request_duration_seconds", "/v1/analyst/ask"),
            "queue": {"size": analyst.queue_size, "wait_seconds": analyst.queue_wait, "depth": analyst.waiting},
            "rate_limit_keys_last_hour": app.state.client_keys.tracker.count(),
            "scope": "This process since it started. Counters reset on restart; history lives on the status branch.",
        }

    @app.post("/v1/analyst/evidence", tags=["analyst"])
    @limiter.limit(settings.analyst_rate_limit)
    async def evidence(request: Request, body: Evidence) -> JSONResponse:
        """Scores and ranks of the ten closest passages at each search stage, and the threshold decision."""
        admitted, _ = await analyst.admit() if analyst.ready else (False, 0.0)
        if not admitted:
            return JSONResponse({"detail": "The service is busy."}, status_code=503, headers={"Retry-After": "5"})
        try:
            future = analyst.pool.submit(analyst.explain, body)
        except RuntimeError:
            analyst.slots.release()
            return JSONResponse({"detail": "The service is stopping."}, status_code=503)
        future.add_done_callback(lambda _: analyst.slots.release())
        try:
            return JSONResponse(await asyncio.wait_for(asyncio.wrap_future(future), timeout=analyst.timeout))
        except Exception:
            return JSONResponse({"detail": "The search failed."}, status_code=503, headers={"Retry-After": "5"})

    @app.post(
        "/v1/analyst/ask",
        tags=["analyst"],
        response_model=Answer,
        responses={
            429: {"model": Message, "description": "Too many requests from this visitor"},
            503: {"model": Answer, "description": "No free slot. Retry after the time in Retry-After"},
            504: {"model": Answer, "description": "The question took longer than 30 seconds"},
        },
    )
    @limiter.limit(settings.analyst_rate_limit)
    async def ask(request: Request, body: Question) -> JSONResponse:
        request_id = request.state.request_id
        received = time.monotonic()

        def unavailable(reason: str, code: int) -> JSONResponse:
            outcomes.labels(reason).inc()
            return JSONResponse(
                {
                    "request_id": request_id,
                    "status": "unavailable",
                    "reason": reason,
                    "answer": "No result is available. Please retry shortly.",
                    "facts": [],
                    "citations": [],
                    "tools": [],
                    "model_version": analyst.model_version,
                    "timings": {},
                    "estimated_cost_eur": None,
                },
                status_code=code,
                headers={"Retry-After": "5"},
            )

        if not analyst.ready:
            return unavailable("busy", 503)
        admitted, queue_ms = await analyst.admit()
        if not admitted:
            return unavailable("busy", 503)
        visitor = app.state.client_keys.digest(client_address(request, settings.proxy_hops))
        try:
            future = analyst.pool.submit(analyst.run, body, request_id, visitor)
        except RuntimeError:
            analyst.slots.release()
            return unavailable("offline", 503)
        # The worker owns its slot until it exits, even after a timeout or disconnect.
        future.add_done_callback(lambda _: analyst.slots.release())
        try:
            result = await asyncio.wait_for(asyncio.wrap_future(future), timeout=analyst.timeout)
        except TimeoutError:
            return unavailable("timeout", 504)
        except Exception:
            return unavailable("tool_error", 503)
        outcomes.labels(result["status"]).inc()
        trace_id = traces.new_id()
        total_ms = round((time.monotonic() - received) * 1000, 3)
        timings = result.setdefault("timings", {})
        timings["queue_ms"] = round(queue_ms, 3)
        traces.add(trace_id, trace_record(trace_id, {**result, "stage_ms": timings.get("stages", {})}, total_ms, queue_ms))
        result["trace_id"] = trace_id
        recent.add(
            request_id,
            {
                "status": result.get("status"),
                "route": result.get("route"),
                "decision": result.get("decision"),
                "model_version": result.get("model_version"),
            },
        )
        return JSONResponse(result)


def install_sandbox(app: FastAPI, settings: ServingSettings, limiter: Limiter) -> None:
    """Add POST /v1/analyst/sql. Without the switch the route answers 404 and is not documented."""
    sandbox = SqlSandbox(app.state.analyst.study.frames(TABLES)) if settings.sql_sandbox else None
    app.state.sandbox = sandbox
    outcomes = Counter(
        "datapilot_sql_sandbox",
        "Visitor SQL by outcome. Counts only, never text.",
        ["outcome"],
        registry=app.state.serving.metrics.registry,
    )

    @app.post("/v1/analyst/sql", tags=["analyst"], include_in_schema=settings.sql_sandbox)
    @limiter.limit(settings.sql_rate_limit)
    async def sql(request: Request, body: Sql) -> JSONResponse:
        """Run one SELECT over the six published study tables. Allowed: 3 table references, 200 rows, 1 second."""
        if sandbox is None:
            return JSONResponse({"detail": "The SQL sandbox is off."}, status_code=404)

        def unavailable(reason: str) -> JSONResponse:
            outcomes.labels(reason).inc()
            detail = "Another query is running. Try again in a moment."
            return JSONResponse({"detail": detail}, status_code=503, headers={"Retry-After": "2"})

        if not await sandbox.admit():
            return unavailable("busy")
        try:
            future = sandbox.pool.submit(sandbox.run, body.sql)
        except RuntimeError:
            sandbox.slot.release()
            return unavailable("offline")
        # The worker owns the slot until it ends, even after a disconnect.
        future.add_done_callback(lambda _: sandbox.slot.release())
        try:
            result = await asyncio.wait_for(asyncio.wrap_future(future), timeout=10)
        except Exception:
            return unavailable("error")
        outcomes.labels(result["status"]).inc()
        return JSONResponse(result)


def create_public_app() -> FastAPI:
    from ..serving.app import install_serving
    from .mcp_server import install_mcp, mcp_lifespan

    app = FastAPI(
        title="DataPilot operations analyst",
        version=__version__,
        lifespan=mcp_lifespan,
        description="""[Open the delivery simulator](/#analyst) · [Explore evaluations](/#evaluations) · [Service status](/#status)

### Try a review decision

Open **POST /v1/analyst/ask**, choose **Try it out** and execute this request.

```json
{"question":"What happens if we review 40 orders?","language":"en"}
```

Check the decision, tool results and supporting evidence. Change 40 to 80 to compare the extra work.
Try **What is the refund policy?** to see a refusal outside the historical dataset.
Use public examples only and keep personal information out of questions.
""",
    )
    settings = install_serving(app).settings
    if settings.mcp:
        install_mcp(app, settings)
    # Outermost. Starlette leaves fonts, images and event streams as they are.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=6)
    app.mount("/", StaticFiles(directory=frontend_dir(), html=True), name="frontend")
    return app
