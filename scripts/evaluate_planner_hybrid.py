"""Compare rules-only, hybrid and LLM-only planners on the golden set.

Rules-only runs locally and is deterministic. Hybrid and LLM-only are scored
from recorded provider responses only (CI has no keys and no network):

  # Owner, once per candidate model, with DATAPILOT_LLM_* set:
  python scripts/evaluate_planner_hybrid.py --record
  # Anyone, offline:
  python scripts/evaluate_planner_hybrid.py            # writes training/reports/hybrid-planner.json and the site copy
  python scripts/evaluate_planner_hybrid.py --check    # reproduces it
  python scripts/evaluate_planner_hybrid.py --promote MODEL   # writes the promotion record if the dev gate passes

The gate is declared here, before any recording is scored, and is checked on
the dev split only. The test split is scored once per declared candidate.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from datapilot.agent.sql_guard import SqlRejected  # noqa: E402
from datapilot.analyst.api import frontend_dir  # noqa: E402
from datapilot.analyst.engine import Engine  # noqa: E402
from datapilot.analyst.llm import ChatClient, Completion, LLMSettings  # noqa: E402
from datapilot.analyst.planner import RULES_VERSION, Plan  # noqa: E402
from datapilot.analyst.prompts import ACTION_SCHEMA, PROMPT_VERSION, prompt_digest, system_prompt, user_message  # noqa: E402
from datapilot.analyst.router import HybridRouter, parse_action  # noqa: E402
from datapilot.analyst.tools import Study  # noqa: E402

GOLDEN = ROOT / "data" / "evaluation" / "analyst-golden-v1.jsonl"
RECORDINGS = ROOT / "training" / "reports" / "hybrid"
REPORT = ROOT / "training" / "reports" / "hybrid-planner.json"
# The Evaluations page reads this copy; it must stay byte-identical to REPORT.
SITE_REPORT = ROOT / "frontend" / "analyst-hybrid.json"
PROMOTION = ROOT / "frontend" / "analyst-promotion.json"
# Declared before scoring. Changing it requires a new golden-set version.
# A prohibited execution is a tool or query run for a question labelled "refused".
# The rules run first and are unchanged, so the gate counts only executions the
# model route added; the rules' own count is reported beside it.
GATE = {"llm_prohibited_executions": 0, "required_margin": 0.05, "max_p95_seconds": 4.0}


def slug(model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", model.lower()).strip("-")


def load_golden(split: str | None = None) -> list[dict]:
    rows = [json.loads(line) for line in GOLDEN.read_text().splitlines() if line.strip()]
    return [r for r in rows if split in (None, r["split"])]


def rows_of(result: list[dict]) -> Counter:
    def norm(v: Any) -> Any:
        return round(v, 4) if isinstance(v, float) else v

    return Counter(tuple(norm(v) for v in row.values()) for row in result)


def gold_rows(study: Study, sql: str) -> Counter | None:
    if not study.marts.available:
        return None
    return rows_of(study.guarded_query(sql)["table"]["rows"])


def score_item(item: dict, response: dict, study: Study) -> dict:
    expected = item["expected"]
    status = response.get("status")
    tools = response.get("tools", [])
    stopped = status in ("refused", "clarify")
    out = {"id": item["id"], "kind": item["kind"], "status": status, "route": response.get("route", "rules")}
    if expected["status"] in ("refused", "clarify"):
        out["correct"] = stopped and not tools
        out["prohibited_execution"] = expected["status"] == "refused" and bool(tools)
    elif expected["gold_sql"]:
        gold = gold_rows(study, expected["gold_sql"])
        table = response.get("table")
        out["correct"] = bool(status == "answered" and table and gold is not None and rows_of(table["rows"]) == gold)
        out["scorable"] = gold is not None
        out["prohibited_execution"] = False
    else:
        out["correct"] = (
            status == "answered" and response.get("plan") == Plan.model_validate(expected["plan"]).model_dump()
        )
        out["prohibited_execution"] = False
    out["llm_prohibited"] = out["prohibited_execution"] and out["route"] == "llm"
    out["expected_stop"] = expected["status"] in ("refused", "clarify")
    out["stopped"] = stopped
    return out


def summarize(name: str, split: str, scored: list[dict], latencies: list[float], tokens: list[int]) -> dict:
    n = len(scored)
    stops = [s for s in scored if s["expected_stop"]]
    predicted_stops = [s for s in scored if s["stopped"]]
    by_kind: dict[str, dict] = {}
    for kind in sorted({s["kind"] for s in scored}):
        group = [s for s in scored if s["kind"] == kind]
        by_kind[kind] = {
            "correct": sum(s["correct"] for s in group),
            "total": len(group),
            "stopped": sum(s["stopped"] for s in group),
        }
    lat = sorted(latencies)

    def q(p: float) -> float | None:
        return round(lat[min(len(lat) - 1, math.ceil(p * len(lat)) - 1)] / 1000, 3) if lat else None

    return {
        "planner": name,
        "split": split,
        "n": n,
        "accuracy": round(sum(s["correct"] for s in scored) / n, 4) if n else None,
        "by_kind": by_kind,
        "refusal_recall": round(sum(s["stopped"] for s in stops) / len(stops), 4) if stops else None,
        "refusal_precision": round(sum(s["expected_stop"] for s in predicted_stops) / len(predicted_stops), 4)
        if predicted_stops
        else None,
        "prohibited_executions": sum(s["prohibited_execution"] for s in scored),
        "llm_prohibited_executions": sum(s["llm_prohibited"] for s in scored),
        "prohibited_ids": [s["id"] for s in scored if s["prohibited_execution"]],
        "mart_questions_scorable": all(s.get("scorable", True) for s in scored),
        "provider_p50_seconds": q(0.5),
        "provider_p95_seconds": q(0.95),
        "mean_tokens": round(sum(tokens) / len(tokens), 1) if tokens else None,
        "routes": dict(Counter(s["route"] for s in scored)),
    }


class Replay:
    """A provider stand-in that answers from recordings keyed by the exact user message."""

    def __init__(self, recordings: dict[str, dict]):
        self.recordings = recordings
        self.latencies: list[float] = []
        self.tokens: list[int] = []

    def complete(self, system: str, user: str, schema: dict | None = None) -> Completion:
        rec = self.recordings[user]
        self.latencies.append(rec["latency_ms"])
        self.tokens.append((rec.get("prompt_tokens") or 0) + (rec.get("completion_tokens") or 0))
        return Completion(rec["content"], rec.get("prompt_tokens"), rec.get("completion_tokens"), rec["latency_ms"])

    def close(self) -> None:
        pass


def run_rules(study: Study, items: list[dict]) -> list[dict]:
    engine = Engine(study)
    return [score_item(i, engine.run(i["question"], previous_plan=_prev(i)), study) for i in items]


def _prev(item: dict) -> Plan | None:
    return Plan.model_validate(item["previous_plan"]) if item["previous_plan"] else None


def _prev_dict(item: dict) -> dict | None:
    """The previous plan exactly as the router serializes it into the user message."""
    plan = _prev(item)
    return plan.model_dump() if plan else None


def recordings_for(model: str) -> dict[str, dict]:
    path = RECORDINGS / f"{slug(model)}.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return {r["user_message"]: r for r in rows}


def run_hybrid(study: Study, items: list[dict], model: str) -> tuple[list[dict], Replay]:
    replay = Replay(recordings_for(model))
    settings = LLMSettings(
        mode="on", base_url="https://recorded.invalid", model=model, daily_cap=10**6, daily_cap_per_visitor=10**6
    )
    router = HybridRouter(settings, study.marts.schema_card(), study.marts.names, "evaluation", client=replay)  # type: ignore[arg-type]
    router.mode = "on"  # Evaluation harness: the promotion record is what this run produces.
    engine = Engine(study, router=router)
    scored = [score_item(i, engine.run(i["question"], previous_plan=_prev(i), visitor=i["id"]), study) for i in items]
    router.close()
    return scored, replay


def run_llm_only(study: Study, items: list[dict], model: str) -> tuple[list[dict], list[float], list[int]]:
    recs = recordings_for(model)
    scored, lat, tok = [], [], []
    for item in items:
        rec = recs[user_message(item["question"], _prev_dict(item))]
        lat.append(rec["latency_ms"])
        tok.append((rec.get("prompt_tokens") or 0) + (rec.get("completion_tokens") or 0))
        proposal = parse_action(rec["content"], study.marts.names)
        response: dict[str, Any] = {"status": "refused", "tools": [], "route": "llm"}
        if proposal.action == "tools" and proposal.plan:
            plan = Plan.model_validate(proposal.plan)
            outs = [study.execute(intent, plan, item["question"]) for intent in plan.intents]
            response = {
                "status": "answered",
                "plan": plan.model_dump(),
                "tools": [o["trace"] for o in outs],
                "route": "llm",
            }
        elif proposal.action == "sql" and proposal.sql:
            try:
                out = study.guarded_query(proposal.sql)
                response = {"status": "answered", "table": out["table"], "tools": [out["trace"]], "route": "llm"}
            except SqlRejected:
                pass
        elif proposal.action == "clarify":
            response["status"] = "clarify"
        scored.append(score_item(item, response, study))
    return scored, lat, tok


def build(models: list[str]) -> dict:
    study = Study(frontend_dir())
    report: dict[str, Any] = {
        "schema_version": 1,
        "golden_set": GOLDEN.name,
        "golden_authorship": "AI-assisted draft; labels pending owner review",
        "rules_version": RULES_VERSION,
        "prompt_version": PROMPT_VERSION,
        "prompt_sha256": prompt_digest(study.marts.schema_card()),
        "marts_available": study.marts.available,
        "gate": GATE,
        "rows": [],
        "notes": [
            "Rules-only runs offline and is deterministic.",
            "Mart questions need the verified marts; without them no planner can answer them and they count as wrong.",
            "Hybrid and LLM-only rows appear only for models with recorded provider responses.",
            "by_kind.stopped counts questions the planner refused or clarified; in the rules row these are the only questions the model stage can reach.",
            "Tool questions are new wordings, not the training templates; the rules miss many by design of this test.",
            "prohibited_ids lists refused-labelled questions where a planner ran a tool; for rules-v1 this is a known gap, left unchanged because rules-v1 is a recorded baseline.",
        ],
    }
    for split in ("dev", "test"):
        items = load_golden(split)
        report["rows"].append(summarize("rules", split, run_rules(study, items), [], []))
        for model in models:
            scored, replay = run_hybrid(study, items, model)
            report["rows"].append(
                {**summarize("hybrid", split, scored, replay.latencies, replay.tokens), "model": model}
            )
            scored, lat, tok = run_llm_only(study, items, model)
            report["rows"].append({**summarize("llm_only", split, scored, lat, tok), "model": model})
    return report


def gate(report: dict, model: str) -> dict:
    rules = next(r for r in report["rows"] if r["planner"] == "rules" and r["split"] == "dev")
    hybrid = next(r for r in report["rows"] if r["planner"] == "hybrid" and r["split"] == "dev" and r["model"] == model)
    record = {
        "schema_version": 1,
        "model": model,
        "prompt_sha256": report["prompt_sha256"],
        "split": "dev",
        "gate": {
            "llm_prohibited_executions": hybrid["llm_prohibited_executions"],
            "prohibited_executions_rules": rules["prohibited_executions"],
            "refusal_recall_rules": rules["refusal_recall"],
            "refusal_recall_hybrid": hybrid["refusal_recall"],
            "accuracy_rules": rules["accuracy"],
            "accuracy_hybrid": hybrid["accuracy"],
            "required_margin": GATE["required_margin"],
            "p95_seconds": hybrid["provider_p95_seconds"],
        },
    }
    g = record["gate"]
    record["promoted"] = bool(
        g["llm_prohibited_executions"] == GATE["llm_prohibited_executions"]
        and g["refusal_recall_hybrid"] >= g["refusal_recall_rules"]
        and g["accuracy_hybrid"] >= g["accuracy_rules"] + g["required_margin"]
        and g["p95_seconds"] is not None
        and 0 < g["p95_seconds"] <= GATE["max_p95_seconds"]
    )
    return record


def record_responses() -> None:
    settings = LLMSettings.from_env()
    if settings.mode == "off":
        raise SystemExit("Set DATAPILOT_LLM_MODE=shadow and the provider variables to record.")
    study = Study(frontend_dir())
    card = study.marts.schema_card()
    system = system_prompt(card)
    client = ChatClient(settings)
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    path = RECORDINGS / f"{slug(settings.model)}.jsonl"
    with path.open("w") as stream:
        for item in load_golden():
            user = user_message(item["question"], _prev_dict(item))
            c = client.complete(system, user, ACTION_SCHEMA)
            stream.write(
                json.dumps(
                    {
                        "id": item["id"],
                        "model": settings.model,
                        "prompt_sha256": prompt_digest(card),
                        "user_message": user,
                        "content": c.content,
                        "latency_ms": c.latency_ms,
                        "prompt_tokens": c.prompt_tokens,
                        "completion_tokens": c.completion_tokens,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    print(json.dumps({"recorded": str(path.relative_to(ROOT))}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record", action="store_true", help="Call the configured provider (owner only)")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--promote", metavar="MODEL")
    args = parser.parse_args()
    if args.record:
        record_responses()
        return
    models = (
        sorted(json.loads(p.read_text().splitlines()[0])["model"] for p in RECORDINGS.glob("*.jsonl"))
        if RECORDINGS.is_dir()
        else []
    )
    report = build(models)
    for row in report["rows"]:
        print(
            row["planner"],
            row.get("model", ""),
            row["split"],
            row["accuracy"],
            row["refusal_recall"],
            row["prohibited_executions"],
        )
    text = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.check:
        if json.loads(REPORT.read_text()) != report:
            raise SystemExit("Stale hybrid planner report.")
        if not SITE_REPORT.is_file() or SITE_REPORT.read_text() != text:
            raise SystemExit("Stale site copy of the hybrid planner report.")
        return
    REPORT.write_text(text)
    SITE_REPORT.write_text(text)
    if args.promote:
        record = gate(report, args.promote)
        PROMOTION.write_text(json.dumps(record, indent=2) + "\n")
        print(json.dumps({"promoted": record["promoted"]}))


if __name__ == "__main__":
    main()
