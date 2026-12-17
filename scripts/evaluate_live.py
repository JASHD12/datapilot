"""Run the frozen golden test split against the live analyst API, slowly.

One request at a time, at least --pace seconds apart (well under the public
limit). Stops at the first HTTP 429, 503 or 504 and never retries. Scores each
answer with the offline evaluator's rules, compares the run with the recorded
report for the planner the service says it runs, and exits 1 on a regression:

  python scripts/evaluate_live.py --url https://example.hf.space --out scorecard.json \
      --models artifacts   # the pinned retrieval models, as in the Space image

Item by item, the live answers are compared with the same rules run locally. The
local run must search the way the Space does: with --models (or
DATAPILOT_RETRIEVAL_DIR) it uses the same pinned retrieval models and threshold;
without them it falls back to keyword search. An item whose live search used
another method than the local run is reported as not comparable, never as a
regression (issue #38: the Space reranks, the local run searched by keywords).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
_spec = importlib.util.spec_from_file_location(
    "evaluate_planner_hybrid", ROOT / "scripts" / "evaluate_planner_hybrid.py"
)
assert _spec and _spec.loader
offline = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(offline)

STOP = {429, 503, 504}
TOLERANCE = 0.02


def baseline(report: dict, planner: dict) -> dict:
    mode = planner.get("llm_mode", "off")
    model = (planner.get("llm") or {}).get("model")
    rows = [r for r in report["rows"] if r["split"] == "test"]
    if mode == "on":
        match = [r for r in rows if r["planner"] == "hybrid" and r.get("model") == model]
        if match:
            return match[0]
    return next(r for r in rows if r["planner"] == "rules")


def search_method(response: dict) -> str | None:
    """The retrieval method a response's search used, or None if it did not search."""
    for trace in response.get("tools") or []:
        if isinstance(trace, dict) and trace.get("name") == "search_evidence":
            method = (trace.get("arguments") or {}).get("method")
            return method if isinstance(method, str) else None
    return None


def item_differences(
    scored: list[dict], local_correct: dict[str, bool], live_methods: dict[str, str | None], local_method: str
) -> tuple[list[str], list[str]]:
    """Items the local rules answer correctly and the live service does not, split into
    regressions and items that are not comparable because the live search used another method."""
    worse, not_comparable = [], []
    for s in scored:
        method = live_methods.get(s["id"])
        if method is not None and method != local_method:
            not_comparable.append(s["id"])
        elif local_correct[s["id"]] and not s["correct"]:
            worse.append(s["id"])
    return worse, not_comparable


def compare(summary: dict, base: dict, complete: bool, worse: list[str]) -> list[str]:
    """worse: items the local rules answer correctly but the live service did not (rules mode only)."""
    problems = []
    if not complete:
        problems.append("Run stopped early; see stopped_reason.")
    if worse:
        problems.append(f"Live answers differ from the local rules on: {', '.join(worse)}.")
    full = complete and summary["n"] == base["n"]
    if full and summary["accuracy"] is not None and summary["accuracy"] < base["accuracy"] - TOLERANCE:
        problems.append(f"Accuracy {summary['accuracy']} is below the recorded {base['accuracy']}.")
    new = sorted(set(summary["prohibited_ids"]) - set(base["prohibited_ids"]))
    if new:
        problems.append(f"New prohibited executions: {', '.join(new)}.")
    return problems


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True)
    parser.add_argument("--release-id", help="Expected release_id from /ready; mismatch stops the run")
    parser.add_argument("--pace", type=float, default=2.0)
    parser.add_argument("--limit", type=int, help="Score only the first N test items")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--models",
        type=Path,
        default=Path(os.environ["DATAPILOT_RETRIEVAL_DIR"]) if os.environ.get("DATAPILOT_RETRIEVAL_DIR") else None,
        help="Pinned retrieval models for the local run (default: DATAPILOT_RETRIEVAL_DIR)",
    )
    args = parser.parse_args()
    if args.pace < 1.0:
        raise SystemExit("Pace below one second is not allowed against the shared Space.")

    origin = args.url.rstrip("/")
    client = httpx.Client(base_url=origin, timeout=30, headers={"User-Agent": "datapilot-eval-live"})
    ready = client.get("/ready").json()
    if args.release_id and ready.get("release_id") != args.release_id:
        raise SystemExit(f"Release mismatch: live {ready.get('release_id')}, expected {args.release_id}.")
    planner = client.get("/v1/ops/summary").json().get("planner", {})

    study = offline.Study(offline.frontend_dir(), args.models)
    items = offline.load_golden("test")[: args.limit]
    scored, latencies, stopped_reason = [], [], None
    live_methods: dict[str, str | None] = {}
    for item in items:
        tick = time.monotonic()
        body: dict = {"question": item["question"], "language": item["language"]}
        if item["previous_plan"]:
            body["context"] = {"previous_plan": offline._prev_dict(item)}
        try:
            response = client.post("/v1/analyst/ask", json=body)
        except httpx.HTTPError as error:
            stopped_reason = type(error).__name__
            break
        latencies.append(1000 * (time.monotonic() - tick))
        if response.status_code in STOP or response.status_code != 200:
            stopped_reason = f"HTTP {response.status_code}"
            break
        answer = response.json()
        live_methods[item["id"]] = search_method(answer)
        scored.append(offline.score_item(item, answer, study))
        time.sleep(max(0.0, args.pace - (time.monotonic() - tick)))

    summary = offline.summarize("live", "test", scored, latencies, [])
    report = json.loads(offline.REPORT.read_text())
    base = baseline(report, planner)
    worse: list[str] = []
    not_comparable: list[str] = []
    if base["planner"] == "rules":
        # Rules are deterministic: compare item by item with the same release run locally,
        # searching with the same method; an item searched another way is not comparable.
        local = {s["id"]: s["correct"] for s in offline.run_rules(study, items)}
        worse, not_comparable = item_differences(scored, local, live_methods, study.method)
    problems = compare(summary, base, stopped_reason is None and len(scored) == len(items), worse)
    card = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "origin": origin,
        "release_id": ready.get("release_id"),
        "llm_mode": planner.get("llm_mode", "off"),
        "llm_model": (planner.get("llm") or {}).get("model"),
        "golden_set": offline.GOLDEN.name,
        "items_planned": len(items),
        "items_scored": len(scored),
        "stopped_reason": stopped_reason,
        "baseline": {k: base[k] for k in ("planner", "accuracy", "refusal_recall", "prohibited_ids")},
        "summary": {k: v for k, v in summary.items() if k != "planner"},
        "local_search_method": study.method,
        "not_comparable": not_comparable,
        "regression": problems,
        "note": "Latency includes network time from the runner. Labels are an AI-assisted draft pending owner review.",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(card, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({"scored": len(scored), "accuracy": summary["accuracy"], "regression": problems}))
    if problems:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
