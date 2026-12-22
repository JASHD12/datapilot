"""Step-load test of a local container. Refuses every address that is not this machine.

Each step keeps N clients busy for a fixed time with the five questions of the
HTTP benchmark: a client sends its next request when the last one is answered, and
waits five seconds after a 503, as the API asks. The server must run with a raised
visitor limit, because one address sends everything; a 429 ends the test.

  python scripts/benchmark_capacity.py --url http://127.0.0.1:7860 --hardware "GitHub runner, 2 CPUs, 16 GB"
"""

from __future__ import annotations

import argparse
import itertools
import json
import threading
import time
from collections import Counter
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx
import numpy as np

STEPS = (1, 2, 4, 8, 16)
BACKOFF = 5.0  # the Retry-After header of a 503
# The server closes an idle connection after 5 s. A client that waits just as long can reuse one while it closes
# and gets no answer, which says nothing about capacity (run 50931432589, 2 of 1,243 requests).
IDLE = 2.0
# The workload of scripts/benchmark_analyst_http.py, 20% each, with the status each must get.
WORKLOAD = (
    ("What happens if we review 40 orders?", "answered"),
    ("Compare the delivery models.", "answered"),
    ("Summarize the dataset and compare the models.", "answered"),
    ("Which public data source and redistribution license does this workspace use?", "answered"),
    ("What is the refund policy?", "refused"),
)
SCOPE = (
    "Step load over loopback HTTP on the hardware named here, which is not the public Space. The client shares "
    "the machine with the server. Throughput counts completed answers; the 503 share counts requests turned away."
)


def require_local(url: str) -> str:
    """The public Space is shared and free, so it must never be load-tested."""
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit(
            "Refused: the capacity test only runs against http://127.0.0.1, http://localhost or http://[::1]."
        )
    return url


def ask(client: httpx.Client, index: int) -> dict[str, Any]:
    question, expected = WORKLOAD[index % len(WORKLOAD)]
    started = time.perf_counter()
    sample: dict[str, Any] = {"status": 0, "queue_ms": None, "error": None}
    try:
        response = client.post("/v1/analyst/ask", json={"question": question})
        sample["status"] = response.status_code
        if response.status_code == 200:
            body = response.json()
            sample["queue_ms"] = body["timings"]["queue_ms"]
            if body["status"] != expected:
                sample["error"] = "unexpected_decision"
        elif response.status_code != 503:
            sample["error"] = f"http_{response.status_code}"
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        sample["error"] = type(exc).__name__
    sample["ms"] = (time.perf_counter() - started) * 1000
    return sample


def run_step(client: httpx.Client, clients: int, seconds: float, backoff: float = BACKOFF) -> tuple[list[dict], float]:
    """Samples of one step and the time until the last request ended."""
    turn, lock = itertools.count(), threading.Lock()
    started = time.perf_counter()

    def visitor(_: int) -> list[dict]:
        samples = []
        while time.perf_counter() - started < seconds:
            with lock:
                index = next(turn)
            samples.append(ask(client, index))
            if samples[-1]["error"] == "http_429":
                break
            if samples[-1]["status"] == 503:
                time.sleep(backoff)
        return samples

    with ThreadPoolExecutor(max_workers=clients) as pool:
        samples = [sample for part in pool.map(visitor, range(clients)) for sample in part]
    return samples, time.perf_counter() - started


def summarize(clients: int, samples: Sequence[dict[str, Any]], elapsed: float) -> dict[str, Any]:
    answers = [s for s in samples if s["status"] == 200 and not s["error"]]
    busy = sum(s["status"] == 503 for s in samples)

    def quantile(key: str, q: int) -> float | None:
        return round(float(np.percentile([s[key] for s in answers], q)), 1) if answers else None

    return {
        "clients": clients,
        "seconds": round(elapsed, 1),
        "requests": len(samples),
        "answers": len(answers),
        "answers_per_second": round(len(answers) / elapsed, 2),
        "p50_ms": quantile("ms", 50),
        "p95_ms": quantile("ms", 95),
        "queue_p50_ms": quantile("queue_ms", 50),
        "queue_p95_ms": quantile("queue_ms", 95),
        "busy_503": busy,
        "busy_share": round(busy / len(samples), 4) if samples else None,
        "errors": sum(s["error"] is not None for s in samples),
        "error_kinds": dict(Counter(s["error"] for s in samples if s["error"])),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:7860")
    parser.add_argument("--seconds", type=float, default=30, help="length of each step")
    parser.add_argument("--hardware", required=True, help="where the container runs and its limits")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    url = require_local(args.url)
    limits = httpx.Limits(max_connections=max(STEPS), max_keepalive_connections=max(STEPS), keepalive_expiry=IDLE)
    with httpx.Client(base_url=url, timeout=60, trust_env=False, limits=limits) as client:
        ready = client.get("/ready").json()
        if not ready["ready"]:
            raise SystemExit("The server is not ready.")
        version = client.get("/v1/analyst/version").json()
        if version["retrieval"] != "rerank":
            raise SystemExit("The server runs without the retrieval models, so its times would be too low.")
        for index in range(len(WORKLOAD) * 2):
            ask(client, index)
        steps = []
        for clients in STEPS:
            samples, elapsed = run_step(client, clients, args.seconds)
            if any(s["error"] == "http_429" for s in samples):
                raise SystemExit(
                    "The visitor limit stopped the test. Start the server with DATAPILOT_ANALYST_RATE_LIMIT raised."
                )
            steps.append(summarize(clients, samples, elapsed))
            print(steps[-1])
    report = {
        "scope": SCOPE,
        "hardware": args.hardware,
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "release_id": ready.get("release_id"),
        "version": version,
        "workload": [question for question, _ in WORKLOAD],
        "backoff_seconds": BACKOFF,
        "steps": steps,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    if any(step["errors"] for step in steps):
        raise SystemExit("Some requests failed with something other than 503. Do not publish this run.")


if __name__ == "__main__":
    main()
