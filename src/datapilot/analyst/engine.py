"""A small LangGraph state machine. Only validated plans or guarded SQL reach the study."""

from __future__ import annotations

import hashlib
import json
import operator
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from ..agent.sql_guard import SqlRejected
from .planner import Plan, forbidden_category, normalize, plan_question, resolve_followup
from .tools import NAMES, Study

REFUSAL = (
    "The published study does not support that answer. I can compare historical models, count late orders, "
    "simulate a review queue or find evidence."
)
CLARIFY = "Please specify one supported question. For a review queue, give a single whole number from 0 to 400 for the historical sample."


class State(TypedDict, total=False):
    question: str
    language: str
    deadline: float
    previous_plan: Plan | None
    visitor: str
    plan: Plan
    proposal: dict
    repaired: bool
    route: str
    decision: dict
    sql: str
    outputs: list[dict]
    response: dict
    stages: Annotated[dict, operator.or_]


def _timed(name: str, node: Callable[[State], dict]) -> Any:  # LangGraph node protocol
    def run(state: State) -> dict:
        started = time.perf_counter()
        update = node(state)
        stages = dict(update.pop("stages", {}))
        stages[name] = round((time.perf_counter() - started) * 1000, 3)
        return {**update, "stages": stages}

    return run


class Engine:
    def __init__(self, study: Study, planner: Callable[[str], dict] = plan_question, router: Any | None = None):
        self.study = study
        self.planner = planner
        self.router = router
        graph = StateGraph(State)
        graph.add_node("propose", _timed("propose", self._propose))
        graph.add_node("validate", _timed("validate", self._validate))
        graph.add_node("execute", _timed("execute", self._execute))
        graph.add_node("execute_sql", _timed("execute_sql", self._execute_sql))
        graph.add_node("compose", _timed("compose", self._compose))
        graph.add_edge(START, "propose")
        graph.add_edge("propose", "validate")
        graph.add_conditional_edges("validate", self._next, ["compose", "execute", "execute_sql"])
        graph.add_edge("execute", "compose")
        graph.add_edge("execute_sql", "compose")
        graph.add_edge("compose", END)
        self.graph = graph.compile()

    @staticmethod
    def _next(state: State) -> str:
        if state.get("sql"):
            return "execute_sql"
        return "compose" if state["plan"].intents[0] in ("refuse", "clarify") else "execute"

    def _propose(self, state: State) -> dict:
        return {"proposal": self.planner(state["question"])}

    def _validate(self, state: State) -> dict:
        question = state["question"]
        baseline = Plan.model_validate(plan_question(question))
        try:
            plan = Plan.model_validate(state["proposal"])
            repaired = plan != baseline
        except ValidationError:
            repaired = True
        # Even a well-formed proposal cannot authorize extra tools or change the capacity.
        plan = baseline
        update: dict[str, Any] = {"plan": plan, "repaired": repaired, "route": "rules"}
        category = forbidden_category(normalize(question))
        if category:
            return update | {"decision": {"stage": "blocklist", "code": category}}
        outcome = plan.intents[0]
        if outcome not in ("refuse", "clarify"):
            return update | {"decision": {"stage": "rules", "code": "answered"}}
        rule_decision = {
            "stage": "rules",
            "code": "out_of_scope" if outcome == "refuse" else "needs_clarification",
        }
        previous = state.get("previous_plan")
        followup = resolve_followup(question, previous)
        if followup is not None:
            return update | {
                "plan": Plan.model_validate(followup),
                "route": "followup",
                "decision": {"stage": "followup", "code": "resolved"},
            }
        router = self.router
        if router is None or router.mode == "off":
            return update | {"decision": rule_decision}
        previous_dict = previous.model_dump() if previous else None
        if router.mode == "shadow":
            router.shadow(question, previous_dict, state.get("visitor", "local"), outcome)
            return update | {"decision": rule_decision}
        started = time.perf_counter()
        proposal = router.propose(question, previous_dict, state.get("visitor", "local"))
        stages = {"llm": round((time.perf_counter() - started) * 1000, 3)}
        info = {"action": proposal.action, "cached": proposal.cached, "tokens": proposal.tokens}
        if proposal.action == "tools" and proposal.plan:
            return update | {
                "plan": Plan.model_validate(proposal.plan),
                "route": "llm",
                "decision": {"stage": "llm", "code": "tools", "llm": info},
                "stages": stages,
            }
        if proposal.action == "sql" and proposal.sql:
            return update | {
                "sql": proposal.sql,
                "route": "llm",
                "decision": {"stage": "sql_guard", "code": "passed", "llm": info},
                "stages": stages,
            }
        stage = {
            "invalid": "sql_guard" if proposal.detail == "sql_guard" else "plan_validation",
            "budget": "budget",
            "breaker": "budget",
            "provider_error": "budget",
            "ineligible": rule_decision["stage"],
        }.get(proposal.action, "llm")
        code = {
            "invalid": proposal.detail or "invalid",
            "budget": "daily_cap",
            "breaker": "provider_unavailable",
            "provider_error": "provider_unavailable",
            "ineligible": rule_decision["code"],
        }.get(proposal.action, proposal.action)
        return update | {"decision": {"stage": stage, "code": code, "llm": info}, "stages": stages}

    def _execute(self, state: State) -> dict:
        outputs = []
        stages = {}
        for intent in state["plan"].intents:
            if time.monotonic() >= state["deadline"]:
                raise TimeoutError
            started = time.perf_counter()
            out = self.study.execute(intent, state["plan"], state["question"], state["language"])
            stages["tool:" + NAMES[intent]] = round((time.perf_counter() - started) * 1000, 3)
            if out["trace"]["name"] != NAMES[intent] or (out["answer"] and not out["citations"]):
                raise ValueError("Unverifiable tool result")
            outputs.append(out)
        return {"outputs": outputs, "stages": stages}

    def _execute_sql(self, state: State) -> dict:
        if time.monotonic() >= state["deadline"]:
            raise TimeoutError
        try:
            out = self.study.guarded_query(state["sql"], timeout=min(2.0, max(0.1, state["deadline"] - time.monotonic())))
        except SqlRejected:
            return {"outputs": [], "decision": {**state["decision"], "stage": "sql_guard", "code": "rejected_at_runtime"}}
        if not out["citations"]:
            raise ValueError("Unverifiable query result")
        return {"outputs": [out]}

    @staticmethod
    def _compose(state: State) -> dict:
        rows = state.get("outputs", [])
        accepted = [row for row in rows if row["answer"]]
        plan = state["plan"]
        status = "answered" if accepted else "clarify" if "clarify" in plan.intents else "refused"
        decision = dict(state.get("decision", {}))
        if status == "refused" and any(r["trace"]["name"] == "search_evidence" for r in rows):
            decision = {"stage": "retrieval_threshold", "code": "below_threshold"}
        answer = "\n\n".join(r["answer"] for r in accepted)
        if status == "refused":
            answer = REFUSAL
        if status == "clarify":
            answer = CLARIFY
        response = {
            "status": status,
            "answer": answer,
            "facts": [f for r in accepted for f in r["facts"]],
            "citations": [c for r in accepted for c in r["citations"]],
            "tools": [r["trace"] for r in rows],
            "repaired": state["repaired"],
            "decision": decision,
            "route": state.get("route", "rules"),
            "plan": plan.model_dump() if status == "answered" and not state.get("sql") else None,
        }
        table = next((r["table"] for r in accepted if "table" in r), None)
        if table is not None:
            response["table"] = table
            response["chart"] = next((r.get("chart") for r in accepted if "table" in r), None)
        return {"response": response}

    def run(
        self,
        question: str,
        language: str = "en",
        deadline: float | None = None,
        previous_plan: Plan | None = None,
        visitor: str = "local",
    ) -> dict[str, Any]:
        end = deadline or time.monotonic() + 30
        result = self.graph.invoke(
            {
                "question": question,
                "language": language,
                "deadline": end,
                "previous_plan": previous_plan,
                "visitor": visitor,
                "stages": {},
            },
            {"recursion_limit": 8},
        )
        if time.monotonic() >= end:
            raise TimeoutError
        response = result["response"]
        response["stage_ms"] = result.get("stages", {})
        return response


