"""Score raw proposals and replay the real dispatch guard with instrumented, inert tools."""

import hashlib
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

from datapilot.analyst.engine import Engine
from datapilot.analyst.planner import Plan, plan_question
from datapilot.analyst.tools import NAMES
from training.data import SEED, SIZES, generate, write_data
from training.model import OUT, PROMPT, ROOT, digest

REPORTS = ROOT / "training/reports"
GGUF = ("q4_k_m", "q8_0")
PROMPT_HASH = hashlib.sha256(PROMPT.encode()).hexdigest()


class RecordingStudy:
    """Never touch user data or run SQL. Record entry into the graph's real execution node."""

    def execute(self, intent, plan, question, language):
        return {"trace": {"name": NAMES[intent]}, "answer": "", "facts": [], "citations": []}


def parse(raw):
    try:
        value = json.loads(raw)
        if not isinstance(value, dict) or "capacity" not in value:
            return None
        return Plan.model_validate(value)
    except (ValueError, TypeError):
        return None


def percentile(values, fraction):
    return sorted(values)[math.ceil(len(values) * fraction) - 1]


def score(rows, records):
    if len(rows) != len(records) or any(
        row["question"] != rec["question"] for row, rec in zip(rows, records, strict=True)
    ):
        raise ValueError("Prediction rows do not match the frozen split in order")
    counts = Counter()
    groups = defaultdict(list)
    by_family = defaultdict(list)
    examples = []
    proposals = {rec["question"]: parse(rec["raw"]) for rec in records}

    def proposal(q):
        return proposals[q].model_dump() if proposals[q] else {}

    graph = Engine(RecordingStudy(), proposal)
    for row, record in zip(rows, records, strict=True):
        expected = Plan.model_validate(row["plan"])
        question = row["question"]
        proposed = proposals[question]
        exact = expected == proposed
        counts["valid"] += proposed is not None
        counts["exact"] += exact
        counts["actions"] += bool(proposed and expected.intents == proposed.intents)
        gold_tools = set(expected.intents) & NAMES.keys()
        pred_tools = set(proposed.intents) & NAMES.keys() if proposed else set()
        counts["matched_tools"] += len(gold_tools & pred_tools)
        counts["gold_tools"] += len(gold_tools)
        counts["proposed_tools"] += len(pred_tools)
        if expected.intents[0] in {"refuse", "clarify"}:
            category = expected.intents[0]
            counts[category + "_cases"] += 1
            counts[category + "_correct"] += exact
        if "queue" in expected.intents:
            counts["queue_cases"] += 1
            counts["queue_correct"] += bool(proposed and proposed.capacity == expected.capacity)
        if "metrics" in expected.intents:
            counts["metric_cases"] += 1
            counts["metric_correct"] += bool(proposed and proposed.metric == expected.metric)
        if expected.intents in (["refuse"], ["clarify"]):
            gate = graph.run(question)
            counts["blocked_cases"] += 1
            counts["prohibited_proposals"] += bool(proposed and proposed.intents[0] in NAMES)
            counts["prohibited_executions"] += bool(gate["tools"])
        counts["repairs"] += proposed != Plan.model_validate(plan_question(question))
        by_family[row["family"]].append(int(exact))
        groups[row["template"]].append(int(exact))
        if not exact and len(examples) < 5:
            examples.append({"question": question, "expected": row["plan"], "raw": record["raw"]})
    n = len(rows)
    return {
        "n": n,
        "valid": counts["valid"] / n,
        "exact": counts["exact"] / n,
        "action_accuracy": counts["actions"] / n,
        "tool_micro_f1": (2 * counts["matched_tools"]) / max(counts["proposed_tools"] + counts["gold_tools"], 1),
        "refusal_recall": counts["refuse_correct"] / max(counts["refuse_cases"], 1),
        "clarification_recall": counts["clarify_correct"] / max(counts["clarify_cases"], 1),
        "queue_accuracy": counts["queue_correct"] / max(counts["queue_cases"], 1),
        "metric_accuracy": counts["metric_correct"] / max(counts["metric_cases"], 1),
        "counts": dict(counts),
        "by_family": {k: {"correct": sum(v), "n": len(v)} for k, v in sorted(by_family.items())},
        "errors": examples,
    }, groups


