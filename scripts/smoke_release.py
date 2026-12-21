"""Smoke-test the exact Space release with public, deterministic requests only."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def answers(fetch, path) -> bool:
    try:
        fetch(path, {"sql": "SELECT 1"})
    except HTTPError as error:
        return error.code not in (404, 405)  # 405 comes from the static files behind the routes.
    return True


def check_release(fetch, manifest: dict) -> dict:
    """Accept only a ready Olist service with the expected release, answer and refusal."""
    ready = fetch("/ready")
    if (
        ready.get("ready") is not True
        or ready.get("analyst_ready") is not True
        or ready.get("synthetic") is not False
        or ready.get("release_id") != manifest["release_id"]
    ):
        raise ValueError("The expected Olist and analyst release is not ready.")
    version = fetch("/v1/analyst/version")
    if (
        version.get("version") != manifest["version"]
        or version.get("model_version") != manifest["planner"]
        or version.get("retrieval") != manifest["retrieval"]
    ):
        raise ValueError("Unexpected application, planner or retrieval version.")
    models = fetch("/v1/models")
    if models.get("synthetic") is not False or models.get("bundle_version") != ready.get("bundle_version"):
        raise ValueError("Readiness and reference model metadata disagree.")
    prediction = fetch(
        "/v1/predict/late-delivery",
        {
            "order_value": 59.99,
            "freight_value": 7.39,
            "promised_days": 24.237465277777776,
            "items_count": 1,
        },
    )
    if (
        prediction["model"]["bundle_version"] != models["bundle_version"]
        or not abs(prediction["late_probability"] - 0.44949980603152817) < 1e-9
    ):
        raise ValueError("The deployed API failed its reference prediction.")
    for question, expected in (
        ("What happens if we review 40 orders?", "answered"),
        ("What is the refund policy?", "refused"),
    ):
        result = fetch("/v1/analyst/ask", {"question": question})
        if result.get("status") != expected:
            raise ValueError(f"The live analyst did not return the expected {expected} status.")
        if expected == "answered":
            facts = {fact["label"]: fact["value"] for fact in result.get("facts", [])}
            if (facts.get("Reviewed"), facts.get("Logistic"), facts.get("Shortest promise")) != (
                40,
                1,
                6,
            ) or not result.get("citations"):
                raise ValueError("The live queue result or its evidence is invalid.")
        elif result.get("tools") or result.get("facts"):
            raise ValueError("A refused question unexpectedly executed a tool or returned facts.")
    search = fetch(
        "/v1/analyst/ask", {"question": "Which public data source and redistribution license does this workspace use?"}
    )
    tools = search.get("tools", [])
    if (
        search.get("status") != "answered"
        or not search.get("citations")
        or not tools
        or tools[0].get("name") != "search_evidence"
        or tools[0].get("arguments", {}).get("method") != manifest["retrieval"]
    ):
        raise ValueError("The live evidence search did not return a citation using the expected retriever.")
    # A manifest without the module belongs to a release from before the sandbox, for example in a rollback.
    if "src/datapilot/analyst/sandbox.py" in manifest.get("files", {}) and version["sql_sandbox"]:
        good = fetch("/v1/analyst/sql", {"sql": "SELECT sum(late) AS late FROM sample_v1"})
        bad = fetch("/v1/analyst/sql", {"sql": "SELECT * FROM read_csv('/etc/passwd')"})
        if good.get("rows") != [{"late": 11}] or bad.get("status") != "rejected":
            raise ValueError("The SQL sandbox did not run a valid query or refuse an invalid one.")
    if "src/datapilot/analyst/mcp_server.py" in manifest.get("files", {}) and version["mcp"]:
        listed = fetch("/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = {tool["name"] for tool in listed.get("result", {}).get("tools", [])}
        if not {"simulate_review_queue", "score_order"} <= names or ("query_tables" in names) != version["sql_sandbox"]:
            raise ValueError("The MCP endpoint did not list its tools.")
    for switch, path in (("sql_sandbox", "/v1/analyst/sql"), ("mcp", "/mcp")):
        if version.get(switch) is False and answers(fetch, path):
            raise ValueError(f"{path} answers although its switch is off.")
    if not fetch("/v1/evaluations/latest").get("results"):
        raise ValueError("The public evaluation is missing.")
    return {
        "release_id": ready["release_id"],
        "version": version["version"],
        "model_version": version["model_version"],
        "smoke": "passed",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="Space origin or local container")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument(
        "--wait", type=float, default=0, help="Seconds to wait for the expected release to become ready"
    )
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    if manifest.get("target") != "space":
        parser.error("Use a Space release manifest.")

    def fetch(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        # MCP answers 406 unless the client accepts both types.
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        req = Request(args.url.rstrip("/") + path, data=data, headers=headers)
        with urlopen(req, timeout=30) as response:
            return json.load(response)

    deadline = time.monotonic() + args.wait
    while True:
        try:
            result = check_release(fetch, manifest)
            if args.url.startswith("http://127.0.0.1"):  # A public host may change the encoding on the way.
                script = Request(args.url.rstrip("/") + "/app.js", headers={"Accept-Encoding": "gzip"})
                with urlopen(script, timeout=30) as response:
                    if response.headers.get("Content-Encoding") != "gzip":
                        raise ValueError("Scripts are not compressed.")
            print(json.dumps(result))
            return
        except (URLError, OSError, ValueError, KeyError) as error:
            if time.monotonic() >= deadline:
                raise SystemExit(f"Release check failed: {error}") from error
            # Show each try: a later one can fail for another reason, such as the rate limit.
            print(f"Not yet: {error}", file=sys.stderr)
            time.sleep(min(10, max(0, deadline - time.monotonic())))


if __name__ == "__main__":
    main()
