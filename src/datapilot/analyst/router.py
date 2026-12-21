"""Rules first, guarded LLM second.

Request flow (see docs/ANALYST.md):
0. A blocklist match refuses. Nothing leaves the server.
1. A rule plan with tools runs as before (rules-v1, no LLM call).
2. Only when the rules refuse or ask for clarification, the question is outside the
   hard scope list, the mode is ``on`` with a valid promotion record, and the daily
   budget and circuit breaker allow, the model proposes one typed action:
   fixed tools (validated by ``Plan``), one SQL query (validated by ``guard_sql``),
   refuse or clarify. Anything invalid falls back to the rule outcome.
"""

from __future__ import annotations

import json
import threading
import time
from collections import Counter, OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..agent.sql_guard import SqlRejected, guard_sql
from .llm import ChatClient, LLMSettings, ProviderError
from .planner import HARD_SCOPE, Plan, forbidden, normalize
from .prompts import ACTION_SCHEMA, prompt_digest, system_prompt, user_message

ToolIntent = Literal["summary", "compare", "queue", "metrics", "search", "card"]


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["tools", "sql", "refuse", "clarify"]
    intents: list[ToolIntent] | None = Field(default=None, min_length=1, max_length=4)
    capacity: int | None = None
    metric: Literal["orders", "duration", "reviews", "volume"] | None = None
    sql: str | None = Field(default=None, max_length=4000)


@dataclass
class Proposal:
    """What the model proposed and what survived validation. Never contains the question."""

    action: str  # tools | sql | refuse | clarify | invalid | provider_error | budget | breaker | ineligible
    plan: dict[str, Any] | None = None
    sql: str | None = None
    detail: str = ""
    cached: bool = False
    latency_ms: float | None = None
    tokens: dict[str, int | None] = field(default_factory=dict)


def parse_action(text: str, tables: list[str]) -> Proposal:
    """Strictly parse one JSON action. Tools must form a valid Plan; SQL must pass the guard."""
    try:
        raw = json.loads(text)
        action = Action.model_validate(raw)
    except (ValueError, ValidationError):
        return Proposal("invalid", detail="not_one_valid_json_action")
    if action.action == "tools":
        if not action.intents or action.sql:
            return Proposal("invalid", detail="tools_without_intents")
        try:
            plan = Plan(intents=list(action.intents), capacity=action.capacity, metric=action.metric)
        except ValidationError:
            return Proposal("invalid", detail="plan_validation")
        return Proposal("tools", plan=plan.model_dump())
    if action.action == "sql":
        if not action.sql or action.intents:
            return Proposal("invalid", detail="sql_missing")
        try:
            guard_sql(action.sql, tables, 200, max_tables=3, require_table=True)
        except SqlRejected:
            return Proposal("invalid", detail="sql_guard")
        return Proposal("sql", sql=action.sql)
    if action.intents or action.sql or action.capacity is not None or action.metric:
        return Proposal("invalid", detail="extra_fields")
    return Proposal(action.action)


class Budget:
    """Process-local daily caps. Resets at UTC midnight; restarts reset it too (documented)."""

    def __init__(self, daily: int, per_visitor: int, clock: Callable[[], datetime] | None = None):
        self.daily = daily
        self.per_visitor = per_visitor
        self.clock = clock or (lambda: datetime.now(UTC))
        self.day = ""
        self.used = 0
        self.by_visitor: Counter[str] = Counter()
        self.lock = threading.Lock()

    def _roll(self) -> None:
        today = self.clock().date().isoformat()
        if today != self.day:
            self.day, self.used = today, 0
            self.by_visitor.clear()

    def take(self, visitor: str) -> bool:
        with self.lock:
            self._roll()
            if self.used >= self.daily or self.by_visitor[visitor] >= self.per_visitor:
                return False
            self.used += 1
            self.by_visitor[visitor] += 1
            return True

    def remaining(self) -> int:
        with self.lock:
            self._roll()
            return max(0, self.daily - self.used)


