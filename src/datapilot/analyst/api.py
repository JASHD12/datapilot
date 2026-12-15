"""Public, aggregate-only analyst and optional same-origin static frontend."""

import asyncio
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from prometheus_client import Counter
from pydantic import BaseModel, ConfigDict, Field
from slowapi import Limiter

from .. import __version__
from ..serving.settings import ServingSettings
from .engine import Engine, LocalPlanner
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
MODEL_VERSION = "rules-v1"


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    question: str = Field(min_length=2, max_length=512)
    language: Literal["en", "pt", "de", "hi"] = "en"


def frontend_dir() -> Path:
    return Path(os.getenv("DATAPILOT_ROOT", Path(__file__).resolve().parents[3])) / "frontend"


class Analyst:
    def __init__(self, frontend: Path):
        models = os.environ.get("DATAPILOT_RETRIEVAL_DIR")
        self.study = Study(frontend, Path(models) if models else None)
        manifest = os.environ.get("DATAPILOT_PLANNER_MANIFEST")
        self.model_version = MODEL_VERSION
        if manifest:
            planner = LocalPlanner(Path(manifest), frontend.parent / "training" / "prompt.txt")
            self.engine = Engine(self.study, planner)
            self.model_version = planner.version
        else:
            self.engine = Engine(self.study)
        self.slots = threading.BoundedSemaphore(2)
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="analyst")
        self.ready = True
        self.timeout = 30.0

    def version(self) -> dict:
        return {
            "version": __version__,
            "model_version": self.model_version,
            "retrieval": self.study.method,
            "passages": len(self.study.index.passages),
            "tool_schema": "v1",
            "max_tools": 4,
            "timeout_seconds": self.timeout,
        }

    def run(self, body: Question, request_id: str) -> dict:
        started = time.monotonic()
        result = self.engine.run(body.question, body.language, started + self.timeout)
        return {
            **result,
            "request_id": request_id,
            "model_version": self.model_version,
            "estimated_cost_eur": 0.0,
            "cost_scope": "No metered inference calls. Hosting and hardware excluded.",
            "timings": {"total_ms": round((time.monotonic() - started) * 1000, 3)},
        }


def install_analyst(app: FastAPI, settings: ServingSettings, limiter: Limiter) -> None:
    frontend = frontend_dir()
    analyst = Analyst(frontend)
    app.state.analyst = analyst
    outcomes = Counter(
        "datapilot_analyst_outcomes_total",
        "Analyst decisions and service errors",
        ["outcome"],
        registry=app.state.serving.metrics.registry,
    )

    @app.get("/v1/analyst/examples", tags=["analyst"])
    def examples() -> dict:
        return {"examples": EXAMPLES}

    @app.get("/v1/analyst/version", tags=["analyst"])
    def version() -> dict:
        return analyst.version()

    @app.get("/v1/evaluations/latest", tags=["analyst"])
    def evaluation() -> JSONResponse:
        report = frontend / "analyst-evaluation.json"
        if not report.is_file():
            return JSONResponse({"detail": "No evaluation published."}, status_code=503)
        return JSONResponse(json.loads(report.read_text()))

    @app.post("/v1/analyst/ask", tags=["analyst"])
    @limiter.limit(settings.rate_limit)
    async def ask(request: Request, body: Question) -> JSONResponse:
        request_id = request.state.request_id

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

        if not analyst.ready or not analyst.slots.acquire(blocking=False):
            return unavailable("busy", 503)
        try:
            future = analyst.pool.submit(analyst.run, body, request_id)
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
        return JSONResponse(result)


def create_public_app() -> FastAPI:
    from ..serving.app import install_serving

    app = FastAPI(title="DataPilot operations analyst", version=__version__)
    install_serving(app)
    app.mount("/", StaticFiles(directory=frontend_dir(), html=True), name="frontend")
    return app
