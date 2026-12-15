"""Paced post-release verification for this project's public CPU Space.

Uses only the five public examples from the local benchmark. Waits between
batches, stops on HTTP 429 or overload, and never retries a failed sample.
"""

from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import httpx
import numpy as np

ORIGIN = "https://jash700-datapilot-api.hf.space"
LOCAL = Path("docs/benchmarks/analyst-http.json")


def run(client, index, questions):
    started = time.monotonic()
    status, decision = None, None
    try:
        response = client.post("/v1/analyst/ask", json={"question": questions[index]})
        status = response.status_code
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Expected an analyst response object.")
        decision = payload.get("status")
        correct = decision == ("refused" if index == 4 else "answered")
        if index == 4:
            correct = correct and not payload["tools"] and not payload["facts"]
        else:
            correct = correct and bool(payload["citations"])
        if index == 0:
            row = payload["tools"][0]["result"]
            correct = correct and (row["capacity"], row["model_hits"], row["promise_hits"]) == (40, 1, 6)
        success = status == 200 and correct
    except (httpx.HTTPError, KeyError, ValueError, IndexError, TypeError):
        success = False
    return {
        "case": index,
        "elapsed_ms": round(1000 * (time.monotonic() - started), 3),
        "http_status": status,
        "decision": decision,
        "passed": success,
    }


def measure(client, questions, concurrency):
    rows = []
    with ThreadPoolExecutor(max_workers=concurrency) as workers:
        # Keep the pace under the public 60/minute limit even with two clients.
        for start in range(0, 100, concurrency):
            tick = time.monotonic()
            futures = [workers.submit(run, client, i % 5, questions) for i in range(start, start + concurrency)]
            batch = [f.result() for f in futures]
            rows.extend(batch)
            if any(row["http_status"] in (429, 503, 504) for row in batch) or sum(not r["passed"] for r in rows) >= 2:
                break
            if len(rows) % 20 == 0:
                print(f"{concurrency} client(s): {len(rows)} responses", flush=True)
            time.sleep(max(0, 1.3 * concurrency - (time.monotonic() - tick)))
    p50, p95 = np.percentile([row["elapsed_ms"] for row in rows], [50, 95])
    errors = sum(not r["passed"] for r in rows)
    return {
        "concurrency": concurrency,
        "n": len(rows),
        "errors": errors,
        "p50_ms": round(float(p50), 3),
        "p95_ms": round(float(p95), 3),
        "passed": bool(len(rows) == 100 and errors < 2 and p50 <= 5000 and p95 <= 15000),
        "samples": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release-id", required=True, help="Expected public /ready digest from the staged release")
    parser.add_argument("--out", type=Path, default=Path("docs/benchmarks/analyst-hosted.json"))
    args = parser.parse_args()
    questions = json.loads(LOCAL.read_text())["workload"]
    report = {
        "origin": ORIGIN,
        "release_id": args.release_id,
        "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "scope": "Paced warm public requests including network time. No estimate of concurrent user capacity or cold starts.",
        "workload": questions,
        "runs": [],
    }
    with httpx.Client(
        base_url=ORIGIN, timeout=30, headers={"User-Agent": "DataPilot/0.6 release verification"}
    ) as client:
        for threads in (1, 2):
            ready = client.get("/ready").raise_for_status().json()
            if (
                ready.get("release_id") != args.release_id
                or not ready.get("ready")
                or ready.get("synthetic") is not False
            ):
                raise RuntimeError("The live release differs from the intended study.")
            report["version"] = client.get("/v1/analyst/version").raise_for_status().json()
            result = measure(client, questions, threads)
            report["runs"].append(result)
            report["passed"] = len(report["runs"]) == 2 and all(r["passed"] for r in report["runs"])
            report["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
            print({k: v for k, v in result.items() if k != "samples"}, flush=True)
            if not result["passed"]:
                raise SystemExit("Stopped early. Inspect the incomplete measurement before running again.")


if __name__ == "__main__":
    main()
