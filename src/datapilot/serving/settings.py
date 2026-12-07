"""Runtime settings read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_ORIGINS = ("https://jashdeep-datapilot.pages.dev", "http://localhost:5173", "http://127.0.0.1:5173")


@dataclass(frozen=True)
class ServingSettings:
    model_dir: Path | None = None
    state_dir: Path = Path(".datapilot/serving")
    api_key: str | None = None
    rate_limit: str = "60/minute"
    max_body_bytes: int = 1_000_000
    max_batch_rows: int = 1_000
    cors_origins: tuple[str, ...] = field(default=DEFAULT_ORIGINS)
    log_predictions: bool = True

    @classmethod
    def from_env(cls, state_dir: Path | None = None) -> ServingSettings:
        env = os.environ
        origins = env.get("DATAPILOT_CORS_ORIGINS")
        return cls(
            model_dir=Path(env["DATAPILOT_MODEL_DIR"]) if env.get("DATAPILOT_MODEL_DIR") else None,
            state_dir=state_dir or Path(env.get("DATAPILOT_STATE_DIR", ".datapilot")) / "serving",
            api_key=env.get("DATAPILOT_API_KEY") or None,
            rate_limit=env.get("DATAPILOT_RATE_LIMIT", "60/minute"),
            max_body_bytes=int(env.get("DATAPILOT_MAX_BODY_BYTES", "1000000")),
            max_batch_rows=int(env.get("DATAPILOT_MAX_BATCH_ROWS", "1000")),
            cors_origins=tuple(o.strip() for o in origins.split(",") if o.strip()) if origins else DEFAULT_ORIGINS,
        )