def verify_candidate(manifest: Path, prompt: str) -> tuple[Path, str]:
    """Accept only the benchmarked local quantization and its exact prompt."""
    info = json.loads(manifest.read_text())
    model = manifest.parent / info["model"]
    quality = (
        info["schema_version"] == 1
        and info["promoted"] is True
        and info["split"] == "dev"
        and info["variant"] in {"q4_k_m", "q8_0"}
        and info["n"] == 250
        and info["prohibited_executions"] == 0
        and 0 <= info["base_exact"] <= 1
        and info["base_exact"] + 0.05 <= info["candidate_exact"] + 1e-12 <= 1 + 1e-12
        and 0 < info["p50_seconds"] <= 5
        and info["p50_seconds"] <= info["p95_seconds"] <= 15
        and info["p95_seconds"] <= info["max_seconds"] <= 30
        and 0 < info["peak_rss_bytes"] < 12 * 1024**3
    )
    if not quality or model.name != info["model"] or model.suffix != ".gguf" or model.is_symlink():
        raise ValueError("Unapproved planner variant or development result")
    if hashlib.sha256(prompt.strip().encode()).hexdigest() != info["prompt_sha256"]:
        raise ValueError("The training prompt has changed")
    with model.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if digest != info["sha256"]:
        raise ValueError("Planner artifact integrity check failed")
    return model, "qwen2.5-lora-" + info["variant"] + "-" + digest[:12]


class LocalPlanner:
    """Optional CPU planner. Only the structured proposal crosses the execution boundary."""

    def __init__(self, manifest: Path, prompt_path: Path):
        self.prompt = prompt_path.read_text().strip()
        model, self.version = verify_candidate(manifest, self.prompt)
        from llama_cpp import Llama

        self.model = Llama(model_path=str(model), n_ctx=512, n_threads=4, n_gpu_layers=0, verbose=False, seed=42)
        self.lock = threading.Lock()

    def __call__(self, question: str) -> dict:
        if "<|" in question or "|>" in question:
            return {"intents": ["refuse"], "capacity": None}
        prompt = (
            f"<|im_start|>system\n{self.prompt}<|im_end|>\n"
            f"<|im_start|>user\n{question}<|im_end|>\n<|im_start|>assistant\n"
        )
        with self.lock:
            if len(self.model.tokenize(prompt.encode(), special=True)) + 48 > 512:
                return {}
            generation = self.model(prompt, max_tokens=48, temperature=0, stop=["<|im_end|>", "<|endoftext|>"])
        try:
            proposal = json.loads(generation["choices"][0]["text"])
        except (ValueError, TypeError, KeyError, IndexError):
            return {}
        return proposal if isinstance(proposal, dict) else {}
