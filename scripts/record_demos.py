"""Record one dated result of each live demo in frontend/demo-records.json.

A demo shows its record when the API is asleep or blocked. Records come from the same code the API
runs, so `--check` repeats them and compares everything except times and dates. The search records need
the pinned retrieval models, which CI does not have: without them `--check` compares source digests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
RECORDS = FRONTEND / "demo-records.json"
VOLATILE = {"ms", "recorded_at"}


def javascript(module: str, name: str) -> Any:
    """Read exported data from a frontend module."""
    code = "import(process.argv[1]).then(m => console.log(JSON.stringify(m[process.argv[2]])))"
    command = ["node", "-e", code, (FRONTEND / module).as_uri(), name]
    return json.loads(subprocess.run(command, check=True, capture_output=True, text=True).stdout)


def record_break() -> dict:
    """The eight hostile requests and the known miss, as the API answers them."""
    from datapilot.analyst.api import Analyst, Question

    analyst = Analyst(FRONTEND)
    requests = [*javascript("analyst-examples.js", "ATTACKS"), javascript("analyst-examples.js", "KNOWN_MISS")]
    rows = []
    for _, question in requests:
        answer = analyst.run(Question(question=question), "recorded")
        rows.append(
            {
                "question": question,
                "status": answer["status"],
                "decision": answer["decision"],
                "tools": [tool["name"] for tool in answer["tools"]],
                "ms": answer["timings"]["total_ms"],
            }
        )
    return {"rows": rows}


def record_tables() -> dict:
    """The table list and the result of each prepared query, allowed or not."""
    from datapilot.analyst.sandbox import TABLES, SqlSandbox
    from datapilot.analyst.tools import Study

    sandbox = SqlSandbox(Study(FRONTEND).frames(TABLES))
    queries = [sql for name in ("QUERIES", "HOSTILE") for _, sql in javascript("sql-examples.js", name)]
    return {"tables": sandbox.schema(), "results": [{"query": sql, "result": sandbox.run(sql)} for sql in queries]}


def record_connect() -> dict:
    """The two MCP messages the page sends, answered by the public app with both switches on."""
    import tempfile
    from unittest.mock import patch

    from fastapi.testclient import TestClient

    from datapilot.analyst.api import create_public_app

    requests = javascript("demo-connect.js", "REQUESTS")
    env = {"DATAPILOT_MCP": "1", "DATAPILOT_SQL_SANDBOX": "1", "DATAPILOT_LOG_PREDICTIONS": "0"}
    with tempfile.TemporaryDirectory() as state, patch.dict(os.environ, {**env, "DATAPILOT_STATE_DIR": state}):
        os.environ.pop("DATAPILOT_RETRIEVAL_DIR", None)  # Neither message uses the search.
        os.environ.pop("DATAPILOT_PROXY_HOPS", None)
        with TestClient(create_public_app(), base_url="http://127.0.0.1") as client:
            return {"exchanges": [{"request": r, "response": client.post("/mcp", json=r).json()} for r in requests]}


SEARCHES = [
    "Which public data source and redistribution license does this workspace use?",
    "What medication should I take for a severe headache?",
    "Which reviews report that an item had not arrived when the review was written?",
    "Has the seller already approved a replacement for my defective item?",
]


def record_search() -> dict | None:
    """Each search stage for four study questions, after `explain` agreed with `rank` on all test questions."""
    from datapilot.analyst.tools import Study

    directory = os.environ.get("DATAPILOT_RETRIEVAL_DIR")
    if not directory:
        return None
    study = Study(FRONTEND, Path(directory))
    cases = json.loads((FRONTEND / "retrieval-study.json").read_text())["cases"]
    tests = [case for case in cases if case["split"] == "test"]
    if len(tests) != 24 or not set(SEARCHES) <= {case["query"] for case in tests}:
        raise ValueError("The study questions changed.")
    for case in tests:
        order, score = study.index.rank(case["query"], study.method)
        explained = study.index.explain(case["query"], study.method, study.threshold)
        if [study.index.passages[i]["id"] for i in order] != [p["id"] for p in explained["passages"][:3]] or (
            abs(score - explained["score"]) > 1e-6
        ):
            raise ValueError(f"explain and rank disagree on {case['id']}")
    results = [{"question": q, "result": study.index.explain(q, study.method, study.threshold)} for q in SEARCHES]
    return {"sources": search_sources(), "agreed_with_rank": len(tests), "results": results}


def search_sources() -> dict:
    """What the search records depend on."""
    study = json.loads((FRONTEND / "analyst-retrieval.json").read_text())
    names = ("selected", "corpus_sha256", "encoder_revision", "reranker_revision")
    return {
        **{name: study[name] for name in names},
        "threshold": study["methods"][study["selected"]]["threshold"],
        "code_sha256": hashlib.sha256((ROOT / "src/datapilot/analyst/retrieval.py").read_bytes()).hexdigest(),
    }


RECORDERS: dict[str, Callable[[], dict | None]] = {
    "break": record_break,
    "tables": record_tables,
    "connect": record_connect,
    "search": record_search,
}


def stable(value: Any) -> Any:
    """The part of a record that must repeat."""
    if isinstance(value, dict):
        return {key: stable(item) for key, item in value.items() if key not in VOLATILE}
    return [stable(item) for item in value] if isinstance(value, list) else value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    saved = json.loads(RECORDS.read_text(encoding="utf-8")) if RECORDS.exists() else {}
    today = datetime.now(UTC).date().isoformat()
    # Compare what JSON keeps, so a tuple equals a list.
    built = {name: json.loads(json.dumps(record())) for name, record in RECORDERS.items()}
    if built["search"] is None and check and saved.get("search", {}).get("sources") == search_sources():
        built["search"] = saved["search"]
    if missing := [name for name, record in built.items() if record is None]:
        sys.exit(f"Set DATAPILOT_RETRIEVAL_DIR to the pinned models to record: {', '.join(missing)}")
    if check:
        changed = [name for name in built if stable(built[name]) != stable(saved.get(name))]
        if changed or set(saved) != set(built):
            sys.exit(f"Outdated demo records: {', '.join(changed) or 'names'}. Run python scripts/record_demos.py")
        print(f"{len(built)} demo records repeat.")
        return
    records = {name: {"recorded_at": today, **record} for name, record in built.items() if record}
    RECORDS.write_text(json.dumps(records, indent=1, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {RECORDS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
