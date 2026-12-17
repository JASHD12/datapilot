"""One status probe: /ready, one fixed analyst question and, with --site, the site's version.

Rebuilds summary.json in the format frontend/status.js reads. Counts only probes
that ran; a gap in the schedule is a gap, not downtime. With --site, a probe also
fails when the static site and the API report different versions, because the
page then describes a release the API does not serve.

  python scripts/probe_status.py --url https://example.hf.space --site https://example.pages.dev \
      --history history.jsonl --summary summary.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

QUESTION = "What happens if we review 40 orders?"
KEEP_DAYS = 90
WINDOWS = {"30d": 30, "90d": 90}


def versions(client: httpx.Client, site: httpx.Client) -> dict:
    """The version each side reports: the site's site-config.json and the API's /v1/analyst/version."""
    api = client.get("/v1/analyst/version")
    api.raise_for_status()
    page = site.get("/site-config.json")
    page.raise_for_status()
    return {"api_version": api.json().get("version"), "site_version": page.json().get("version")}


def probe(client: httpx.Client, site: httpx.Client | None = None) -> dict:
    row: dict = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "ok": False}
    try:
        started = time.monotonic()
        ready = client.get("/ready")
        row["ready_ms"] = round(1000 * (time.monotonic() - started))
        if ready.status_code != 200:
            row["error"] = f"ready HTTP {ready.status_code}"
            return row
        row["release_id"] = ready.json().get("release_id")
        started = time.monotonic()
        ask = client.post("/v1/analyst/ask", json={"question": QUESTION})
        row["ask_ms"] = round(1000 * (time.monotonic() - started))
        if ask.status_code != 200:
            row["error"] = f"ask HTTP {ask.status_code}"
            return row
        body = ask.json()
        if body.get("status") != "answered" or not body.get("citations"):
            row["error"] = "unexpected answer"
            return row
        if site is not None:
            row.update(versions(client, site))
            if not row["api_version"] or row["api_version"] != row["site_version"]:
                row["error"] = "version mismatch"
                return row
        row["ok"] = True
    except (httpx.HTTPError, ValueError) as error:
        row["error"] = type(error).__name__
    return row


def p95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(0.95 * len(ordered)) - 1)]


def latest_versions(history: list[dict]) -> dict:
    """Site and API versions from the newest probe that compared them; empty if none did."""
    row = next((r for r in reversed(history) if "api_version" in r or "site_version" in r), None)
    if row is None:
        return {}
    return {
        "site_version": row.get("site_version"),
        "api_version": row.get("api_version"),
        "versions_match": bool(row.get("api_version")) and row.get("api_version") == row.get("site_version"),
    }


def summarize(history: list[dict], now: datetime) -> dict:
    windows = {}
    for name, days in WINDOWS.items():
        since = now - timedelta(days=days)
        rows = [r for r in history if datetime.fromisoformat(r["at"]) >= since]
        ok = [r for r in rows if r["ok"]]
        windows[name] = {
            "probes": len(rows),
            "ok": len(ok),
            "availability": round(len(ok) / len(rows), 5) if rows else None,
            "p95_ask_ms": p95([r["ask_ms"] for r in ok if "ask_ms" in r]),
        }
    failures = 0
    for row in reversed(history):
        if row["ok"]:
            break
        failures += 1
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "question": QUESTION,
        "windows": windows,
        "consecutive_failures": failures,
        "last_release_id": next((r["release_id"] for r in reversed(history) if r.get("release_id")), None),
        **latest_versions(history),
        "recent": [{k: r[k] for k in ("at", "ok", "ask_ms") if k in r} for r in history[-96:]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", required=True, help="API origin")
    parser.add_argument("--site", help="Static site origin; compares its version with the API's")
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    history = []
    if args.history.is_file():
        history = [json.loads(line) for line in args.history.read_text().splitlines() if line.strip()]
    headers = {"User-Agent": "datapilot-status"}
    with httpx.Client(base_url=args.url.rstrip("/"), timeout=120, headers=headers) as client:
        if args.site:
            with httpx.Client(base_url=args.site.rstrip("/"), timeout=30, headers=headers) as site:
                history.append(probe(client, site))
        else:
            history.append(probe(client))
    now = datetime.now(UTC)
    history = [r for r in history if datetime.fromisoformat(r["at"]) >= now - timedelta(days=KEEP_DAYS)]
    args.history.write_text("".join(json.dumps(r) + "\n" for r in history))
    summary = summarize(history, now)
    args.summary.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"ok": history[-1]["ok"], "consecutive_failures": summary["consecutive_failures"]}))
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a") as stream:
            stream.write(f"failures={summary['consecutive_failures']}\n")


if __name__ == "__main__":
    main()
