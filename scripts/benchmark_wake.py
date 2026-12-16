"""Measure how long the Space takes to answer /ready after a restart. Owner-triggered only.

Each trial restarts the Space through the Hugging Face API, then polls the public
/ready every 2 s until it answers 200 with the expected release_id. This causes
brief downtime, so it runs only from workflow_dispatch.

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


def wait_ready(client: httpx.Client, release_id: str | None, started: float) -> float | None:
    while time.monotonic() - started < LIMIT:
        try:
            response = client.get("/ready")
            if response.status_code == 200 and (release_id is None or response.json().get("release_id") == release_id):
                return round(time.monotonic() - started, 1)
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
        api.restart_space(args.space)
        started = time.monotonic()
        time.sleep(5)  # Let the restart take effect before the first poll.
        seconds = wait_ready(client, release_id, started)
        trials.append({"seconds_to_ready": seconds})
        time.sleep(30)
    measured = [t["seconds_to_ready"] for t in trials if t["seconds_to_ready"] is not None]
    report = {
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "space_host": host,
        "release_id": release_id,
        "method": "restart via the Hugging Face API, then poll public /ready every 2 s for the same release_id",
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
