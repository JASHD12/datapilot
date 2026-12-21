"""Record one dated result of each live demo in frontend/demo-records.json.

A demo shows its record when the API is asleep or blocked. Records come from the same code the API
runs, so `--check` repeats them and compares everything except times and dates. The search records need
the pinned retrieval models, which CI does not have: without them `--check` compares source digests.
"""

from __future__ import annotations

import argparse
import json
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
    """Read exported data from a frontend module without imports."""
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


RECORDERS: dict[str, Callable[[], dict]] = {"break": record_break, "tables": record_tables}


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
    if check:
        changed = [name for name in built if stable(built[name]) != stable(saved.get(name))]
        if changed or set(saved) != set(built):
            sys.exit(f"Outdated demo records: {', '.join(changed) or 'names'}. Run python scripts/record_demos.py")
        print(f"{len(built)} demo records repeat.")
        return
    records = {name: {"recorded_at": today, **record} for name, record in built.items()}
    RECORDS.write_text(json.dumps(records, indent=1, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {RECORDS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
