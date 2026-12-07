"""Prediction logging (no identifiers) and PSI drift against the training reference."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

MIN_ROWS_FOR_DRIFT = 30
EPS = 1e-4


def psi(expected: list[float], actual: list[float]) -> float:
    e = np.clip(np.asarray(expected, dtype=float), EPS, None)
    a = np.clip(np.asarray(actual, dtype=float), EPS, None)
    return float(np.sum((a - e) * np.log(a / e)))


def _status(value: float) -> str:
    return "stable" if value < 0.1 else "moderate_shift" if value < 0.25 else "significant_shift"


class PredictionLog:
    """Append-only log of order features and model outputs. Callers must pass no personal data."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS predictions (id INTEGER PRIMARY KEY, ts TEXT, model TEXT, "
                "bundle TEXT, features TEXT, output REAL)"
            )

    def record(self, model: str, bundle: str, features: dict[str, Any], output: float) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO predictions (ts, model, bundle, features, output) VALUES (?,?,?,?,?)",
                (datetime.now(UTC).isoformat(), model, bundle, json.dumps(features, allow_nan=False), output),
            )

    def recent(self, model: str, limit: int = 5_000) -> list[dict[str, Any]]:
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT features, output FROM predictions WHERE model=? ORDER BY id DESC LIMIT ?", (model, limit)
            ).fetchall()
        return [{"features": json.loads(f), "output": o} for f, o in rows]

    def writable(self) -> bool:
        try:
            with sqlite3.connect(self.path) as db:
                db.execute("SELECT 1")
            return True
        except sqlite3.Error:
            return False


def drift_report(log: PredictionLog, reference: dict[str, Any], model: str = "late_delivery") -> dict[str, Any]:
    rows = log.recent(model)
    summary: dict[str, Any] = {"model": model, "logged_predictions": len(rows), "min_rows": MIN_ROWS_FOR_DRIFT}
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
            features[name] = {"psi": round(value, 4), "status": _status(value), "live_mean": round(float(present.mean()), 4),
                              "reference_mean": round(ref["mean"], 4)}
        else:
            live = [str(v) if v is not None else "(missing)" for v in values]
            categories = sorted(set(ref["proportions"]) | set(live))
            expected = [ref["proportions"].get(c, 0.0) for c in categories]
            actual = [live.count(c) / len(live) for c in categories]
            value = psi(expected, actual)
            features[name] = {"psi": round(value, 4), "status": _status(value)}
    worst = max((f["psi"] for f in features.values() if f.get("psi") is not None), default=0.0)
    return summary | {
        "status": _status(worst),
        "max_psi": round(worst, 4),
        "features": features,
        "method": "Population Stability Index vs training window (<0.1 stable, 0.1-0.25 moderate, >=0.25 significant).",
        "mean_output": round(float(np.mean([r["output"] for r in rows])), 4),
    }
