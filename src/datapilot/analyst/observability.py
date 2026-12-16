"""Request traces, the recent-request registry used by feedback, and an operations summary.

Traces hold stage names, durations, counts and decisions. They never hold question
text, client addresses or answers, so they can be shown to any visitor who has the
server-generated trace id.
"""

from __future__ import annotations

import math
import threading
import time
import uuid
from collections import OrderedDict
from datetime import UTC, datetime
from typing import Any

from prometheus_client import CollectorRegistry


class TraceStore:
    def __init__(self, capacity: int = 500):
        self.capacity = capacity
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def new_id() -> str:
        return uuid.uuid4().hex

    def add(self, trace_id: str, record: dict[str, Any]) -> None:
        with self._lock:
            self._items[trace_id] = record
            while len(self._items) > self.capacity:
                self._items.popitem(last=False)

    def get(self, trace_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._items.get(trace_id)


def trace_record(trace_id: str, response: dict[str, Any], total_ms: float, queue_ms: float) -> dict[str, Any]:
    spans = [{"name": "queue_wait", "ms": round(queue_ms, 3)}]
    spans += [{"name": name, "ms": ms} for name, ms in response.get("stage_ms", {}).items()]
    return {
        "trace_id": trace_id,
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "total_ms": total_ms,
        "status": response.get("status"),
        "route": response.get("route"),
        "decision": {k: v for k, v in (response.get("decision") or {}).items() if k in ("stage", "code")},
        "tools": [t.get("name") for t in response.get("tools", [])],
        "spans": spans,
    }


class RecentRequests:
    """Request ids this process answered, so feedback can only refer to real answers, once each."""

    def __init__(self, capacity: int = 10_000, ttl_seconds: float = 6 * 3600):
        self.capacity = capacity
        self.ttl = ttl_seconds
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def add(self, request_id: str, meta: dict[str, Any]) -> None:
        with self._lock:
            self._items[request_id] = {**meta, "at": time.monotonic(), "feedback": False}
            while len(self._items) > self.capacity:
                self._items.popitem(last=False)

    def claim(self, request_id: str) -> dict[str, Any] | None:
        """Return the request's metadata the first time feedback arrives for it, otherwise None."""
        with self._lock:
            item = self._items.get(request_id)
            if not item or item["feedback"] or time.monotonic() - item["at"] > self.ttl:
                return None
            item["feedback"] = True
            return {k: v for k, v in item.items() if k not in ("at", "feedback")}


def _samples(registry: CollectorRegistry, metric: str) -> list[tuple[str, dict[str, str], float]]:
    out = []
    for family in registry.collect():
        for sample in family.samples:
            if sample.name == metric:
                out.append((sample.name, dict(sample.labels), sample.value))
    return out


def counter_values(registry: CollectorRegistry, metric: str, label: str) -> dict[str, float]:
    values: dict[str, float] = {}
    for _, labels, value in _samples(registry, metric + "_total"):
        values[labels.get(label, "")] = values.get(labels.get(label, ""), 0) + value
    return values


def histogram_quantiles(
    registry: CollectorRegistry, metric: str, path: str, quantiles: tuple[float, ...] = (0.5, 0.95, 0.99)
) -> dict[str, Any]:
    """Upper-bound quantile estimates from cumulative buckets (the bucket edge that covers q)."""
    buckets = sorted(
        (float(labels["le"]), value)
        for _, labels, value in _samples(registry, metric + "_bucket")
        if labels.get("path") == path
    )
    total = buckets[-1][1] if buckets else 0
    result: dict[str, Any] = {"count": int(total)}
    for q in quantiles:
        edge = None
        for le, cumulative in buckets:
            if total and cumulative >= q * total:
                edge = le
                break
        key = f"p{int(q * 100)}_seconds_at_most"
        result[key] = None if edge is None or math.isinf(edge) else edge
    return result
