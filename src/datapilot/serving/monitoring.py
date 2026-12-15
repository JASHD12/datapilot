"""Prediction logging (no identifiers) and PSI drift against the training reference."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import numpy as np

MIN_ROWS_FOR_DRIFT = 30
EPS = 1e-4


def psi(expected: list[float], actual: list[float]) -> float:
    e = np.clip(np.asarray(expected, dtype=float), EPS, None)
    a = np.clip(np.asarray(actual, dtype=float), EPS, None)
    return float(np.sum((a - e) * np.log(a / e)))


def _status(value: float) -> str:
    return "stable" if value < 0.1 else "moderate_shift" if value < 0.25 else "significant_shift"


Channel = Literal["single", "batch"]
Event = tuple[str, dict[str, Any], float]


class PredictionLog:
    """Store versioned model inputs. Pre-v2 unlabelled traffic never enters a comparison."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS prediction_events (id INTEGER PRIMARY KEY, ts TEXT, model TEXT, "
                "bundle TEXT, synthetic INTEGER, channel TEXT, features TEXT, output REAL)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS prediction_windows ON prediction_events "
                "(model, bundle, synthetic, channel, id)"
            )

    def record_many(self, events: Iterable[Event], bundle: str, synthetic: bool, channel: Channel) -> None:
        now = datetime.now(UTC).isoformat()
        with sqlite3.connect(self.path) as db:
            db.executemany(
                "INSERT INTO prediction_events (ts, model, bundle, synthetic, channel, features, output) "
                "VALUES (?,?,?,?,?,?,?)",
                (
                    (now, model, bundle, synthetic, channel, json.dumps(features, allow_nan=False), output)
                    for model, features, output in events
                ),
            )

    def recent(
        self, model: str, bundle: str, synthetic: bool, channel: Channel, limit: int = 5_000
    ) -> list[dict[str, Any]]:
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT ts, features, output FROM prediction_events WHERE model=? AND bundle=? AND synthetic=? "
                "AND channel=? ORDER BY id DESC LIMIT ?",
                (model, bundle, synthetic, channel, limit),
            ).fetchall()
        return [{"ts": ts, "features": json.loads(f), "output": o} for ts, f, o in rows]

    def writable(self) -> bool:
        try:
            with sqlite3.connect(self.path, timeout=0.25) as db:
                # A SELECT also succeeds on a read-only database. Roll back this write probe.
                db.execute("INSERT INTO prediction_events DEFAULT VALUES")
                db.rollback()
            return True
        except sqlite3.Error:
            return False


def drift_report(
    log: PredictionLog, reference: dict[str, Any] | None, model: str, bundle: str, synthetic: bool, channel: Channel
) -> dict[str, Any]:
    rows = log.recent(model, bundle, synthetic, channel)
    summary: dict[str, Any] = {
        "model": model,
        "bundle_version": bundle,
        "synthetic": synthetic,
        "channel": channel,
        "logged_predictions": len(rows),
        "min_rows": MIN_ROWS_FOR_DRIFT,
        "window_start": rows[-1]["ts"] if rows else None,
        "window_end": rows[0]["ts"] if rows else None,
    }
    if not reference:
        return summary | {
            "status": "reference_unavailable",
            "features": {},
            "reason": "No training-only histogram in this model export.",
        }
    if len(rows) < MIN_ROWS_FOR_DRIFT:
        return summary | {"status": "insufficient_data", "features": {}}
    features: dict[str, Any] = {}
    for name, ref in reference.items():
        values = [r["features"].get(name) for r in rows]
        if ref["type"] == "numeric":
            present = np.asarray([v for v in values if v is not None], dtype=float)
            if len(present) < MIN_ROWS_FOR_DRIFT // 2:
                features[name] = {"status": "insufficient_data", "psi": None}
                continue
            edges = np.asarray(ref["edges"])
            counts, _ = np.histogram(np.clip(present, edges[0], edges[-1]), bins=edges)
            value = psi(ref["proportions"], (counts / len(present)).tolist())
            features[name] = {
                "psi": round(value, 4),
                "status": _status(value),
                "live_mean": round(float(present.mean()), 4),
                "reference_mean": round(ref["mean"], 4),
            }
        else:
            live = [str(v) if v is not None else "(missing)" for v in values]
            categories = sorted(set(ref["proportions"]) | set(live))
            expected = [ref["proportions"].get(c, 0.0) for c in categories]
            actual = [live.count(c) / len(live) for c in categories]
            value = psi(expected, actual)
            features[name] = {"psi": round(value, 4), "status": _status(value)}
    measured = [f["psi"] for f in features.values() if f.get("psi") is not None]
    if not measured:
        return summary | {"status": "insufficient_data", "features": features}
    worst = max(measured)
    return summary | {
        "status": _status(worst),
        "max_psi": round(worst, 4),
        "features": features,
        "method": "Population Stability Index vs training window (<0.1 stable, 0.1-0.25 moderate, >=0.25 significant).",
        "mean_output": round(float(np.mean([r["output"] for r in rows])), 4),
    }
