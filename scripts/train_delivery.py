"""Train and evaluate the v2 late-delivery rankers exactly as docs/EXPERIMENT_PROTOCOL.md declares.

  python scripts/train_delivery.py --zip <archive>              # pinned archive only
  python scripts/train_delivery.py --zip <archive> --check      # reproduce the committed report
  python scripts/train_delivery.py --zip <other> --dry-run --out /tmp/x.json   # any archive; writes only --out

Outputs on the pinned archive: training/reports/delivery-v2.json and
frontend/delivery-capacity.json. Nothing here is run in CI (the archive is not
redistributable); tests use synthetic data.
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
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from datapilot.features import CATEGORICAL, NAMES, REGISTRY, build_features  # noqa: E402
from datapilot.ml import _preprocessor, _split  # noqa: E402
from datapilot.olist import load_olist_tables, load_olist_zip  # noqa: E402
from datapilot.public_demo import PUBLIC_FEATURES  # noqa: E402

PROTOCOL = ROOT / "docs" / "EXPERIMENT_PROTOCOL.md"
REPORT = ROOT / "training" / "reports" / "delivery-v2.json"
CAPACITY = ROOT / "frontend" / "delivery-capacity.json"
PINNED = json.loads((ROOT / "frontend" / "olist-snapshot.json").read_text())["source"]["archive_sha256"]

SEED = 42
CAPACITIES = (0.01, 0.02, 0.05, 0.10)
SELECT_AT = 0.05
BOOTSTRAP = 2000
FOLDS = 3
GRID = [
    {"learning_rate": lr, "max_leaf_nodes": leaves, "l2_regularization": l2}
    for lr in (0.05, 0.1)
    for leaves in (15, 31)
    for l2 in (0.0, 1.0)
]
ITERATIONS = (50, 100, 150, 200, 250, 300)
ORDER_TIME = tuple(f.name for f in REGISTRY if f.available == "order_time")
CANDIDATES = {"logit_full": NAMES, "hgb_full": NAMES, "hgb_order_time": ORDER_TIME}
TABLES = ("orders", "items", "products", "customers", "sellers", "payments", "geolocation")


# ---------------------------------------------------------------- ranking metrics


def ranks(score: np.ndarray) -> np.ndarray:
    """Position of each row when sorted by score descending, ties kept in row order."""
    order = np.lexsort((np.arange(len(score)), -score))
    out = np.empty(len(score), dtype=np.int64)
    out[order] = np.arange(len(score))
    return out


def caught(rank: np.ndarray, y: np.ndarray, k: int) -> int:
    return int(y[rank < k].sum())


def capacity_table(rank: np.ndarray, y: np.ndarray) -> list[dict]:
    n, positives = len(y), int(y.sum())
    rows = []
    for cap in CAPACITIES:
        k = max(1, int(round(cap * n)))
        hits = caught(rank, y, k)
        expected = k * positives / n
        rows.append(
            {
                "capacity": cap,
                "reviewed": k,
                "late_caught": hits,
                "precision": round(hits / k, 6),
                "recall": round(hits / positives, 6) if positives else None,
                "random_expected": round(expected, 3),
                "lift": round(hits / expected, 4) if expected else None,
            }
        )
    return rows


def list_overlap(rank_by_policy: dict[str, np.ndarray], base: str, k: int) -> dict[str, float]:
    """Share of the base policy's top k that each other policy also lists (descriptive; F9 needs it)."""
    listed = rank_by_policy[base] < k
    return {
        p: round(float((listed & (rank < k)).sum() / k), 4) for p, rank in rank_by_policy.items() if p != base
    }


def bootstrap(rank_by_policy: dict[str, np.ndarray], y: np.ndarray, pairs: list[tuple[str, str]]) -> dict:
    """Percentile intervals for late orders caught and for paired differences, resampling holdout orders."""
    rng = np.random.default_rng(SEED)
    n = len(y)
    draws: dict[str, dict[float, list[int]]] = {p: {c: [] for c in CAPACITIES} for p in rank_by_policy}
    for _ in range(BOOTSTRAP):
        sample = rng.integers(0, n, n)
        ys = y[sample]
        for policy, rank in rank_by_policy.items():
            r = rank[sample]
            for cap in CAPACITIES:
                k = max(1, int(round(cap * n)))
                top = np.argpartition(r, k - 1)[:k]
                draws[policy][cap].append(int(ys[top].sum()))

    def interval(values: np.ndarray) -> list[float]:
        return [round(float(v), 2) for v in np.percentile(values, [2.5, 97.5])]

    out: dict[str, Any] = {"resamples": BOOTSTRAP, "seed": SEED, "late_caught": {}, "differences": {}}
    for policy in rank_by_policy:
        out["late_caught"][policy] = {str(c): interval(np.array(draws[policy][c])) for c in CAPACITIES}
    for a, b in pairs:
        out["differences"][f"{a} - {b}"] = {
            str(c): interval(np.array(draws[a][c]) - np.array(draws[b][c])) for c in CAPACITIES
        }
    return out


