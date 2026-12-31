"""Score the simple deadline rule against trained models on LaDe-P, as docs/EXPERIMENT_PROTOCOL_LADE.md declares.

  python scripts/train_pickup.py --data <folder>            # writes training/reports/pickup-lade-v1.json
  python scripts/train_pickup.py --data <folder> --check    # reproduces the committed report

The folder holds the five pinned files. They are not in the repository, so CI does not run this;
tests use synthetic jobs. The report holds totals only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from datapilot.lade import (  # noqa: E402
    CATEGORICAL,
    FILES,
    JOB_ONLY,
    NAMES,
    REGISTRY,
    REVISION,
    build_lists,
    list_ids,
    load,
)
from train_delivery import BOOTSTRAP, CAPACITIES, GRID, ITERATIONS, SEED, SELECT_AT, folds, hgb, logit  # noqa: E402

PROTOCOL = ROOT / "docs" / "EXPERIMENT_PROTOCOL_LADE.md"
REPORT = ROOT / "training" / "reports" / "pickup-lade-v1.json"
RULE = "least_time_left"
CANDIDATES = {"logit_full": NAMES, "hgb_full": NAMES, "hgb_job_only": JOB_ONLY}
TRAIN_SHARE = 0.8
FINAL_ROWS, SELECT_ROWS, SELECT_LISTS = 1_000_000, 300_000, 300


def checks(sizes: np.ndarray, capacity: float) -> np.ndarray:
    """Jobs checked on each list: the share, rounded to the nearest whole number, half up."""
    return np.floor(sizes * capacity + 0.5 + 1e-9).astype(np.int64)


def positions(lists: np.ndarray, score: np.ndarray) -> np.ndarray:
    """Place of each job on its own list, highest score first; ties keep row order."""
    order = np.lexsort((np.arange(len(score)), -score, lists))
    ordered = lists[order]
    first = np.r_[0, np.flatnonzero(np.diff(ordered)) + 1]
    lengths = np.diff(np.r_[first, len(ordered)])
    out = np.empty(len(score), dtype=np.int64)
    out[order] = np.arange(len(score)) - np.repeat(first, lengths)
    return out


def dense(lists: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """List numbers from 0 without gaps, and each list's size."""
    _, number = np.unique(lists, return_inverse=True)
    return number, np.bincount(number)


def caught(lists: np.ndarray, score: np.ndarray, y: np.ndarray, capacity: float = SELECT_AT) -> int:
    number, sizes = dense(lists)
    return int(y[positions(number, score) < checks(sizes, capacity)[number]].sum())


def sample(rows: np.ndarray, size: int, rng: np.random.Generator) -> np.ndarray:
    return rows if len(rows) <= size else np.sort(rng.choice(rows, size, replace=False))


def select(frame: pd.DataFrame, y: np.ndarray, lists: np.ndarray, columns: tuple[str, ...], windows) -> tuple:
    """Boosting settings that catch most late jobs at 5 % on whole lists inside the training period."""
    scores: dict[tuple[int, int], list[int]] = {}
    for g, params in enumerate(GRID):
        for fit, val in windows:
            model = hgb(columns, params, max(ITERATIONS), CATEGORICAL).fit(frame.iloc[fit][list(columns)], y[fit])
            encoded = model.named_steps["encode"].transform(frame.iloc[val][list(columns)])
            for step, prob in enumerate(model.named_steps["model"].staged_predict_proba(encoded), start=1):
                if step in ITERATIONS:
                    scores.setdefault((g, step), []).append(caught(lists[val], prob[:, 1], y[val]))
    table = [
        {"params": GRID[g], "iterations": it, "mean_caught_at_5pct": round(float(np.mean(v)), 3)}
        for (g, it), v in sorted(scores.items())
    ]
    return max(table, key=lambda r: (r["mean_caught_at_5pct"], -r["iterations"])), table


def compare(
    day: np.ndarray, reviewed: np.ndarray, hits: dict[str, np.ndarray], base: str = RULE, resamples: int = BOOTSTRAP
) -> dict:
    """Late jobs per 100 checks, each ranking minus the rule; whole days are resampled. Inputs are per list."""
    _, block = np.unique(day, return_inverse=True)
    days = int(block.max()) + 1
    total = np.bincount(block, weights=reviewed, minlength=days)
    draws = np.random.default_rng(SEED).integers(0, days, (resamples, days))
    out = {}
    for name, values in hits.items():
        if name == base:
            continue
        gain = np.bincount(block, weights=values - hits[base], minlength=days)
        low, high = np.percentile(100 * gain[draws].sum(axis=1) / total[draws].sum(axis=1), [2.5, 97.5])
        reading = "beats the rule" if low > 0 else "the rule beats it" if high < 0 else "no difference shown"
        out[name] = {
            "late_caught_per_100_checks": round(float(100 * gain.sum() / total.sum()), 3),
            "interval_95": [round(float(low), 3), round(float(high), 3)],
            "reading": reading,
        }
    return out


def verdict(differences: dict) -> str:
    readings = [differences[c]["reading"] for c in CANDIDATES]
    if all(r == "the rule beats it" for r in readings):
        return "the simple rule holds"
    return "the simple rule does not hold" if "beats the rule" in readings else "not settled"


