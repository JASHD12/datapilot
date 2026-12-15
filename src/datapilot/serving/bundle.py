"""Train, persist, verify and apply the served model bundle.

The public reference reads pinned browser coefficients without loading a pickle.
A locally trained bundle is a directory holding ``manifest.json`` plus one joblib artifact per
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
from ..public_demo import PUBLIC_FEATURES, predict_exported
from .settings import ServingSettings

MANIFEST = "manifest.json"
TASKS = {
    "late_delivery": {"target": "delivery_late", "classification": True},
    "delivery_days": {"target": "delivery_days", "classification": False},
}
NUMERIC_BINS = 10
# Pin the exact supervised exports and their data lineage, independently of unrelated UI assets.
OLIST_MODEL_SHA256 = "294c5aff47fa1caede95ba568ef2fc80ce3f7484cc3e03001fd316d2dd54d677"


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
            "reference": _reference(x.iloc[train], names),
        }
    manifest = {
        "bundle_version": hashlib.sha256(
            json.dumps(
                {"models": models, "synthetic": synthetic, "source": source}, sort_keys=True, allow_nan=False
            ).encode()
        ).hexdigest()[:16],
        "created_at": datetime.now(UTC).isoformat(),
        "synthetic": synthetic,
        "data_source": source,
        "models": models,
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
    pipeline: Pipeline | None
    features: list[str]
    meta: dict[str, Any]


class ModelBundle:
    def __init__(self, directory: Path):
        self.models: dict[str, LoadedModel] = {}
        self.manifest: dict[str, Any]
        if directory.is_file():
            self._load_public(directory)
            return
        manifest_path = directory / MANIFEST
        if not manifest_path.exists():
            raise BundleError(f"No {MANIFEST} in {directory}.")
        self.manifest = json.loads(manifest_path.read_text())
        if set(self.manifest.get("models", {})) != set(TASKS):
            raise BundleError("Bundle must contain both delivery models.")
        for name, meta in self.manifest["models"].items():
            path = directory / meta["file"]
            if _sha256(path) != meta["sha256"]:
                raise BundleError(f"Integrity check failed for {meta['file']}.")
            payload = joblib.load(path)
            self.models[name] = LoadedModel(name, payload["pipeline"], payload["features"], meta)

    def _load_public(self, path: Path) -> None:
        try:
            snapshot = json.loads(path.read_text())
            exported = snapshot["browser_models"]
            payload = {
                "browser_models": exported,
                "dataset_hash": snapshot["dataset_hash"],
                "archive_sha256": snapshot["source"]["archive_sha256"],
            }
            encoded = json.dumps(payload, sort_keys=True, allow_nan=False, separators=(",", ":"), ensure_ascii=False)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise BundleError("Invalid Olist model export.") from exc
        digest = hashlib.sha256(encoded.encode()).hexdigest()
        if digest != OLIST_MODEL_SHA256:
            raise BundleError("Integrity check failed for the Olist model export.")
        for name, kind in (("late_delivery", "classification"), ("delivery_days", "regression")):
            meta = exported[kind]
            if meta["features"] != PUBLIC_FEATURES or meta["target"] != TASKS[name]["target"]:
                raise BundleError("Unexpected order-time feature or target mapping.")
            for example in meta["validation_examples"]:
                if abs(predict_exported(meta, example["input"]) - example["expected"]) > 1e-9:
                    raise BundleError("The export failed its prediction probes.")
            self.models[name] = LoadedModel(name, None, meta["features"], meta | {"estimator": meta["name"]})
        self.manifest = {
            "bundle_version": "olist-" + digest[:16],
            "artifact_sha256": digest,
            "dataset_hash": payload["dataset_hash"],
            "archive_sha256": payload["archive_sha256"],
            "created_at": None,
            "synthetic": False,
            "data_source": "Olist historical delivered orders (CC BY-NC-SA 4.0)",
            "models": {name: model.meta for name, model in self.models.items()},
            "model_card": {
                "intended_use": "Historical demonstration of the browser reference models.",
                "limitations": list(dict.fromkeys(item for meta in exported.values() for item in meta["limitations"])),
            },
        }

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
            "artifact_sha256": self.manifest.get("artifact_sha256"),
            "dataset_hash": self.manifest.get("dataset_hash"),
            "archive_sha256": self.manifest.get("archive_sha256"),
            "data_source": self.manifest["data_source"],
            "model_card": self.manifest["model_card"],
            "models": {
                n: {k: m.meta[k] for k in ("estimator", "target", "features", "metrics", "train_rows", "test_rows")}
                | {
                    "training_window_end": m.meta["split"].get("train_end"),
                    "reference_available": bool(m.meta.get("reference")),
                    "input_units": m.meta.get("input_units"),
                }
                for n, m in self.models.items()
            },
        }

    def predict(self, name: str, rows: pd.DataFrame, top_k: int = 4) -> list[dict[str, Any]]:
        model = self.models[name]
        x = rows.reindex(columns=model.features)
        if model.pipeline is None:
            # Reuse the published, stable sigmoid implementation and named input order.
            meta = model.meta
            names = model.features
            outputs = [predict_exported(meta, row) for row in x.to_dict("records")]
            values = x.to_numpy(dtype=float)
            imputed = np.where(np.isfinite(values), values, meta["impute"])
            contributions = (imputed - meta["mean"]) / meta["scale"] * meta["coefficients"]
        else:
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


def load_or_train(settings: ServingSettings) -> ModelBundle:
    """Never silently substitute fixture predictions for a missing public artifact."""
    if settings.model_dir is not None:
        return ModelBundle(settings.model_dir)
    if settings.model_mode == "olist":
        if not settings.snapshot_path.is_file():
            raise BundleError("The pinned Olist snapshot is missing.")
        return ModelBundle(settings.snapshot_path)
    if settings.model_mode != "synthetic":
        raise BundleError("Unrecognized model mode.")
    fallback = settings.state_dir / "models"
    if not (fallback / MANIFEST).exists():
        train_bundle(
            demo_frame(),
            fallback,
            synthetic=True,
            source="Synthetic demonstration generated by DataPilot; not real company data.",
        )
    fixture = ModelBundle(fallback)
    if not fixture.synthetic:
        raise BundleError("The configured fixture is not synthetic.")
    return fixture


__all__ = ["BundleError", "ModelBundle", "load_or_train", "train_bundle"]
