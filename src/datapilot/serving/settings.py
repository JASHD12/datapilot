"""Runtime settings for the public API and the embedded local workbench."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

DEFAULT_ORIGINS = (
    "https://datapilot-analyst.pages.dev",
    "https://jashdeep-datapilot.pages.dev",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def _public_snapshot() -> Path:
    return Path(os.getenv("DATAPILOT_ROOT", Path(__file__).resolve().parents[3])) / "frontend" / "olist-snapshot.json"


@dataclass(frozen=True)
class ServingSettings:
    model_dir: Path | None = None
    model_mode: Literal["olist", "synthetic"] = "olist"
    snapshot_path: Path = field(default_factory=_public_snapshot)
    state_dir: Path = Path(".datapilot/serving")
    api_key: str | None = None
    rate_limit: str = "60/minute"
    max_body_bytes: int = 1_000_000
    max_batch_rows: int = 1_000
    cors_origins: tuple[str, ...] = field(default=DEFAULT_ORIGINS)
    log_predictions: bool = True
    release_id: str | None = None
    # Trusted reverse proxies in front of the app. 0 keys rate limits by socket peer.
    proxy_hops: int = 0
    analyst_rate_limit: str = "60/minute"
    # Visitor-written SQL over the published study tables. The public image turns it on.
    sql_sandbox: bool = False
    sql_rate_limit: str = "10/minute"
    # The read-only MCP endpoint at /mcp. The public image turns it on.
    mcp: bool = False

    @classmethod
    def from_env(cls, state_dir: Path | None = None) -> ServingSettings:
        env = os.environ
        origins = env.get("DATAPILOT_CORS_ORIGINS")
        mode = env.get("DATAPILOT_MODEL_MODE", "olist")
        if mode not in ("olist", "synthetic"):
            raise ValueError("DATAPILOT_MODEL_MODE must be olist or synthetic.")
        return cls(
            model_dir=Path(env["DATAPILOT_MODEL_DIR"]) if env.get("DATAPILOT_MODEL_DIR") else None,
            model_mode="synthetic" if mode == "synthetic" else "olist",
            state_dir=state_dir or Path(env.get("DATAPILOT_STATE_DIR", ".datapilot")) / "serving",
            api_key=env.get("DATAPILOT_API_KEY") or None,
            rate_limit=env.get("DATAPILOT_RATE_LIMIT", "60/minute"),
            max_body_bytes=int(env.get("DATAPILOT_MAX_BODY_BYTES", "1000000")),
            max_batch_rows=int(env.get("DATAPILOT_MAX_BATCH_ROWS", "1000")),
            cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()) if origins else DEFAULT_ORIGINS,
            log_predictions=env.get("DATAPILOT_LOG_PREDICTIONS", "1") != "0",
            release_id=verify_release(Path(env["DATAPILOT_RELEASE_MANIFEST"]))
            if env.get("DATAPILOT_RELEASE_MANIFEST")
            else None,
            proxy_hops=_bounded_int(env.get("DATAPILOT_PROXY_HOPS", "0"), "DATAPILOT_PROXY_HOPS", 0, 5),
            analyst_rate_limit=env.get("DATAPILOT_ANALYST_RATE_LIMIT") or env.get("DATAPILOT_RATE_LIMIT", "60/minute"),
            sql_sandbox=env.get("DATAPILOT_SQL_SANDBOX", "0") == "1",
            mcp=env.get("DATAPILOT_MCP", "0") == "1",
            sql_rate_limit=env.get("DATAPILOT_SQL_RATE_LIMIT") or "10/minute",
        )


def _bounded_int(value: str, name: str, low: int, high: int) -> int:
    try:
        number = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
    if not low <= number <= high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    return number


def verify_release(path: Path) -> str:
    """Bind readiness to the staged code, model exports, evidence and evaluation reports."""
    manifest = json.loads(path.read_text())
    release_id = str(manifest.pop("release_id"))
    canonical = (json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False, ensure_ascii=False) + "\n").encode()
    if manifest.get("target") != "space" or hashlib.sha256(canonical).hexdigest() != release_id:
        raise ValueError("Invalid Space release manifest.")
    root = path.parent.resolve()
    for name, digest in manifest["files"].items():
        file = root / name
        if (
            not file.resolve().is_relative_to(root)
            or file.is_symlink()
            or hashlib.sha256(file.read_bytes()).hexdigest() != digest
        ):
            raise ValueError("Space release file digest mismatch.")
    return release_id