def daily_queues(
    days: pd.Series, training_days: pd.Series, scores: dict[str, np.ndarray], y: np.ndarray, base: str
) -> dict:
    """Protocol 2.1, secondary: one fixed-size queue per calendar day, compared by a bootstrap over ISO weeks."""
    day = pd.to_datetime(days).dt.normalize().reset_index(drop=True)
    past = pd.to_datetime(training_days).dt.normalize()
    calendar = pd.date_range(day.min(), day.max(), freq="D")
    training_span = (past.max() - past.min()).days + 1
    slots = max(1, int(round(SELECT_AT * len(past) / training_span)))
    volume = day.value_counts().reindex(calendar, fill_value=0)
    reviewed = np.minimum(volume.to_numpy(), slots)

    caught_by_day: dict[str, np.ndarray] = {}
    table: dict[str, Any] = {}
    for policy, score in scores.items():
        frame = pd.DataFrame({"day": day, "rank": ranks(score), "late": y}).sort_values(["day", "rank"])
        queue = frame[frame.groupby("day").cumcount() < slots]
        hits = queue.groupby("day")["late"].sum().reindex(calendar, fill_value=0).to_numpy()
        caught_by_day[policy] = hits
        table[policy] = {
            "late_caught": int(hits.sum()),
            "late_missed": int(y.sum() - hits.sum()),
            "precision": round(float(hits.sum() / reviewed.sum()), 6),
            "mean_daily_precision": round(float((hits[reviewed > 0] / reviewed[reviewed > 0]).mean()), 6),
        }

    iso = calendar.isocalendar()
    week = pd.factorize(iso["year"].astype(int) * 100 + iso["week"].astype(int))[0]
    weeks = int(week.max()) + 1
    reviewed_by_week = np.bincount(week, weights=reviewed, minlength=weeks)
    draws = np.random.default_rng(SEED).integers(0, weeks, (BOOTSTRAP, weeks))
    differences = {}
    for policy in scores:
        if policy == base:
            continue
        gain = np.bincount(week, weights=caught_by_day[policy] - caught_by_day[base], minlength=weeks)
        sampled = 100 * gain[draws].sum(axis=1) / reviewed_by_week[draws].sum(axis=1)
        low, high = (round(float(v), 3) for v in np.percentile(sampled, [2.5, 97.5]))
        differences[f"{policy} - {base}"] = {
            "late_caught_per_100_reviewed": round(float(100 * gain.sum() / reviewed.sum()), 3),
            "interval_95": [low, high],
            "reading": "no difference shown" if low <= 0 <= high else ("higher" if low > 0 else "lower"),
        }
    return {
        "label": "secondary; does not change the recommendation",
        "days": len(calendar),
        "slots_per_day": slots,
        "reviewed": int(reviewed.sum()),
        "unused_slots": int(slots * len(calendar) - reviewed.sum()),
        "policies": table,
        "bootstrap": {"unit": "ISO week", "weeks": weeks, "resamples": BOOTSTRAP, "seed": SEED},
        "differences": differences,
    }


def reliability(prob: np.ndarray, y: np.ndarray, bins: int = 10) -> list[dict]:
    edges = np.quantile(prob, np.linspace(0, 1, bins + 1))
    index = np.clip(np.searchsorted(edges, prob, side="right") - 1, 0, bins - 1)
    return [
        {
            "bin": b,
            "n": int((index == b).sum()),
            "mean_predicted": round(float(prob[index == b].mean()), 6),
            "observed": round(float(y[index == b].mean()), 6),
        }
        for b in range(bins)
        if (index == b).any()
    ]


# ---------------------------------------------------------------- models


def encoder(
    columns: tuple[str, ...], categories: tuple[str, ...] = CATEGORICAL
) -> tuple[ColumnTransformer, list[bool]]:
    """Ordinal-encode categoricals (unknown and missing become NaN) and pass numbers through, categoricals first."""
    categorical = [c for c in columns if c in categories]
    numeric = [c for c in columns if c not in categories]
    encode = ColumnTransformer(
        [
            (
                "cat",
                OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan, encoded_missing_value=np.nan),
                categorical,
            ),
            ("num", "passthrough", numeric),
        ]
    )
    return encode, [True] * len(categorical) + [False] * len(numeric)


