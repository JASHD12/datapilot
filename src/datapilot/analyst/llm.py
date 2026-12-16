"""Minimal client for an OpenAI-compatible chat endpoint, used only to propose a typed action.

The model never writes the answer shown to the visitor. Its output is parsed as one
JSON action, validated, and either runs a fixed tool or passes the SQL guard.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx

# Written by scripts/evaluate_planner_hybrid.py --promote; shipped with the frontend files.
PROMOTION_FILE = "analyst-promotion.json"

Mode = Literal["off", "shadow", "on"]


@dataclass(frozen=True)
class LLMSettings:
    mode: Mode = "off"
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    provider: str = ""
    response_format: Literal["json_schema", "json_object", "none"] = "json_object"
    timeout_s: float = 8.0
    max_tokens: int = 200
    daily_cap: int = 500
    daily_cap_per_visitor: int = 30
    promotion_path: str = ""

    @classmethod
    def from_env(cls) -> LLMSettings:
        env = os.environ
        mode = env.get("DATAPILOT_LLM_MODE", "off")
        if mode not in ("off", "shadow", "on"):
            raise ValueError("DATAPILOT_LLM_MODE must be off, shadow or on.")
        response_format = env.get("DATAPILOT_LLM_RESPONSE_FORMAT", "json_object")
        if response_format not in ("json_schema", "json_object", "none"):
            raise ValueError("DATAPILOT_LLM_RESPONSE_FORMAT must be json_schema, json_object or none.")
        settings = cls(
            mode=mode,  # type: ignore[arg-type]
            base_url=env.get("DATAPILOT_LLM_BASE_URL", "").rstrip("/"),
            model=env.get("DATAPILOT_LLM_MODEL", ""),
            api_key=env.get("DATAPILOT_LLM_API_KEY", ""),
            provider=env.get("DATAPILOT_LLM_PROVIDER", ""),
            response_format=response_format,  # type: ignore[arg-type]
            daily_cap=int(env.get("DATAPILOT_LLM_DAILY_CAP", "500")),
            daily_cap_per_visitor=int(env.get("DATAPILOT_LLM_DAILY_CAP_PER_VISITOR", "30")),
            promotion_path=env.get("DATAPILOT_LLM_PROMOTION")
            or str(Path(env.get("DATAPILOT_ROOT", Path(__file__).resolve().parents[3])) / "frontend" / PROMOTION_FILE),
        )
        if settings.mode != "off" and not (settings.base_url.startswith("https://") and settings.model):
            raise ValueError("An LLM mode needs an https DATAPILOT_LLM_BASE_URL and DATAPILOT_LLM_MODEL.")
        return settings


class ProviderError(RuntimeError):
    """The provider failed, timed out or returned something that is not one JSON object."""


@dataclass
class Completion:
    content: str
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: float


class ChatClient:
    def __init__(self, settings: LLMSettings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        headers = {"Authorization": f"Bearer {settings.api_key}"} if settings.api_key else {}
        self.http = httpx.Client(
            base_url=settings.base_url, headers=headers, timeout=settings.timeout_s, transport=transport
        )

    def complete(self, system: str, user: str, schema: dict[str, Any] | None = None) -> Completion:
        body: dict[str, Any] = {
            "model": self.settings.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": self.settings.max_tokens,
        }
        if self.settings.response_format == "json_schema" and schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "datapilot_action", "schema": schema, "strict": True},
            }
        elif self.settings.response_format == "json_object":
            body["response_format"] = {"type": "json_object"}
        started = time.perf_counter()
        last: Exception | None = None
        for attempt in range(2):  # one retry, on transport errors and 5xx only
            try:
                response = self.http.post("/chat/completions", json=body)
                if response.status_code >= 500 and attempt == 0:
                    last = ProviderError(f"Provider returned {response.status_code}.")
                    continue
                if response.status_code != 200:
                    raise ProviderError(f"Provider returned {response.status_code}.")
                data = response.json()
                content = data["choices"][0]["message"]["content"]
                if not isinstance(content, str):
                    raise ProviderError("Provider returned no text content.")
                usage = data.get("usage") or {}
                return Completion(
                    content=content,
                    prompt_tokens=usage.get("prompt_tokens"),
                    completion_tokens=usage.get("completion_tokens"),
                    latency_ms=round((time.perf_counter() - started) * 1000, 3),
                )
            except httpx.HTTPError as exc:
                last = exc
                if attempt == 1:
                    break
            except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
                raise ProviderError("Provider response was not in the expected format.") from exc
        raise ProviderError("Provider request failed.") from last

    def close(self) -> None:
        self.http.close()