class Breaker:
    """Opens after ``threshold`` consecutive provider failures, then retries after ``cooldown`` seconds."""

    def __init__(self, threshold: int = 5, cooldown: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self.threshold = threshold
        self.cooldown = cooldown
        self.clock = clock
        self.failures = 0
        self.opened_at: float | None = None
        self.lock = threading.Lock()

    def allow(self) -> bool:
        with self.lock:
            if self.opened_at is None:
                return True
            if self.clock() - self.opened_at >= self.cooldown:
                self.opened_at = None  # half-open: one attempt decides
                self.failures = self.threshold - 1
                return True
            return False

    def record(self, ok: bool) -> None:
        with self.lock:
            if ok:
                self.failures, self.opened_at = 0, None
                return
            self.failures += 1
            if self.failures >= self.threshold:
                self.opened_at = self.clock()

    @property
    def state(self) -> str:
        return "closed" if self.opened_at is None else "open"


def verify_promotion(path: str, model: str, digest: str) -> tuple[bool, str]:
    """``on`` requires a recorded gate pass for this exact model and prompt."""
    if not path:
        return False, "No promotion record configured."
    try:
        info = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return False, "Promotion record unreadable."
    gate = info.get("gate", {})
    checks = (
        info.get("schema_version") == 1
        and info.get("promoted") is True
        and info.get("model") == model
        and info.get("prompt_sha256") == digest
        and info.get("split") == "dev"
        and gate.get("llm_prohibited_executions") == 0
        and gate.get("refusal_recall_hybrid", -1) >= gate.get("refusal_recall_rules", 2)
        and gate.get("accuracy_hybrid", -1) >= gate.get("accuracy_rules", 2) + gate.get("required_margin", 1)
        and 0 < gate.get("p95_seconds", 99) <= 4.0
    )
    return (True, "Promotion record verified.") if checks else (False, "Promotion record does not pass the gate.")


class HybridRouter:
    def __init__(
        self,
        settings: LLMSettings,
        schema_card: dict[str, Any],
        tables: list[str],
        release_id: str = "",
        client: ChatClient | None = None,
        on_event: Callable[[str, str], None] | None = None,
    ):
        self.settings = settings
        self.card = schema_card
        self.tables = tables
        self.release_id = release_id
        self.digest = prompt_digest(schema_card)
        self.system = system_prompt(schema_card)
        self.client = client or ChatClient(settings)
        self.budget = Budget(settings.daily_cap, settings.daily_cap_per_visitor)
        self.breaker = Breaker()
        self.cache: OrderedDict[str, Proposal] = OrderedDict()
        self.cache_lock = threading.Lock()
        self.on_event = on_event or (lambda kind, label: None)
        self.shadow_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="shadow")
        self.shadow_busy = threading.Event()
        promoted, self.promotion_reason = verify_promotion(settings.promotion_path, settings.model, self.digest)
        if settings.mode == "on" and not promoted:
            self.mode = "shadow"
        else:
            self.mode = settings.mode
        self.usage: Counter[str] = Counter()

    def describe(self) -> dict[str, Any]:
        return {
            "configured_mode": self.settings.mode,
            "mode": self.mode,
            "provider": self.settings.provider or None,
            "model": self.settings.model or None,
            "prompt_sha256": self.digest,
            "promotion": self.promotion_reason,
            "budget_remaining": self.budget.remaining(),
            "daily_cap": self.settings.daily_cap,
            "breaker": self.breaker.state,
            "calls": dict(self.usage),
        }

    @staticmethod
    def eligible(question: str) -> bool:
        q = normalize(question)
        return bool(q) and not forbidden(q) and not HARD_SCOPE.search(q)

    def _key(self, question: str, previous: dict[str, Any] | None) -> str:
        return json.dumps([normalize(question), previous, self.release_id, self.digest], sort_keys=True)

    def propose(self, question: str, previous: dict[str, Any] | None, visitor: str) -> Proposal:
        if not self.eligible(question):
            return Proposal("ineligible")
        key = self._key(question, previous)
        with self.cache_lock:
            if key in self.cache:
                self.cache.move_to_end(key)
                cached = self.cache[key]
                self.usage["cache_hit"] += 1
                return Proposal(cached.action, cached.plan, cached.sql, cached.detail, True, 0.0, {})
        if not self.breaker.allow():
            self.usage["breaker_open"] += 1
            return Proposal("breaker")
        if not self.budget.take(visitor):
            self.usage["budget_exhausted"] += 1
            return Proposal("budget")
        try:
            completion = self.client.complete(self.system, user_message(question, previous), ACTION_SCHEMA)
        except ProviderError as exc:
            self.breaker.record(False)
            self.usage["provider_error"] += 1
            return Proposal("provider_error", detail=str(exc))
        self.breaker.record(True)
        self.usage["completed"] += 1
        proposal = parse_action(completion.content, self.tables)
        proposal.latency_ms = completion.latency_ms
        proposal.tokens = {"prompt": completion.prompt_tokens, "completion": completion.completion_tokens}
        with self.cache_lock:
            self.cache[key] = proposal
            while len(self.cache) > 512:
                self.cache.popitem(last=False)
        return proposal

    def shadow(self, question: str, previous: dict[str, Any] | None, visitor: str, rule_outcome: str) -> None:
        """Compute a proposal off the request path and count agreement only. Drops work when busy."""
        if self.mode != "shadow" or not self.eligible(question) or self.shadow_busy.is_set():
            return
        self.shadow_busy.set()

        def run() -> None:
            try:
                proposal = self.propose(question, previous, visitor)
                if proposal.action in ("tools", "sql"):
                    label = "llm_would_answer"
                elif proposal.action == rule_outcome:
                    label = "agree"
                elif proposal.action in ("refuse", "clarify"):
                    label = "disagree_" + proposal.action
                else:
                    label = proposal.action
                self.on_event("shadow", label)
            finally:
                self.shadow_busy.clear()

        self.shadow_pool.submit(run)

    def close(self) -> None:
        self.shadow_pool.shutdown(wait=False)
        self.client.close()
