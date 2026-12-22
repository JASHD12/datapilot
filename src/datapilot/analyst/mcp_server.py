"""A read-only MCP endpoint, so an AI client can call the study tools over HTTP.

Every tool goes through what the HTTP API uses: the validated plan, the analyst's slots and queue, the
sandbox for SQL and a rate limit for each visitor. The endpoint keeps no session and stores no input.
"""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal, TypeVar

from fastapi import FastAPI
from limits import parse
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from prometheus_client import Counter
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from .. import __version__
from ..serving.models import OrderIn
from ..serving.security import client_address
from ..serving.settings import ServingSettings
from .planner import Intent, Plan
from .sandbox import MAX_CHARS, TABLES

PATH = "/mcp"
LOCAL = ("127.0.0.1", "localhost", "[::1]")
INSTRUCTIONS = (
    "Read-only tools over a historical study of delivered Olist orders. Results describe published samples, not live "
    "operations. The 400-order sample holds 11 late orders, too few to rank two review lists. State these limits when "
    "you use a number."
)
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
Result = TypeVar("Result")


def security(settings: ServingSettings) -> TransportSecuritySettings:
    """Who may call: pages on an allowed origin, and any client that is not a browser.

    Behind a trusted proxy the proxy already routes by host name. Without one the server only answers to a local
    host name, so a foreign page cannot reach it by pointing its own name at this machine.
    """
    own = os.environ.get("SPACE_HOST")  # Hugging Face sets it to the public name of the Space.
    return TransportSecuritySettings(
        validate_host=settings.proxy_hops == 0,
        allowed_hosts=[entry for host in LOCAL for entry in (host, host + ":*")],
        allowed_origins=[
            *settings.cors_origins,
            *([f"https://{own}"] if own else []),
            *(f"http://{host}:*" for host in LOCAL),
        ],
    )


class Endpoint:
    """The MCP transport behind the same rate limit for each visitor as the question route."""

    def __init__(self, app: FastAPI, settings: ServingSettings, server: MCPServer):
        self.app = app
        self.limit = parse(settings.analyst_rate_limit)
        self.route = Route(PATH, endpoint=self, include_in_schema=False)
        inner = server.streamable_http_app(
            streamable_http_path=PATH,
            stateless_http=True,
            json_response=True,
            transport_security=security(settings),
            max_request_body_size=64 * 1024,
        )
        self.handler = next(route.app for route in inner.routes if isinstance(route, Route) and route.path == PATH)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        scope["route"] = self.route  # Request metrics and logs name the path by its route.
        key = self.app.state.client_keys(Request(scope))
        if scope["method"] == "POST" and not self.app.state.limiter.limiter.hit(self.limit, key, "mcp"):
            response = JSONResponse(
                {"detail": "Rate limit exceeded. Retry later."}, status_code=429, headers={"Retry-After": "60"}
            )
            await response(scope, receive, send)
            return
        await self.handler(scope, receive, send)


