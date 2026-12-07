"""Train, persist, verify and apply the served model bundle.

A bundle is a directory holding ``manifest.json`` plus one joblib artifact per
model. The manifest records artifact hashes (verified on load), metrics against
baselines, the training window and a reference distribution for drift checks.
Only load bundles you produced: joblib uses pickle internally.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, brier_score_loss, mean_absolute_error, roc_auc_score
from sklearn.pipeline import Pipeline

from ..data import demo_frame
from ..ml import RANDOM_SEED, _prepare, _preprocessor

MANIFEST = "manifest.json"
TASKS = {
    "late_delivery": {"target": "delivery_late", "classification": True},
    "delivery_days": {"target": "delivery_days", "classification": False},
}
NUMERIC_BINS = 10


class BundleError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _reference(frame: pd.DataFrame, features: list[str]) -> dict[str, Any]:
    """Training-window feature distribution used later for PSI drift checks."""
    reference: dict[str, Any] = {}
    for name in features:
        column = frame[name]
        if pd.api.types.is_numeric_dtype(column):
            values = column.dropna().to_numpy(dtype=float)
            edges = np.unique(np.quantile(values, np.linspace(0, 1, NUMERIC_BINS + 1)))
            counts, _ = np.histogram(np.clip(values, edges[0], edges[-1]), bins=edges)
            reference[name] = {
                "type": "numeric",
                "edges": [float(e) for e in edges],
                "proportions": [float(c) / len(values) for c in counts],
                "missing_rate": float(column.isna().mean()),
                "mean": float(values.mean()),
            }
        else:
            shares = column.fillna("(missing)").astype(str).value_counts(normalize=True)
            reference[name] = {"type": "categorical", "proportions": {str(k): float(v) for k, v in shares.items()}}
    return reference


def train_bundle(frame: pd.DataFrame, out_dir: Path, *, synthetic: bool, source: str) -> dict[str, Any]:
    """Fit the served models on a chronological split, then refit nothing: the fitted-on-train model ships."""
    out_dir.mkdir(parents=True, exist_ok=True)
    models: dict[str, Any] = {}
    reference_features: list[str] = []
    for task, spec in TASKS.items():
        target, classification = str(spec["target"]), bool(spec["classification"])
        _, x, y, _labels, names, excluded, train, test, split = _prepare(frame, target, None, classification)
        pipeline = Pipeline(
            [
                ("preprocessor", _preprocessor(x.iloc[train])),
                (
                    "model",
                    LogisticRegression(max_iter=700, random_state=RANDOM_SEED) if classification else Ridge(alpha=10.0),
                ),
            ]
        )
        pipeline.fit(x.iloc[train], y[train])
        if classification:
            baseline = DummyClassifier(strategy="prior").fit(x.iloc[train], y[train])
            prob = pipeline.predict_proba(x.iloc[test])[:, 1]
            base_prob = baseline.predict_proba(x.iloc[test])[:, 1]
            metrics = {
                "roc_auc": float(roc_auc_score(y[test], prob)),
                "pr_auc": float(average_precision_score(y[test], prob)),
                "brier": float(brier_score_loss(y[test], prob)),
                "baseline_brier": float(brier_score_loss(y[test], base_prob)),
                "test_positive_rate": float(np.mean(y[test])),
            }
        else:
            baseline = DummyRegressor(strategy="median").fit(x.iloc[train], y[train])
            pred = pipeline.predict(x.iloc[test])
            metrics = {
                "mae": float(mean_absolute_error(y[test], pred)),
                "baseline_mae": float(mean_absolute_error(y[test], baseline.predict(x.iloc[test]))),
            }
        artifact = out_dir / f"{task}.joblib"
        joblib.dump({"pipeline": pipeline, "features": names}, artifact)
        models[task] = {
            "file": artifact.name,
            "sha256": _sha256(artifact),
            "estimator": type(pipeline.named_steps["model"]).__name__,
            "target": target,
            "features": names,
            "excluded_features": excluded,
            "metrics": metrics,
            "train_rows": int(len(train)),
            "test_rows": int(len(test)),
            "split": split,
        }
        reference_features = names
    manifest = {
        "bundle_version": hashlib.sha256("".join(m["sha256"] for m in models.values()).encode()).hexdigest()[:12],
        "created_at": datetime.now(UTC).isoformat(),
        "synthetic": synthetic,
        "data_source": source,
        "models": models,
        "reference": _reference(frame, reference_features),
        "model_card": {
            "intended_use": "Order-time delivery risk scoring demonstration."
            if synthetic
            else "Order-time delivery risk scoring.",
            "limitations": [
                "Linear models; probabilities are uncalibrated scores.",
                "Reasons are exact linear contributions, not causal effects.",
            ]
            + (["Trained on synthetic data: outputs carry no real-world meaning."] if synthetic else []),
        },
    }
    (out_dir / MANIFEST).write_text(json.dumps(manifest, indent=2, allow_nan=False))
    return manifest


@dataclass
class LoadedModel:
    name: str
    pipeline: Pipeline
    features: list[str]
    meta: dict[str, Any]


class ModelBundle:
    def __init__(self, directory: Path):
        manifest_path = directory / MANIFEST
        if not manifest_path.exists():
            raise BundleError(f"No {MANIFEST} in {directory}.")
        self.manifest: dict[str, Any] = json.loads(manifest_path.read_text())
        self.directory = directory
        self.models: dict[str, LoadedModel] = {}
        for name, meta in self.manifest["models"].items():
            path = directory / meta["file"]
            if _sha256(path) != meta["sha256"]:
                raise BundleError(f"Integrity check failed for {meta['file']}.")
            payload = joblib.load(path)
            self.models[name] = LoadedModel(name, payload["pipeline"], payload["features"], meta)

    @property
    def version(self) -> str:
        return str(self.manifest["bundle_version"])

    @property
    def synthetic(self) -> bool:
        return bool(self.manifest["synthetic"])

    @property
    def features(self) -> list[str]:
        return next(iter(self.models.values())).features

    def describe(self) -> dict[str, Any]:
        return {
            "bundle_version": self.version,
            "synthetic": self.synthetic,
            "created_at": self.manifest["created_at"],
            "data_source": self.manifest["data_source"],
            "model_card": self.manifest["model_card"],
            "models": {
                n: {k: m.meta[k] for k in ("estimator", "target", "features", "metrics", "train_rows", "test_rows")}
                | {"training_window_end": m.meta["split"].get("train_end")}
                for n, m in self.models.items()
            },
        }

    def predict(self, name: str, rows: pd.DataFrame, top_k: int = 4) -> list[dict[str, Any]]:
        model = self.models[name]
        x = rows.reindex(columns=model.features)
        pre = model.pipeline.named_steps["preprocessor"]
        estimator = model.pipeline.named_steps["model"]
        transformed = np.asarray(pre.transform(x), dtype=float)
        names = list(pre.get_feature_names_out())
        coefficients = np.asarray(estimator.coef_, dtype=float).reshape(-1)
        contributions = transformed * coefficients
        if name == "late_delivery":
            outputs = model.pipeline.predict_proba(x)[:, 1]
        else:
            outputs = model.pipeline.predict(x)
        results = []
        for i, value in enumerate(outputs):
            order = np.argsort(-np.abs(contributions[i]))[:top_k]
            reasons = [
                {
                    "feature": names[j],
                    "contribution": round(float(contributions[i, j]), 4),
                    "direction": "increases" if contributions[i, j] > 0 else "decreases",
                }
                for j in order
                if contributions[i, j] != 0
            ]
            results.append({"value": float(value), "reasons": reasons})
        return results


def load_or_train(model_dir: Path | None, state_dir: Path) -> ModelBundle:
    """Load a configured bundle, else train (once) a clearly labelled synthetic demo bundle."""
    if model_dir is not None:
        return ModelBundle(model_dir)
    fallback = state_dir / "models"
    if not (fallback / MANIFEST).exists():
        train_bundle(
            demo_frame(),
            fallback,
            synthetic=True,
            source="Synthetic demonstration generated by DataPilot; not real company data.",
        )
    return ModelBundle(fallback)


__all__ = ["BundleError", "ModelBundle", "load_or_train", "train_bundle"]
