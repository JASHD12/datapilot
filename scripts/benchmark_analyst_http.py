"""Measure real loopback HTTP calls on a fresh public server, with no external requests."""

from __future__ import annotations

import argparse
import json
import logging
import os
import platform
import resource
import socket
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("docs/benchmarks/analyst-http.json"))
    parser.add_argument("--models", type=Path, default=Path("artifacts"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as state, socket.socket() as sock:
        os.environ.update(
            DATAPILOT_RATE_LIMIT="600/minute",
            DATAPILOT_LOG_PREDICTIONS="0",
            DATAPILOT_RETRIEVAL_DIR=str(args.models),
            DATAPILOT_STATE_DIR=state,
        )
        sock.bind(("127.0.0.1", 0))
        url = "http://127.0.0.1:" + str(sock.getsockname()[1])
        started = time.perf_counter()
        import httpx
        import numpy as np
        import uvicorn

        from datapilot.analyst.api import EXAMPLES, create_public_app

        app = create_public_app()
        logging.getLogger("datapilot.serving").setLevel(logging.WARNING)
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            while not server.started:
                if not thread.is_alive() or time.perf_counter() - started > 60:
                    raise RuntimeError("Server did not start")
                time.sleep(0.01)
            with httpx.Client(base_url=url, timeout=30, trust_env=False) as client:
                assert client.get("/ready").json()["ready"]
                cold = time.perf_counter() - started
                version = client.get("/v1/analyst/version").json()
                assert version["retrieval"] == "rerank"
                # 20% each: queue, comparison, multi-tool, evidence and refusal.
                schedule = [0, 1, 8, 7, 4] * 20

                def request(i):
                    since = time.perf_counter()
                    error = None
                    try:
                        response = client.post("/v1/analyst/ask", json=EXAMPLES[i])
                        value = response.json()
                        if response.status_code != 200:
                            error = "http_" + str(response.status_code)
                        elif value["status"] != ("refused" if i == 4 else "answered"):
                            error = "unexpected_decision"
                        elif i == 4 and value["tools"]:
                            error = "unexpected_execution"
                        elif i != 4 and not value["citations"]:
                            error = "missing_citations"
                    except (httpx.HTTPError, ValueError, KeyError) as exc:
                        error = type(exc).__name__
                    return {"case": i, "elapsed_ms": round((time.perf_counter() - since) * 1000, 3), "error": error}

                warmup = [request(i) for i in schedule[:5]]
                runs = []
                for concurrency in (1, 2):
                    with ThreadPoolExecutor(max_workers=concurrency) as pool:
                        samples = list(pool.map(request, schedule))
                    errors = sum(r["error"] is not None for r in samples)
                    p50, p95 = [round(float(t), 3) for t in np.percentile([r["elapsed_ms"] for r in samples], [50, 95])]
                    runs.append(
                        {
                            "concurrency": concurrency,
                            "n": len(samples),
                            "errors": errors,
                            "p50_ms": p50,
                            "p95_ms": p95,
                            "passed": errors < 2 and p50 <= 5000 and p95 <= 15000,
                            "samples": samples,
                        }
                    )
        finally:
            server.should_exit = True
            thread.join(10)
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024**2 if sys.platform == "darwin" else 1024)
    report = {
        "scope": "Local Uvicorn over loopback HTTP, including client and server in one process. No hosted latency or network inference.",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "version": version,
        "system": platform.system(),
        "architecture": platform.machine(),
        "python": platform.python_version(),
        "ready_seconds": round(cold, 3),
        "cold_scope": "Fresh process imports, model initialization and readiness with already downloaded assets. Excludes remote build and wake time.",
        "peak_rss_mib": round(rss, 2),
        "warmup": warmup,
        "workload": [EXAMPLES[i]["question"] for i in schedule[:5]],
        "criteria": "Per 100 warm requests at each concurrency, p50 <= 5 s, p95 <= 15 s, errors < 2%, total peak RSS < 12 GiB.",
        "runs": runs,
        "passed": all(r["passed"] for r in runs) and rss < 12 * 1024,
    }
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    print("Ready", report["ready_seconds"], "seconds, peak", report["peak_rss_mib"], "MiB")
    for run in runs:
        print({k: v for k, v in run.items() if k != "samples"})
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
