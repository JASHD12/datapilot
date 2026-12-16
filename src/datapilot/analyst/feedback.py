"""Opt-in answer feedback.

Always: an anonymous counter per rating. Only when the operator configures a private
Hugging Face dataset (``DATAPILOT_FEEDBACK_REPO`` and ``DATAPILOT_FEEDBACK_TOKEN``):
one JSON line per feedback, uploaded in batches. The question text is included only
when the visitor ticks "include my question". No IP address or rate-limit key is stored.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Reason = Literal["wrong_numbers", "wrong_tool", "should_answer", "should_refuse", "unclear", "slow", "other"]


class FeedbackIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    request_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    rating: Literal["up", "down"]
    reason: Reason | None = None
    include_question: bool = False
    question: str | None = Field(default=None, min_length=2, max_length=512)


class FeedbackStore:
    def __init__(self, state_dir: Path):
        self.repo = os.environ.get("DATAPILOT_FEEDBACK_REPO", "")
        self.token = os.environ.get("DATAPILOT_FEEDBACK_TOKEN", "")
        self.enabled = bool(self.repo and self.token)
        self.lock = threading.Lock()
        self.folder = state_dir / "feedback"
        self.path = self.folder / f"feedback-{datetime.now(UTC):%Y%m%dT%H%M%S}.jsonl"
        self.scheduler: Any = None
        if self.enabled:
            self.folder.mkdir(parents=True, exist_ok=True)
            try:
                from huggingface_hub import CommitScheduler

                self.scheduler = CommitScheduler(
                    repo_id=self.repo,
                    repo_type="dataset",
                    folder_path=self.folder,
                    path_in_repo="feedback",
                    every=10,
                    private=True,
                    token=self.token,
                )
            except Exception:  # noqa: BLE001 - feedback must never take the service down
                self.enabled = False

    def describe(self) -> dict[str, Any]:
        return {
            "stores_rows": self.enabled,
            "notice": (
                "Ratings are counted anonymously. If you tick 'include my question', the question text, the rating "
                "and the answer's request id are kept in a private dataset to improve the evaluation set. "
                "No IP address is stored. Ask for deletion by opening an issue with the request id."
            ),
        }

    def record(self, body: FeedbackIn, meta: dict[str, Any]) -> bool:
        """Append one row when storage is configured. Returns whether a row was stored."""
        if not self.enabled:
            return False
        row = {
            "date": datetime.now(UTC).date().isoformat(),
            "request_id": body.request_id,
            "rating": body.rating,
            "reason": body.reason,
            "status": meta.get("status"),
            "route": meta.get("route"),
            "decision": meta.get("decision"),
            "model_version": meta.get("model_version"),
            "release_id": meta.get("release_id"),
            "question": body.question if body.include_question and body.question else None,
        }
        lock = self.scheduler.lock if self.scheduler is not None else self.lock
        self.folder.mkdir(parents=True, exist_ok=True)
        with lock:
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        return True
