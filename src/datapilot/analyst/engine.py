"""A small LangGraph state machine. Only validated plans reach fixed study tools."""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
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
