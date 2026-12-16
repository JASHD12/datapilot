"""Replay the holdout as weekly historical traffic for the public four-input model.

For each purchase week of the holdout: volume, input drift (PSI against the
training-period histograms, using the serving code's own reference format and
PSI function) and late orders caught when reviewing 5 % of that week's orders,
for the model and for shortest promise. A week's catch figures are marked with
the date its last label arrived: before then a real monitor could not have
computed them.

This is a replay of 2018 data, not live monitoring.

  python scripts/build_monitoring_replay.py --zip <pinned archive>       # writes frontend/monitoring-replay.json
  python scripts/build_monitoring_replay.py --zip <archive> --dry-run --out /tmp/replay.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from datapilot.ml import _preprocessor, _split  # noqa: E402
from datapilot.olist import load_olist_zip  # noqa: E402
from datapilot.public_demo import PUBLIC_FEATURES  # noqa: E402
from datapilot.serving.bundle import _reference  # noqa: E402
from datapilot.serving.monitoring import _status, psi  # noqa: E402

OUT = ROOT / "frontend" / "monitoring-replay.json"
PINNED = json.loads((ROOT / "frontend" / "olist-snapshot.json").read_text())["source"]["archive_sha256"]
CAPACITY = 0.05
MIN_WEEK = 200


def week_psi(reference: dict, frame: pd.DataFrame) -> dict[str, float]:
    out = {}
    for name, ref in reference.items():
        values = frame[name].dropna().to_numpy(dtype=float)
        edges = np.asarray(ref["edges"])
        counts, _ = np.histogram(np.clip(values, edges[0], edges[-1]), bins=edges)
        out[name] = round(psi(ref["proportions"], (counts / len(values)).tolist()), 4)
    return out


def caught_top(score: np.ndarray, y: np.ndarray, capacity: float) -> tuple[int, int]:
    k = max(1, int(round(capacity * len(y))))
    order = np.lexsort((np.arange(len(score)), -score))[:k]
    return k, int(y[order].sum())


def build(frame: pd.DataFrame, archive: str) -> dict:
    y = frame["delivery_late"].to_numpy().astype(int)
    train, test, split = _split(frame, y, True)
    model = Pipeline(
        [
            ("prep", _preprocessor(frame.iloc[train][PUBLIC_FEATURES])),
            ("model", LogisticRegression(max_iter=700, class_weight="balanced", random_state=42)),
        ]
    ).fit(frame.iloc[train][PUBLIC_FEATURES], y[train])
    reference = _reference(frame.iloc[train], PUBLIC_FEATURES)
    hold = frame.iloc[test].copy()
    hold["late"] = y[test]
    hold["score"] = model.predict_proba(hold[PUBLIC_FEATURES])[:, 1]
    hold["week"] = pd.to_datetime(hold["purchase_date"]).dt.to_period("W-SUN").dt.start_time
    weeks = []
    for week, group in hold.groupby("week", sort=True):
        if len(group) < MIN_WEEK:
            continue
        drift = week_psi(reference, group)
        worst = max(drift.values())
        late = group["late"].to_numpy()
        reviewed, model_hits = caught_top(group["score"].to_numpy(), late, CAPACITY)
        _, promise_hits = caught_top(-group["promised_days"].to_numpy(), late, CAPACITY)
        weeks.append(
            {
                "week_start": week.date().isoformat(),
                "orders": len(group),
                "late": int(late.sum()),
                "psi": drift,
                "max_psi": worst,
                "drift_status": _status(worst),
                "reviewed": reviewed,
                "late_caught_model": model_hits,
                "late_caught_shortest_promise": promise_hits,
                "labels_complete_at": pd.to_datetime(group["outcome_available_date"]).max().date().isoformat(),
            }
        )
    return {
        "schema_version": 1,
        "kind": "historical replay",
        "note": (
            "Holdout orders replayed by purchase week. Not live traffic. Catch figures need every label of the "
            "week, available only from labels_complete_at. The archive holds only orders delivered before it was "
            "cut, so the last weeks keep mostly fast deliveries: their drift and catch figures are biased."
        ),
        "archive_sha256": archive,
        "model": "Public four-input logistic, refitted on the training period with the published settings",
        "features": PUBLIC_FEATURES,
        "capacity": CAPACITY,
        "min_week_orders": MIN_WEEK,
        "split": {k: split[k] for k in ("cutoff", "test_start")},
        "psi_thresholds": {"stable": "< 0.1", "watch": "0.1 to 0.25", "drift": ">= 0.25"},
        "reference": reference,
        "weeks": weeks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--zip", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    with args.zip.open("rb") as stream:
        archive = hashlib.file_digest(stream, "sha256").hexdigest()
    if archive != PINNED and not args.dry_run:
        raise SystemExit("Not the pinned archive; use --dry-run with --out.")
    if args.dry_run and not args.out:
        raise SystemExit("--dry-run needs --out.")
    report = build(load_olist_zip(args.zip), archive)
    target = args.out if args.dry_run else OUT
    if args.check:
        if json.loads(OUT.read_text()) != json.loads(json.dumps(report)):
            raise SystemExit("monitoring-replay.json is stale.")
        return
    target.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"weeks": len(report["weeks"]), "out": str(target)}))


if __name__ == "__main__":
    main()
