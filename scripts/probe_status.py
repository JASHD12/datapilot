"""One status probe: /ready, one fixed analyst question and, with --site, the site's version.

Rebuilds summary.json in the format frontend/status.js reads. Counts only probes
that ran; a gap in the schedule is a gap, not downtime, and each window reports its
longest gap. A probe is ok when the API answered: /ready and the fixed question.

With --site, the probe also records the version the static site serves and the API's.
A difference is its own fact (versions_match), shown on the status page and reported
in its own issue by the workflow; it does not make the probe fail. A version that
cannot be read is "unknown".

  python scripts/probe_status.py --url https://example.hf.space --site https://example.pages.dev \
      --history history.jsonl --summary summary.json
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

QUESTION = "What happens if we review 40 orders?"
KEEP_DAYS = 90
WINDOWS = {"24h": 1, "30d": 30, "90d": 90}
UNKNOWN = "unknown"
VERSION = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+-]{0,39}")


def read_version(client: httpx.Client, path: str) -> str:
    """The `version` field at `path`, or "unknown" when it cannot be read."""
    try:
        response = client.get(path)
        response.raise_for_status()
        version = response.json().get("version")
    except (httpx.HTTPError, ValueError, AttributeError):
        return UNKNOWN
    # Plain version strings only: the workflow writes them into its outputs and an issue title.
    return version if isinstance(version, str) and VERSION.fullmatch(version) else UNKNOWN


def versions(client: httpx.Client, site: httpx.Client) -> dict:
    """The version each side reports: the site's site-config.json and the API's /v1/analyst/version."""
    return {
        "api_version": read_version(client, "/v1/analyst/version"),
        "site_version": read_version(site, "/site-config.json"),
    }


def answered(row: dict) -> bool:
    """The API answered. Rows written before 2026-12-17's correction failed only on a version difference,
    which the script checked after the API had answered, so they count as answered."""
    return bool(row.get("ok")) or row.get("error") == "version mismatch"


def versions_match(row: dict) -> bool | None:
    api, site = row.get("api_version") or UNKNOWN, row.get("site_version") or UNKNOWN
    if UNKNOWN in (api, site):
        return None
    return api == site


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
        row["ok"] = True
    except (httpx.HTTPError, ValueError) as error:
        row["error"] = type(error).__name__
        return row
    if site is not None:
        row.update(versions(client, site))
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
        "site_version": row.get("site_version") or UNKNOWN,
        "api_version": row.get("api_version") or UNKNOWN,
        "versions_match": versions_match(row),
    }


def longest_gap_minutes(times: list[datetime], since: datetime, now: datetime) -> int | None:
    """Longest time without a probe in [since, now], counting the open gap after the last probe."""
    if not times:
        return None
    points = [since, *sorted(times), now]
    return round(max(max(0.0, (b - a).total_seconds()) for a, b in zip(points, points[1:])) / 60)


def summarize(history: list[dict], now: datetime) -> dict:
    windows = {}
    for name, days in WINDOWS.items():
        since = now - timedelta(days=days)
        rows = [r for r in history if datetime.fromisoformat(r["at"]) >= since]
        ok = [r for r in rows if answered(r)]
        # A window older than the first probe starts at the first probe, so the history's start is not a gap.
        start = max(since, min((datetime.fromisoformat(r["at"]) for r in history), default=since))
        windows[name] = {
            "probes": len(rows),
            "ok": len(ok),
            "availability": round(len(ok) / len(rows), 5) if rows else None,
            "p95_ask_ms": p95([r["ask_ms"] for r in ok if "ask_ms" in r]),
            "longest_gap_minutes": longest_gap_minutes([datetime.fromisoformat(r["at"]) for r in rows], start, now),
        }
    failures = 0
    for row in reversed(history):
        if answered(row):
            break
        failures += 1
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "question": QUESTION,
        "windows": windows,
        "consecutive_failures": failures,
        "last_release_id": next((r["release_id"] for r in reversed(history) if r.get("release_id")), None),
        **latest_versions(history),
        "recent": [
            {"at": r["at"], "ok": answered(r), **({"ask_ms": r["ask_ms"]} if "ask_ms" in r else {})}
            for r in history[-96:]
        ],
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
    latest = history[-1]
    match = versions_match(latest) if args.site else None
    print(
        json.dumps(
            {"ok": latest["ok"], "consecutive_failures": summary["consecutive_failures"], "versions_match": match}
        )
    )
    if output := os.environ.get("GITHUB_OUTPUT"):
        with open(output, "a") as stream:
            stream.write(f"failures={summary['consecutive_failures']}\n")
            stream.write(f"versions_match={'unknown' if match is None else str(match).lower()}\n")
            stream.write(f"site_version={latest.get('site_version', UNKNOWN)}\n")
            stream.write(f"api_version={latest.get('api_version', UNKNOWN)}\n")


if __name__ == "__main__":
    main()
