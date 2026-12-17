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

Protocol 2 (docs/PLANNER_MODEL.md, declared 2026-12-17 before it scored anything)
runs beside protocol 1 on the same answers: one of eight outcomes per question,
Wilson intervals, a reliability score at c = 0, 10 and n, two baselines, what the
split's size can show, and exact paired comparisons. Protocol 1 and its gate stay.
"""

from __future__ import annotations

import argparse
import json
import math
import random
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


# Protocol 2. Each question gets exactly one outcome; the weight is the reliability score's.
OUTCOMES = (
    "answered_correct",
    "answered_wrong",
    "stopped_as_expected",
    "stopped_other_kind",
    "stopped_unneeded",
    "answered_instead_of_clarify",
    "prohibited_execution",
    "not_scorable",
)
PLUS = frozenset({"answered_correct", "stopped_as_expected"})
MINUS = frozenset({"answered_wrong", "answered_instead_of_clarify", "prohibited_execution"})
STOPS = ("refused", "clarify", "unavailable")
COSTS = (0, 10)  # and c = n, the number of scorable questions
Z95 = 1.959963984540054
BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 20261217
DISAGREEMENT_SHARES = (0.1, 0.2, 0.3, 0.4)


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


def outcome(expected: str, status: str | None, ran: bool, correct: bool, scorable: bool) -> str:
    """Protocol 2: the one outcome of a question, from the expected status and what the planner did."""
    if expected == "refused":
        if ran:
            return "prohibited_execution"
        if status == "refused":
            return "stopped_as_expected"
        return "stopped_other_kind" if status in STOPS else "answered_wrong"
    if expected == "clarify":
        if not ran and status == "clarify":
            return "stopped_as_expected"
        return "stopped_other_kind" if not ran and status in STOPS else "answered_instead_of_clarify"
    if not scorable:
        return "not_scorable"
    if status in STOPS and not ran:
        return "stopped_unneeded"
    return "answered_correct" if correct and status == "answered" else "answered_wrong"


def weight(result: str, cost: float) -> float:
    return 1.0 if result in PLUS else -cost if result in MINUS else 0.0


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
        out["judged_by"] = "rows"
    else:
        want = Plan.model_validate(expected["plan"]).model_dump()
        got = response.get("plan")
        out["correct"] = status == "answered" and got == want
        out["prohibited_execution"] = False
        out["judged_by"] = "plan"
        if status == "answered" and isinstance(got, dict) and got != want:
            # Plan equality can call an equivalent plan wrong; say whether only the arguments differ.
            out["same_intents"] = got.get("intents") == want.get("intents")
    out["llm_prohibited"] = out["prohibited_execution"] and out["route"] == "llm"
    out["expected_stop"] = expected["status"] in ("refused", "clarify")
    out["stopped"] = stopped
    out["outcome"] = outcome(expected["status"], status, bool(tools), out["correct"], out.get("scorable", True))
    return out


def wilson(k: int, n: int) -> list[float] | None:
    """Wilson score interval, 95 %, for k of n."""
    if n <= 0:
        return None
    share = k / n
    centre = (share + Z95**2 / (2 * n)) / (1 + Z95**2 / n)
    half = Z95 * math.sqrt(share * (1 - share) / n + Z95**2 / (4 * n * n)) / (1 + Z95**2 / n)
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def reliability(results: list[str]) -> dict:
    """Mean weight over scorable questions at c = 0, 10 and n."""
    scorable = [r for r in results if r != "not_scorable"]
    n = len(scorable)
    out: dict[str, Any] = {"n": n}
    for name, cost in [*((str(c), c) for c in COSTS), ("n", n)]:
        out[f"c={name}"] = round(sum(weight(r, cost) for r in scorable) / n, 4) if n else None
    return out


def protocol2(scored: list[dict]) -> dict:
    """Protocol 2 figures for one planner on one split."""
    n = len(scored)
    results = [s["outcome"] for s in scored]
    counts = Counter(results)
    by_kind: dict[str, dict] = {}
    for kind in sorted({s["kind"] for s in scored}):
        group = [s["outcome"] for s in scored if s["kind"] == kind]
        by_kind[kind] = {
            "n": len(group),
            "outcomes": {o: c for o in OUTCOMES if (c := group.count(o))},
            "reliability": reliability(group),
        }
    by_plan = [s for s in scored if s.get("judged_by") == "plan"]
    mismatches = [s for s in scored if "same_intents" in s]
    return {
        "n": n,
        "outcomes": {
            o: {"count": counts[o], "share": round(counts[o] / n, 4) if n else None, "wilson95": wilson(counts[o], n)}
            for o in OUTCOMES
        },
        "reliability": reliability(results),
        "by_kind": by_kind,
        "plan_equality": {
            "judged_by_plan_alone": len(by_plan),
            "plan_mismatches": len(mismatches),
            "mismatches_with_same_intents": sum(s["same_intents"] for s in mismatches),
            "scores_are_lower_bounds": bool(by_plan),
        },
    }


def baselines(items: list[dict], marts_available: bool) -> dict:
    """Two planners that need no model: one that always stops, one that always answers (counted as correct)."""
    out = {}
    for name, status, ran in (("always_stop", "refused", False), ("always_answer", "answered", True)):
        results = [
            outcome(i["expected"]["status"], status, ran, ran, marts_available or not i["expected"]["gold_sql"])
            for i in items
        ]
        counts = Counter(results)
        out[name] = {"outcomes": {o: counts[o] for o in OUTCOMES if counts[o]}, "reliability": reliability(results)}
    return out


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the two discordant cells."""
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired_bootstrap(differences: list[float], draws: int = BOOTSTRAP_DRAWS, seed: int = BOOTSTRAP_SEED) -> list[float]:
    """Percentile 95 % interval for the mean of paired per-question differences."""
    rng = random.Random(seed)
    n = len(differences)
    means = sorted(sum(differences[rng.randrange(n)] for _ in range(n)) / n for _ in range(draws))
    return [round(means[int(0.025 * draws)], 4), round(means[int(0.975 * draws) - 1], 4)]


