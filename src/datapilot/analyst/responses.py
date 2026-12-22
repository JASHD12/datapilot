"""Response shapes for the API documentation.

The routes return ready JSON, so FastAPI does not run these models on a response: they cannot drop or
reorder a field. `tests/test_responses.py` checks that they name every field of the saved and live answers.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .planner import Plan

Status = Literal["answered", "refused", "clarify", "unavailable"]


class Message(BaseModel):
    detail: str


class Fact(BaseModel):
    label: str
    value: int | float | str
    unit: str
    source: str = Field(description="Published file the value comes from")


class Citation(BaseModel):
    id: str
    title: str
    text: str
    source: str


class ToolCall(BaseModel):
    name: str
    arguments: dict[str, Any]
    sql: str = Field(description="The statement that ran, or empty when the tool runs none")
    parameters: list[Any] = Field(description="Values bound to the placeholders of the statement")
    result: Any


class Decision(BaseModel):
    stage: str = Field(description="Where the outcome was decided, for example blocklist, rules or retrieval_threshold")
    code: str
    llm: dict[str, Any] | None = Field(default=None, description="Present only when a hosted model was asked")


class Planner(BaseModel):
    rules: str
    llm_mode: str
    prompt_version: str
    llm: dict[str, Any] | None = None


class Timings(BaseModel):
    total_ms: float | None = None
    stages: dict[str, float] | None = None
    queue_ms: float | None = Field(default=None, description="Wait for one of the two analyst slots")


class Suggestion(BaseModel):
    question: str
    tool: str


class Answer(BaseModel):
    """An answer, a refusal or a request for clarification. `status` says which."""

    status: Status
    answer: str
    reason: str | None = Field(default=None, description="Only with status unavailable")
    facts: list[Fact]
    citations: list[Citation]
    tools: list[ToolCall] = Field(description="Tools that ran. Empty after a refusal by the rules")
    repaired: bool | None = Field(default=None, description="The proposed plan was replaced by the rule plan")
    decision: Decision | None = None
    route: str | None = None
    plan: Plan | None = Field(default=None, description="Send it back as context.previous_plan to ask a follow-up")
    table: list[dict[str, Any]] | None = None
    chart: dict[str, Any] | None = None
    suggestions: list[Suggestion] | None = Field(
        default=None, description="Supported questions close to one that the rules stopped"
    )
    request_id: str
    trace_id: str | None = None
    model_version: str
    planner: Planner | None = None
    estimated_cost_eur: float | None = None
    cost_scope: str | None = None
    timings: Timings


class Ready(BaseModel):
    ready: bool
    release_id: str | None = Field(description="Digest of the deployed release")
    bundle_version: str
    synthetic: bool
    models_ready: bool
    analyst_ready: bool
    logging_enabled: bool
    log_writable: bool | None


class Check(BaseModel):
    name: str
    passed: int
    total: int
    description: str


class Evaluation(BaseModel):
    """The committed evaluation report of this version."""

    version: str
    generated_at: str
    results: list[Check]
    model: dict[str, Any]
    retrieval_benchmark: dict[str, Any]
    planner_comparison: list[dict[str, Any]]
    retrieval_comparison: list[dict[str, Any]]
    performance: dict[str, Any]
    route_diagnostic: dict[str, Any]
    human_review: Any = Field(description="Null: no person has reviewed the answers")
    failures: list[Any]
    regression_script_sha256: str
    limitations: list[str]


class Span(BaseModel):
    name: str
    ms: float


class Trace(BaseModel):
    """Stages and times of one request. It never holds the question."""

    trace_id: str
    started_at: str
    total_ms: float
    status: Status
    route: str | None
    decision: dict[str, str]
    tools: list[str]
    spans: list[Span]


class FeedbackOut(BaseModel):
    recorded: bool
    stored_row: bool
    question_stored: bool