def hgb(
    columns: tuple[str, ...], params: dict, iterations: int, categories: tuple[str, ...] = CATEGORICAL
) -> Pipeline:
    encode, mask = encoder(columns, categories)
    model = HistGradientBoostingClassifier(
        max_iter=iterations, early_stopping=False, random_state=SEED, categorical_features=mask, **params
    )
    return Pipeline([("encode", encode), ("model", model)])


def logit(frame: pd.DataFrame, columns: tuple[str, ...] | list[str]) -> Pipeline:
    return Pipeline(
        [
            ("prep", _preprocessor(frame[list(columns)])),
            ("model", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=SEED)),
        ]
    )


def folds(frame: pd.DataFrame, train: np.ndarray) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding windows inside the training period, with the label-availability purge."""
    ordered = train[np.argsort(frame["purchase_date"].to_numpy()[train], kind="stable")]
    blocks = np.array_split(ordered, FOLDS + 1)
    dates = pd.to_datetime(frame["purchase_date"]).to_numpy()
    available = pd.to_datetime(frame["outcome_available_date"]).to_numpy()
    out = []
    for i in range(1, FOLDS + 1):
        start = dates[blocks[i][0]]
        fit = np.concatenate(blocks[:i])
        fit = fit[available[fit] < start]
        out.append((fit, blocks[i]))
    return out


def catch_rate(score: np.ndarray, y: np.ndarray, cap: float = SELECT_AT) -> int:
    k = max(1, int(round(cap * len(y))))
    return caught(ranks(score), y, k)


def select_hgb(frame: pd.DataFrame, y: np.ndarray, columns: tuple[str, ...], windows) -> tuple[dict, list]:
    scores: dict[tuple[int, int], list[int]] = {}
    for g, params in enumerate(GRID):
        for fit, val in windows:
            model = hgb(columns, params, max(ITERATIONS)).fit(frame.iloc[fit][list(columns)], y[fit])
            encoded = model.named_steps["encode"].transform(frame.iloc[val][list(columns)])
            for step, prob in enumerate(model.named_steps["model"].staged_predict_proba(encoded), start=1):
                if step in ITERATIONS:
                    scores.setdefault((g, step), []).append(catch_rate(prob[:, 1], y[val]))
    table = [
        {"params": GRID[g], "iterations": it, "mean_caught_at_5pct": round(float(np.mean(v)), 3)}
        for (g, it), v in sorted(scores.items())
    ]
    best = max(table, key=lambda r: (r["mean_caught_at_5pct"], -r["iterations"]))
    return best, table


def platt(raw: np.ndarray, y: np.ndarray) -> LogisticRegression:
    logits = np.log(np.clip(raw, 1e-6, 1 - 1e-6) / (1 - np.clip(raw, 1e-6, 1 - 1e-6)))
    return LogisticRegression(random_state=SEED).fit(logits.reshape(-1, 1), y)


def calibrated(calibrator: LogisticRegression, raw: np.ndarray) -> np.ndarray:
    clipped = np.clip(raw, 1e-6, 1 - 1e-6)
    return calibrator.predict_proba(np.log(clipped / (1 - clipped)).reshape(-1, 1))[:, 1]


# ---------------------------------------------------------------- run


def run(zip_path: Path, dry_run: bool) -> tuple[dict, dict]:
    started = time.monotonic()
    with zip_path.open("rb") as stream:
        archive = hashlib.file_digest(stream, "sha256").hexdigest()
    if archive != PINNED and not dry_run:
        raise SystemExit(f"Archive {archive[:12]}… is not the pinned {PINNED[:12]}…; use --dry-run.")
    cohort = load_olist_zip(zip_path)
    features = build_features(cohort, load_olist_tables(zip_path, TABLES))
    outcomes = cohort[["order_id", "outcome_available_date", "delivery_late", "delivery_days"]]
    frame = features.merge(outcomes, on="order_id", validate="one_to_one")
    y = frame["delivery_late"].to_numpy().astype(int)
    train, test, split = _split(frame, y, True)
    windows = folds(frame, train)

    oof: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    selection: dict[str, Any] = {}
    final: dict[str, Any] = {}
    val_rows = np.concatenate([v for _, v in windows])
    for name, columns in CANDIDATES.items():
        if name.startswith("hgb"):
            best, table = select_hgb(frame, y, columns, windows)
            selection[name] = {"chosen": best, "grid": table}
            make = lambda c=columns, b=best: hgb(c, b["params"], b["iterations"])  # noqa: E731
        else:
            selection[name] = {"chosen": "fixed (balanced logistic)"}
            make = lambda c=columns: logit(frame, c)  # noqa: E731
        preds = [
            make().fit(frame.iloc[fit][list(columns)], y[fit]).predict_proba(frame.iloc[val][list(columns)])[:, 1]
            for fit, val in windows
        ]
        oof[name] = (np.concatenate(preds), y[val_rows])
        selection[name]["fold_caught_at_5pct"] = [catch_rate(p, y[v]) for p, (_, v) in zip(preds, windows)]
        final[name] = make().fit(frame.iloc[train][list(columns)], y[train])

    public = logit(frame, PUBLIC_FEATURES).fit(frame.iloc[train][PUBLIC_FEATURES], y[train])
    hold = frame.iloc[test]
    yt = y[test]
    scores = {
        "shortest_promise": -hold["promised_days"].to_numpy(),
        "highest_freight": hold["freight_value"].to_numpy(),
        "public_logistic_4": public.predict_proba(hold[PUBLIC_FEATURES])[:, 1],
    }
    probabilities = {}
    for name, columns in CANDIDATES.items():
        raw = final[name].predict_proba(hold[list(columns)])[:, 1]
        scores[name] = raw
        probabilities[name] = calibrated(platt(*oof[name]), raw)
    rank_by_policy = {p: ranks(s) for p, s in scores.items()}

    policies: dict[str, Any] = {
        "random": {
            "capacity": [
                {
                    "capacity": c,
                    "reviewed": max(1, int(round(c * len(yt)))),
                    "late_caught_expected": round(max(1, int(round(c * len(yt)))) * yt.sum() / len(yt), 3),
                }
                for c in CAPACITIES
            ]
        }
    }
    for policy, rank in rank_by_policy.items():
        entry: dict[str, Any] = {
            "capacity": capacity_table(rank, yt),
            "average_precision": round(float(average_precision_score(yt, scores[policy])), 6),
        }
        if policy in probabilities:
            entry["brier_calibrated"] = round(float(brier_score_loss(yt, probabilities[policy])), 6)
            entry["reliability"] = reliability(probabilities[policy], yt)
        policies[policy] = entry
    pairs = [(c, b) for c in CANDIDATES for b in ("shortest_promise", "public_logistic_4")]
    intervals = bootstrap(rank_by_policy, yt, pairs)

    queues = daily_queues(
        hold["purchase_date"],
        frame.loc[frame["purchase_date"] < hold["purchase_date"].min(), "purchase_date"],
        {p: scores[p] for p in ("shortest_promise", *CANDIDATES)},
        yt,
        base="shortest_promise",
    )

    # Error analysis for the best candidate on validation: groups and permutation importance.
    lead = max(CANDIDATES, key=lambda c: policies[c]["capacity"][CAPACITIES.index(SELECT_AT)]["late_caught"])
    k5 = max(1, int(round(SELECT_AT * len(yt))))
    in_queue = rank_by_policy[lead] < k5
    seller_volume = pd.cut(
        hold["seller_prior_orders"].fillna(-1),
        [-2, -0.5, 10, 100, 1000, np.inf],
        labels=["multi-seller", "0-10", "11-100", "101-1000", ">1000"],
    )
    groups: dict[str, list[dict]] = {}
    for label, key in (
        ("customer_state", hold["customer_state"]),
        ("category", hold["category"]),
        ("seller_volume", seller_volume.astype(str)),
        ("month", pd.to_datetime(hold["purchase_date"]).dt.strftime("%Y-%m")),
    ):
        g = pd.DataFrame({"key": key.to_numpy(), "late": yt, "hit": yt * in_queue})
        agg = g.groupby("key").agg(orders=("late", "size"), late=("late", "sum"), late_in_queue=("hit", "sum"))
        agg = agg[agg["orders"] >= 200].sort_values("orders", ascending=False).head(15)
        groups[label] = [
            {"group": str(i), "orders": int(r.orders), "late": int(r.late), "late_in_queue": int(r.late_in_queue)}
            for i, r in agg.iterrows()
        ]
    fit, val = windows[-1]
    lead_cols = list(CANDIDATES[lead])
    lead_model = (
        hgb(CANDIDATES[lead], selection[lead]["chosen"]["params"], selection[lead]["chosen"]["iterations"])
        if lead.startswith("hgb")
        else logit(frame, lead_cols)
    ).fit(frame.iloc[fit][lead_cols], y[fit])
    importance = permutation_importance(
        lead_model, frame.iloc[val][lead_cols], y[val], scoring="average_precision", n_repeats=5, random_state=SEED
    )
    ranked = sorted(zip(lead_cols, importance.importances_mean, importance.importances_std), key=lambda r: -r[1])

    # Delivery-days what-if: quantile models, described, not causal.
    days = frame["delivery_days"].to_numpy()
    quantiles = []
    for q in (0.8, 0.9, 0.95):
        encode, mask = encoder(NAMES)
        regressor = HistGradientBoostingRegressor(
            loss="quantile", quantile=q, max_iter=200, random_state=SEED, categorical_features=mask
        )
        model = Pipeline([("encode", encode), ("model", regressor)])
        model.fit(frame.iloc[train][list(NAMES)], days[train])
        predicted = model.predict(hold[list(NAMES)])
        quantiles.append(
            {
                "quantile": q,
                "share_delivered_by_prediction": round(float((days[test] <= predicted).mean()), 4),
                "share_delivered_by_promise": round(float((yt == 0).mean()), 4),
                "median_prediction_minus_promise_days": round(
                    float(np.median(predicted - hold["promised_days"].to_numpy())), 2
                ),
            }
        )

    with PROTOCOL.open("rb") as stream:
        protocol_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    report = {
        "schema_version": 1,
        "protocol_sha256": protocol_sha,
        "archive_sha256": archive,
        "pinned_archive": archive == PINNED,
        "cohort": {
            "eligible_orders": len(frame),
            "train": len(train),
            "holdout": len(test),
            "holdout_late": int(yt.sum()),
        },
        "split": {k: split[k] for k in ("cutoff", "train_end", "test_start", "purged_pending_labels")},
        "features": [{"name": f.name, "available": f.available, "kind": f.kind} for f in REGISTRY],
        "validation": {"windows": [{"fit": len(f), "validate": len(v)} for f, v in windows], "selection": selection},
        "holdout": policies,
        "bootstrap": intervals,
        "decision": decide(intervals),
        "secondary_daily_queues": queues,
        "list_overlap_with_shortest_promise_at_5pct": list_overlap(
            rank_by_policy, "shortest_promise", max(1, int(round(SELECT_AT * len(yt))))
        ),
        "error_analysis": {
            "policy": lead,
            "capacity": SELECT_AT,
            "groups": groups,
            "permutation_importance_last_window": [
                {"feature": n, "mean": round(float(m), 6), "std": round(float(s), 6)} for n, m, s in ranked
            ],
        },
        "delivery_days_what_if": {
            "note": "Descriptive. Changing promises could change behaviour; not causal.",
            "quantiles": quantiles,
        },
    }
    capacity = {
        "schema_version": 1,
        "source": "training/reports/delivery-v2.json",
        "archive_sha256": archive,
        "holdout_orders": len(test),
        "holdout_late": int(yt.sum()),
        "curve": {
            p: [
                {"capacity": round(c, 3), "late_caught": caught(r, yt, max(1, int(round(c * len(yt)))))}
                for c in np.arange(0.005, 0.2001, 0.005)
            ]
            for p, r in rank_by_policy.items()
        },
        "intervals": intervals["late_caught"],
    }
    print(f"Finished in {time.monotonic() - started:.0f} s", file=sys.stderr)
    return report, capacity


def decide(intervals: dict) -> dict:
    key = str(SELECT_AT)
    winners = [c for c in CANDIDATES if intervals["differences"][f"{c} - shortest_promise"][key][0] > 0]
    return {
        "rule": "A candidate replaces shortest promise only if the lower 95% bound of its paired gain at 5% capacity is above zero.",
        "candidates_beating_shortest_promise": winners,
        "recommendation": winners[0] if len(winners) == 1 else ("see report" if winners else "shortest_promise"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Allow another archive; write only --out")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.dry_run and not args.out:
        raise SystemExit("--dry-run needs --out outside training/ and frontend/.")
    report, capacity = run(args.zip, args.dry_run)
    if args.dry_run:
        args.out.write_text(json.dumps({"report": report, "capacity": capacity}, indent=2) + "\n")
        return
    if args.check:
        if json.loads(REPORT.read_text()) != report or json.loads(CAPACITY.read_text()) != capacity:
            raise SystemExit("delivery-v2 report differs from the committed one.")
        return
    REPORT.write_text(json.dumps(report, indent=2) + "\n")
    CAPACITY.write_text(json.dumps(capacity, indent=2) + "\n")


if __name__ == "__main__":
    main()