def build_server(app: FastAPI, settings: ServingSettings) -> MCPServer:
    analyst, serving, sandbox = app.state.analyst, app.state.serving, app.state.sandbox
    calls = Counter(
        "datapilot_mcp_calls",
        "MCP tool calls by tool and outcome. Counts only, never arguments.",
        ["tool", "outcome"],
        registry=serving.metrics.registry,
    )
    # No log level: the SDK must not change the logging of this process.
    server = MCPServer("DataPilot", version=__version__, instructions=INSTRUCTIONS, log_level=None)

    async def run(tool: str, work: Callable[[], Result]) -> Result:
        """Run in one of the analyst's two slots. The worker keeps the slot until it ends."""
        admitted, _ = await analyst.admit() if analyst.ready else (False, 0.0)
        if not admitted:
            calls.labels(tool, "busy").inc()
            raise ToolError("The service is busy. Try again in a few seconds.")
        try:
            future = analyst.pool.submit(work)
        except RuntimeError as exc:
            analyst.slots.release()
            raise ToolError("The service is stopping.") from exc
        future.add_done_callback(lambda _: analyst.slots.release())
        try:
            result = await asyncio.wait_for(asyncio.wrap_future(future), timeout=analyst.timeout)
        except Exception as exc:
            calls.labels(tool, "error").inc()
            raise ToolError("The tool failed. No result is available.") from exc
        calls.labels(tool, "ok").inc()
        return result

    async def study(name: str, intent: Intent, question: str = "", **values: Any) -> dict[str, Any]:
        plan = Plan(intents=[intent], **values)
        out = await run(name, lambda: analyst.study.execute(intent, plan, question))
        trace = out["trace"]
        return {
            "answer": out["answer"] or "No passage is close enough to answer from.",
            "result": trace["result"],
            # For an aggregate the citation only repeats the result.
            "citations": out["citations"] if intent in ("search", "card") else [],
            "sql": trace["sql"],
            "parameters": trace["parameters"],
        }

    @server.tool(annotations=READ_ONLY)
    async def get_dataset_summary() -> dict[str, Any]:
        """Order counts of the study: raw file, eligible orders, training rows, purged rows and the test period."""
        return await study("get_dataset_summary", "summary")

    @server.tool(annotations=READ_ONLY)
    async def compare_delivery_models() -> dict[str, Any]:
        """Late orders found and missed, false alarms, precision and recall of each late-delivery model."""
        return await study("compare_delivery_models", "compare")

    @server.tool(annotations=READ_ONLY)
    async def simulate_review_queue(
        capacity: Annotated[int, Field(ge=0, le=400, strict=True, description="Orders to review, of 400")],
    ) -> dict[str, Any]:
        """Late orders found by three review lists and by chance when only part of the 400 sampled orders can be checked."""
        return await study("simulate_review_queue", "queue", capacity=capacity)

    @server.tool(annotations=READ_ONLY)
    async def query_delivery_metrics(
        metric: Annotated[
            Literal["orders", "duration", "reviews", "volume"],
            Field(description="orders: late orders. duration: error of the duration models. reviews: rating groups. "
                  "volume: orders in the raw history."),
        ],
    ) -> dict[str, Any]:
        """One group of historical delivery figures."""
        return await study("query_delivery_metrics", "metrics", metric=metric)

    @server.tool(annotations=READ_ONLY)
    async def search_evidence(
        question: Annotated[str, Field(min_length=2, max_length=512, description="A question about the study")],
    ) -> dict[str, Any]:
        """Up to three passages of the study's notes and review excerpts, or none when no passage is close enough."""
        return await study("search_evidence", "search", question)

    @server.tool(annotations=READ_ONLY)
    async def get_model_card() -> dict[str, Any]:
        """Inputs, training rows, label cutoff and limitations of the late-delivery model."""
        return await study("get_model_card", "card")

    @server.tool(annotations=READ_ONLY)
    async def score_order(
        order_value: Annotated[float, Field(ge=0, le=1_000_000, description="Price of the items, in BRL")],
        freight_value: Annotated[float, Field(ge=0, le=100_000, description="Freight, in BRL")],
        promised_days: Annotated[float, Field(ge=0, le=365, description="Days from purchase to the promised date")],
        items_count: Annotated[int, Field(ge=1, le=1_000, description="Items in the order")],
    ) -> dict[str, Any]:
        """Uncalibrated late-delivery score of one order, with the contribution of each input."""
        from ..serving.app import _frame, _model_ref, _warnings, risk_band

        order = OrderIn.model_validate(
            {
                "order_value": order_value,
                "freight_value": freight_value,
                "promised_days": promised_days,
                "items_count": items_count,
            }
        )
        bundle = serving.bundle
        row = await run("score_order", lambda: bundle.predict("late_delivery", _frame(bundle, [order]))[0])
        score = min(max(row["value"], 0.0), 1.0)
        return {
            "late_probability": score,
            "risk_band": risk_band(score),
            "reasons": row["reasons"],
            "warnings": _warnings(bundle, order),
            "model": _model_ref(bundle, "late_delivery").model_dump(),
            "note": "late_probability is an uncalibrated score. Risk bands are illustrative.",
        }

    if sandbox is not None:
        sql_limit = parse(settings.sql_rate_limit)
        tables = "; ".join(f"{t['name']} ({', '.join(c['name'] for c in t['columns'])})" for t in sandbox.schema())

        async def query_tables(
            sql: Annotated[str, Field(min_length=1, max_length=MAX_CHARS, description="One SELECT statement")],
            ctx: Context,
        ) -> dict[str, Any]:
            request = ctx.request_context.request
            key = app.state.client_keys.digest(client_address(request, settings.proxy_hops) if request else "local")
            if not app.state.limiter.limiter.hit(sql_limit, key, "mcp-sql"):
                calls.labels("query_tables", "limited").inc()
                raise ToolError("Rate limit exceeded. Try again in a minute.")
            if not await sandbox.admit():
                calls.labels("query_tables", "busy").inc()
                raise ToolError("Another query is running. Try again in a moment.")
            try:
                future = sandbox.pool.submit(sandbox.run, sql)
            except RuntimeError as exc:
                sandbox.slot.release()
                raise ToolError("The service is stopping.") from exc
            future.add_done_callback(lambda _: sandbox.slot.release())
            result: dict[str, Any] = await asyncio.wrap_future(future)
            calls.labels("query_tables", result["status"]).inc()
            return {key: value for key, value in result.items() if key != "chart"}

        server.add_tool(
            query_tables,
            description=f"Run one SELECT over {len(TABLES)} published study tables: {tables}. At most 3 table references, "
            "200 rows and 1 second. A refused query returns status 'rejected' with the reason.",
            annotations=READ_ONLY,
        )
    return server


def install_mcp(app: FastAPI, settings: ServingSettings) -> None:
    """Add /mcp. Call it before the static files are mounted at /."""
    server = build_server(app, settings)
    app.state.mcp = server
    # A plain route: a mounted app would answer /mcp with a redirect to /mcp/.
    app.router.routes.append(Endpoint(app, settings, server).route)


@asynccontextmanager
async def mcp_lifespan(app: FastAPI) -> AsyncIterator[None]:
    """The transport needs a task group for as long as the app runs."""
    server = getattr(app.state, "mcp", None)
    if server is None:
        yield
        return
    async with server.session_manager.run():
        yield