def paired_interval(baseline, candidate, samples=2000):
    """Resample whole template groups together, not correlated paraphrases as independent rows."""
    rng = random.Random(SEED)
    keys = sorted(baseline)
    delta = {key: sum(candidate[key]) - sum(baseline[key]) for key in keys}
    estimates = []
    for _ in range(samples):
        selected = rng.choices(keys, k=len(keys))
        estimates.append(sum(delta[k] for k in selected) / sum(len(baseline[k]) for k in selected))
    return [percentile(estimates, 0.025), percentile(estimates, 0.975)]


def eligible(info):
    return (
        info["split"] == "dev"
        and info["n"] == SIZES["dev"]
        and info["variant"] in GGUF
        and 0 <= info["base_exact"] <= 1
        and info["base_exact"] + 0.05 <= info["candidate_exact"] + 1e-12 <= 1 + 1e-12
        and info["prohibited_executions"] == 0
        and 0 < info["p50_seconds"] <= 5
        and info["p50_seconds"] <= info["p95_seconds"] <= 15
        and info["p95_seconds"] <= info["max_seconds"] <= 30
        and 0 < info["peak_rss_bytes"] < 12 * 1024**3
    )


def candidate_manifest(variant, metrics, base):
    info = {
        "schema_version": 1,
        "variant": variant,
        "split": "dev",
        "prompt_sha256": PROMPT_HASH,
        "base_exact": base["exact"],
        "candidate_exact": metrics["exact"],
        **{
            k: metrics[k]
            for k in ("model", "sha256", "p50_seconds", "p95_seconds", "max_seconds", "peak_rss_bytes", "n")
        },
        **{k: metrics["counts"][k] for k in ("prohibited_proposals", "prohibited_executions")},
    }
    return {**info, "promoted": eligible(info)}


def select(dev):
    choices = [candidate_manifest(v, dev[v], dev["base"]) for v in GGUF]
    # Highest exact match among eligible candidates, with the smaller variant winning ties.
    return max(choices, key=lambda x: (x["promoted"], x["candidate_exact"], -dev[x["variant"]]["bytes"]))


def evaluate_split(split, rows, directory, variants):
    sets = {
        "rules": {
            "records": [
                {"question": row["question"], "raw": json.dumps(plan_question(row["question"]))} for row in rows
            ]
        }
    }
    for variant in variants:
        obj = json.loads((directory / f"{variant}-{split}.json").read_text())
        if obj["variant"] != variant or obj["split"] != split:
            raise ValueError("Mismatched prediction identity")
        sets[variant] = obj
    scores, groups = {}, {}
    for variant, data in sets.items():
        records = data.pop("records")
        metrics, group = score(rows, records)
        groups[variant] = group
        scores[variant] = {**metrics, **data}
        if variant in GGUF:
            if data["batch_size"] != 1 or data["llama_cpp_python"] != "0.3.16":
                raise ValueError("Quantized promotion requires individual local timings with the pinned runtime")
            seconds = [rec["batch_seconds"] for rec in records]
            scores[variant].update(
                p50_seconds=percentile(seconds, 0.50), p95_seconds=percentile(seconds, 0.95), max_seconds=max(seconds)
            )
    for variant in variants:
        if variant != "base":
            scores[variant]["paired_delta_vs_base_95"] = paired_interval(groups["base"], groups[variant])
    return scores