def table(lists: np.ndarray, y: np.ndarray, scores: dict[str, np.ndarray]) -> dict:
    """Late jobs caught at each capacity, with the exact expectation of a random pick."""
    number, sizes = dense(lists)
    late = np.bincount(number, weights=y, minlength=len(sizes))
    place = {name: positions(number, s) for name, s in scores.items()}
    out: dict[str, Any] = {"jobs": len(y), "late": int(y.sum()), "lists": len(sizes), "capacity": []}
    for cap in CAPACITIES:
        k = checks(sizes, cap)
        out["capacity"].append(
            {
                "capacity": cap,
                "checks": int(k.sum()),
                "random_expected": round(float((k * late / sizes).sum()), 1),
                "late_caught": {name: int(y[p < k[number]].sum()) for name, p in place.items()},
            }
        )
    return out


def run(jobs: pd.DataFrame, counts: dict[str, int]) -> dict:
    cut = jobs["accepted"].sort_values().iloc[int(TRAIN_SHARE * len(jobs))].floor("h")
    frame = build_lists(jobs)
    y_all = frame["late"].to_numpy()
    lists = list_ids(frame)
    is_test = (frame["accepted"] >= cut).to_numpy()
    known = (frame["picked"] < cut).to_numpy()
    train, test = np.flatnonzero(~is_test & known), np.flatnonzero(is_test)
    y = y_all.astype(int)

    rng = np.random.default_rng(SEED)
    timed = pd.DataFrame({"purchase_date": frame["t"], "outcome_available_date": frame["picked"]})
    windows = []
    for fit, val in folds(timed, train):
        chosen = sample(np.unique(lists[val]), SELECT_LISTS, rng)
        windows.append((sample(fit, SELECT_ROWS, rng), val[np.isin(lists[val], chosen)]))
    final = sample(train, FINAL_ROWS, rng)

    hold = frame.iloc[test]
    scores = {RULE: -hold["minutes_left"].to_numpy(), "most_open_jobs": hold["courier_open"].to_numpy()}
    selection: dict[str, Any] = {}
    for name, columns in CANDIDATES.items():
        started = time.monotonic()
        if name.startswith("hgb"):
            best, grid = select(frame, y, lists, columns, windows)
            selection[name] = {"chosen": best, "grid": grid}
            model = hgb(columns, best["params"], best["iterations"], CATEGORICAL)
        else:
            selection[name] = {"chosen": "fixed (balanced logistic)"}
            model = logit(frame.iloc[final], columns)
        model.fit(frame.iloc[final][list(columns)], y[final])
        scores[name] = model.predict_proba(hold[list(columns)])[:, 1]
        print(f"{name}: {time.monotonic() - started:.0f} s", file=sys.stderr)

    yt = y[test]
    number, sizes = dense(lists[test])
    k = checks(sizes, SELECT_AT)
    hits = {
        name: np.bincount(number, weights=yt * (positions(number, s) < k[number]), minlength=len(sizes))
        for name, s in scores.items()
    }
    # A list belongs to the day on which its hour began.
    day = (hold["t"] - pd.Timedelta(hours=1)).dt.normalize().groupby(number).first().to_numpy()
    differences = compare(day, k, hits)
    hour_end = jobs["accepted"].dt.floor("h") + pd.Timedelta(hours=1)
    in_test = jobs["accepted"] >= cut
    return {
        "schema_version": 1,
        "protocol_sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest(),
        "source": {"dataset": "Cainiao-AI/LaDe-P", "revision": REVISION, "files_sha256": FILES},
        "rows": counts,
        "cut": cut.isoformat(),
        "jobs": {
            "listed": len(frame),
            "never_listed": len(jobs) - len(frame),
            "test_accepted": int(in_test.sum()),
            "test_picked_up_within_the_hour": int((in_test & (jobs["picked"] < hour_end)).sum()),
            "test_late_among_all_accepted": int((in_test & (jobs["picked"] > jobs["ends"])).sum()),
            "train_listed_with_known_outcome": len(train),
            "train_removed_outcome_pending": int((~is_test & ~known).sum()),
            "final_model_rows": len(final),
        },
        "inputs": [{"name": i.name, "source": i.source, "kind": i.kind} for i in REGISTRY],
        "selection": {
            "windows": [
                {"fit": len(f), "judge_jobs": len(v), "judge_lists": len(np.unique(lists[v]))} for f, v in windows
            ],
            **selection,
        },
        "test": {
            **table(lists[test], yt, scores),
            "days": len(np.unique(day)),
            "average_precision": {n: round(float(average_precision_score(yt, s)), 6) for n, s in scores.items()},
        },
        "comparison_at_5pct": {
            "base": RULE,
            "bootstrap": {"unit": "calendar day", "resamples": BOOTSTRAP, "seed": SEED},
            "differences": differences,
        },
        "verdict": verdict(differences),
        "by_city": {
            city: table(lists[test][mask], yt[mask], {n: s[mask] for n, s in scores.items()})
            for city in sorted(hold["city"].unique())
            for mask in [(hold["city"] == city).to_numpy()]
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = run(*load(args.data))
    if args.check:
        if json.loads(REPORT.read_text()) != report:
            raise SystemExit("pickup-lade-v1 report differs from the committed one.")
        return
    REPORT.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
