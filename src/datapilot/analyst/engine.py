"""A small LangGraph state machine. Only validated plans reach fixed study tools."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from .planner import Plan, plan_question
from .tools import NAMES, Study


class State(TypedDict, total=False):
    question: str
    language: str
    deadline: float
    plan: Plan
    proposal: dict
    repaired: bool
    outputs: list[dict]
    response: dict


class Engine:
    def __init__(self, study: Study, planner: Callable[[str], dict] = plan_question):
        self.study = study
        self.planner = planner
        graph = StateGraph(State)
        graph.add_node("propose", self._propose)
        graph.add_node("validate", self._validate)
        graph.add_node("execute", self._execute)
        graph.add_node("compose", self._compose)
        graph.add_edge(START, "propose")
        graph.add_edge("propose", "validate")
        graph.add_conditional_edges(
            "validate",
            lambda s: "compose" if s["plan"].intents[0] in ("refuse", "clarify") else "execute",
            ["compose", "execute"],
        )
        graph.add_edge("execute", "compose")
        graph.add_edge("compose", END)
        self.graph = graph.compile()

    def _propose(self, state: State) -> dict:
        return {"proposal": self.planner(state["question"])}

    def _validate(self, state: State) -> dict:
        baseline = Plan.model_validate(plan_question(state["question"]))
        try:
            plan = Plan.model_validate(state["proposal"])
        except ValidationError:
            return {"plan": baseline, "repaired": True}
        # Even a well-formed proposal cannot authorize extra tools or change the capacity.
        if plan != baseline:
            return {"plan": baseline, "repaired": True}
        return {"plan": plan, "repaired": False}

    def _execute(self, state: State) -> dict:
        outputs = []
        for intent in state["plan"].intents:
            if time.monotonic() >= state["deadline"]:
                raise TimeoutError
            out = self.study.execute(intent, state["plan"], state["question"], state["language"])
            if out["trace"]["name"] != NAMES[intent] or (out["answer"] and not out["citations"]):
                raise ValueError("Unverifiable tool result")
            outputs.append(out)
        return {"outputs": outputs}

    @staticmethod
    def _compose(state: State) -> dict:
        rows = state.get("outputs", [])
        accepted = [row for row in rows if row["answer"]]
        status = "answered" if accepted else "clarify" if "clarify" in state["plan"].intents else "refused"
        answer = "\n\n".join(r["answer"] for r in accepted)
        if status == "refused":
            answer = "The published study does not support that answer. I can compare historical models, count late orders, simulate a review queue or find evidence."
        if status == "clarify":
            answer = "Please specify one supported question. For a review queue, give a single whole number from 0 to 400 for the historical sample."
        return {
            "response": {
                "status": status,
                "answer": answer,
                "facts": [f for r in accepted for f in r["facts"]],
                "citations": [c for r in accepted for c in r["citations"]],
                "tools": [r["trace"] for r in rows],
                "repaired": state["repaired"],
            }
        }

    def run(self, question: str, language: str = "en", deadline: float | None = None) -> dict[str, Any]:
        end = deadline or time.monotonic() + 30
        result = self.graph.invoke(
            {"question": question, "language": language, "deadline": end}, {"recursion_limit": 6}
        )
        if time.monotonic() >= end:
            raise TimeoutError
        return result["response"]