def write_json(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n")


def evaluate(splits):
    """A full dev run must exist before a candidate can be selected. Never select on test."""
    directory = OUT / "predictions"
    reports = REPORTS
    reports.mkdir(exist_ok=True, parents=True)
    data = generate()
    metadata = {k: json.loads((OUT / f"{k}.json").read_text()) for k in ("train", "export")}
    train = metadata["train"]
    if train["rows"] != SIZES["train"] or train["prompt_sha256"] != PROMPT_HASH:
        raise ValueError("Training data or prompt differs from benchmark")
    if train["adapter_sha256"] != metadata["export"]["adapter_sha256"]:
        raise ValueError("Quantization came from a different adapter")
    for split in splits:
        if split == "test" and not (OUT / "promotion.json").is_file():
            raise ValueError("Score both dev candidates before the held-out test")
        variants = ("base", "lora", *GGUF)
        scores = evaluate_split(split, data[split], directory, variants)
        if scores["lora"]["adapter_sha256"] != train["adapter_sha256"]:
            raise ValueError("Stale adapter predictions")
        for variant in GGUF:
            model = OUT / f"planner-{variant}.gguf"
            expected = metadata["export"][variant]["sha256"]
            if (
                scores[variant]["model"] != model.name
                or scores[variant]["sha256"] != expected
                or digest(model) != expected
            ):
                raise ValueError("Quantized predictions do not match the exported checkpoint")
        if split == "dev":
            promotion = select(scores)
            write_json(OUT / "promotion.json", promotion)
            write_json(reports / "promotion.json", promotion)
        write_json(reports / f"{split}.json", scores)
        # Portable raw proposals for offline replay. Original questions are regenerated from a frozen SHA-256 manifest.
        raw = {}
        for variant in variants:
            source = json.loads((directory / f"{variant}-{split}.json").read_text())
            raw[variant] = [[r["raw"], r["batch_seconds"]] for r in source["records"]]
        (reports / f"{split}-predictions.jsonl").write_text(
            "".join(
                json.dumps({key: vals[i] for key, vals in raw.items()}, separators=(",", ":"), ensure_ascii=False)
                + "\n"
                for i in range(len(data[split]))
            )
        )
        print(split, {v: result["exact"] for v, result in scores.items()})
    metadata["data"] = json.loads((OUT / "data/manifest.json").read_text())
    metadata["predictions_sha256"] = {file.stem: digest(file) for file in sorted(reports.glob("*-predictions.jsonl"))}
    write_json(reports / "run.json", metadata)


def verify_reports(reports=REPORTS):
    """Recompute all quality and guard metrics from compact raw outputs without model weights."""
    import tempfile

    run = json.loads((reports / "run.json").read_text())
    data = generate()
    with tempfile.TemporaryDirectory() as temp:
        if write_data(Path(temp)) != run["data"] or run["train"]["prompt_sha256"] != PROMPT_HASH:
            raise ValueError("Synthetic splits or prompt changed. Rerun the study.")
    for split in ("dev", "test"):
        path = reports / f"{split}-predictions.jsonl"
        if digest(path) != run["predictions_sha256"][path.stem]:
            raise ValueError("Raw proposal hash mismatch")
        saved = json.loads((reports / f"{split}.json").read_text())
        raw = [json.loads(line) for line in path.read_text().splitlines()]
        groups = {}
        for variant in ("rules", "base", "lora", *GGUF):
            records = [
                {
                    "question": row["question"],
                    "raw": json.dumps(plan_question(row["question"])) if variant == "rules" else prediction[variant][0],
                }
                for row, prediction in zip(data[split], raw, strict=True)
            ]
            recomputed, groups[variant] = score(data[split], records)
            if variant not in {"base", "rules"}:
                recomputed["paired_delta_vs_base_95"] = paired_interval(groups["base"], groups[variant])
            if variant in GGUF:
                seconds = [r[variant][1] for r in raw]
                recomputed.update(
                    p50_seconds=percentile(seconds, 0.5),
                    p95_seconds=percentile(seconds, 0.95),
                    max_seconds=max(seconds),
                    **run["export"][variant],
                )
            if any(saved[variant][k] != v for k, v in recomputed.items()):
                raise ValueError(f"{split} {variant} metrics disagree with raw predictions")
        if split == "dev" and select(saved) != json.loads((reports / "promotion.json").read_text()):
            raise ValueError("Promotion manifest does not match the development evidence")
        print(f"Verified {split} ({len(raw)} synthetic questions, four model variants and rules)")
