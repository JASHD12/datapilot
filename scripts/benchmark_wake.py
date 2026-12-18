"""Measure how long the Space takes to answer /ready after a restart. Owner-triggered only.

Each trial reads the running process's start time from /v1/ops/summary, restarts
the Space through the Hugging Face API, then polls the public /ready every 2 s until
it answers 200 with the expected release_id from a process with a different start
time. The old process can keep answering for some seconds after the restart call
(run 50194996731 on 2026-12-18 recorded 5.1 s three times that way), so an answer
from it does not count. This causes brief downtime, so it runs only from
workflow_dispatch.

  HF_TOKEN=... python scripts/benchmark_wake.py --space owner/name --trials 3
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

OUT = Path(__file__).resolve().parents[1] / "docs" / "benchmarks" / "analyst-wake.json"
LIMIT = 900


def process_start(client: httpx.Client) -> str | None:
    """The answering process's start time, or None when it cannot be read."""
    try:
        response = client.get("/v1/ops/summary")
        if response.status_code == 200:
            started_at = response.json().get("started_at")
            return started_at if isinstance(started_at, str) and started_at else None
    except (httpx.HTTPError, ValueError):
        pass
    return None


def wait_ready(
    client: httpx.Client, release_id: str | None, started: float, previous_start: str
) -> tuple[float, str] | None:
    """Seconds until a new process (not `previous_start`) answers /ready, and its start time."""
    while time.monotonic() - started < LIMIT:
        try:
            response = client.get("/ready")
            if response.status_code == 200 and (release_id is None or response.json().get("release_id") == release_id):
                current = process_start(client)
                if current is not None and current != previous_start:
                    return round(time.monotonic() - started, 1), current
        except (httpx.HTTPError, ValueError):
            pass
        time.sleep(2)
    return None


def main() -> None:
    from huggingface_hub import HfApi

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--space", required=True)
    parser.add_argument("--trials", type=int, default=3)
    args = parser.parse_args()
    if not 1 <= args.trials <= 5:
        raise SystemExit("Use 1 to 5 trials.")
    api = HfApi(token=os.environ["HF_TOKEN"])
    host = api.space_info(args.space).host
    if not host or not host.startswith("https://"):
        raise SystemExit("The Space has no public host.")
    client = httpx.Client(base_url=host, timeout=30, headers={"User-Agent": "datapilot-wake-benchmark"})
    release_id = client.get("/ready").json().get("release_id")
    trials = []
    for _ in range(args.trials):
        previous_start = process_start(client)
        if previous_start is None:
            raise SystemExit("The running process's start time cannot be read from /v1/ops/summary.")
        api.restart_space(args.space)
        started = time.monotonic()
        time.sleep(5)  # Let the restart take effect before the first poll.
        result = wait_ready(client, release_id, started, previous_start)
        trials.append({
            "seconds_to_ready": result[0] if result else None,
            "previous_process_started_at": previous_start,
            "process_started_at": result[1] if result else None,
        })
        time.sleep(30)
    measured = [t["seconds_to_ready"] for t in trials if t["seconds_to_ready"] is not None]
    report = {
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "space_host": host,
        "release_id": release_id,
        "method": "restart via the Hugging Face API, then poll public /ready every 2 s until a process with a new "
        "start time (/v1/ops/summary) answers for the same release_id",
        "note": "A restart is close to, but not the same as, waking a Space that slept after inactivity.",
        "trials": trials,
        "median_seconds": statistics.median(measured) if measured else None,
        "max_seconds": max(measured) if measured else None,
        "timeouts": len(trials) - len(measured),
    }
    OUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