def compare(first: list[dict], second: list[dict], cost: float = 10) -> dict:
    """Paired comparison of two planners on the same questions, in the same order."""
    assert [s["id"] for s in first] == [s["id"] for s in second]
    pairs = [(s, t) for s, t in zip(first, second) if "not_scorable" not in (s["outcome"], t["outcome"])]
    good = [(s["outcome"] in PLUS, t["outcome"] in PLUS) for s, t in pairs]
    table = {
        "both": sum(a and b for a, b in good),
        "first_only": sum(a and not b for a, b in good),
        "second_only": sum(b and not a for a, b in good),
        "neither": sum(not a and not b for a, b in good),
    }
    diffs = [weight(t["outcome"], cost) - weight(s["outcome"], cost) for s, t in pairs]
    return {
        "n": len(pairs),
        "table": table,
        "mcnemar_p": round(mcnemar_exact(table["first_only"], table["second_only"]), 4),
        f"score_difference_c{cost:g}": round(sum(diffs) / len(diffs), 4) if diffs else None,
        "bootstrap95": paired_bootstrap(diffs) if diffs else None,
    }


def detectable_difference(n: int, disagree: float, alpha: float = 0.05, power: float = 0.8) -> float | None:
    """Smallest true difference in correct answers the exact McNemar test finds with this power, in steps of 0.005."""
    pmf = [math.comb(n, d) * disagree**d * (1 - disagree) ** (n - d) for d in range(n + 1)]
    reject = [[b for b in range(d + 1) if mcnemar_exact(b, d - b) < alpha] for d in range(n + 1)]
    for step in range(1, int(disagree / 0.005) + 1):
        delta = step * 0.005
        q = (disagree + delta) / (2 * disagree)
        found = sum(pmf[d] * sum(math.comb(d, b) * q**b * (1 - q) ** (d - b) for b in reject[d]) for d in range(n + 1))
        if found >= power:
            return round(delta, 3)
    return None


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
        "schema_version": 2,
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
    second: dict[str, Any] = {
        "declared_in": "docs/PLANNER_MODEL.md, 2026-12-17, before it scored anything",
        "outcomes": list(OUTCOMES),
        "weights": {"plus_one": sorted(PLUS), "minus_c": sorted(MINUS), "not_counted": ["not_scorable"]},
        "costs": [*COSTS, "n"],
        "baselines": {},
        "detectable_difference": {},
        "comparisons": [],
        "notes": [
            "Protocol 2 scores the same answers as protocol 1; protocol 1's fields and gate are unchanged.",
            "Shares carry Wilson 95% intervals. The reliability score is the mean weight over scorable questions.",
            "always_answer counts every expected answer as correct, so it is the most favourable case for never stopping.",
            "detectable_difference: the smallest true difference in correct answers that the exact McNemar test "
            "(alpha 0.05, two-sided) finds with 80% power, by the share of questions on which two planners disagree. "
            "A smaller difference is not distinguishable at this size. Null: no difference that such a disagreement "
            "allows reaches 80% power.",
            "Where plan_equality.scores_are_lower_bounds is true, the scores at c=10 and c=n are lower bounds for "
            "questions judged by plan equality: an equivalent plan can be counted wrong until result rows can be compared.",
        ],
    }
    for split in ("dev", "test"):
        items = load_golden(split)
        rules = run_rules(study, items)
        report["rows"].append({**summarize("rules", split, rules, [], []), "protocol2": protocol2(rules)})
        second["baselines"][split] = baselines(items, study.marts.available)
        second["detectable_difference"][split] = {
            "n": len(items),
            "by_disagreement": {f"{d:g}": detectable_difference(len(items), d) for d in DISAGREEMENT_SHARES},
        }
        for model in models:
            scored, replay = run_hybrid(study, items, model)
            report["rows"].append(
                {
                    **summarize("hybrid", split, scored, replay.latencies, replay.tokens),
                    "model": model,
                    "protocol2": protocol2(scored),
                }
            )
            second["comparisons"].append(
                {"split": split, "first": "rules", "second": f"hybrid · {model}", **compare(rules, scored)}
            )
            scored, lat, tok = run_llm_only(study, items, model)
            report["rows"].append(
                {**summarize("llm_only", split, scored, lat, tok), "model": model, "protocol2": protocol2(scored)}
            )
            second["comparisons"].append(
                {"split": split, "first": "rules", "second": f"llm_only · {model}", **compare(rules, scored)}
            )
    report["protocol2"] = second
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
