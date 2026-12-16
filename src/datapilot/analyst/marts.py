"""Public aggregate marts that model-written SQL may query, after static validation.

``frontend/analyst-marts.json`` is built by ``scripts/build_marts.py`` from the
recorded Olist archive. It is accepted only when its content digest verifies
and it names the same archive as the pinned snapshot, so marts from another
data release can never be served next to the published study.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

MART_FILE = "analyst-marts.json"
MIN_CELL = 20
# Column types a mart may declare. Anything else is rejected before DuckDB sees it.
COLUMN_TYPES = {"string", "integer", "number", "date"}


def content_digest(tables: dict[str, Any]) -> str:
    canonical = json.dumps(tables, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass
class Marts:
    available: bool
    reason: str
    tables: dict[str, dict[str, Any]] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)

    @property
    def names(self) -> list[str]:
        return sorted(self.tables)

    def schema_card(self) -> dict[str, Any]:
        """Tables, columns and definitions: shown to visitors and given to the planner prompt."""
        return {
            "available": self.available,
            "reason": self.reason,
            "provenance": self.provenance,
            "tables": [
                {
                    "name": name,
                    "description": table["description"],
                    "rows": len(table["rows"]),
                    "columns": [{"name": col, **meta} for col, meta in table["columns"].items()],
                    "examples": table.get("examples", []),
                }
                for name, table in sorted(self.tables.items())
            ],
        }


def load_marts(frontend: Path, archive_sha256: str) -> Marts:
    path = frontend / MART_FILE
    if not path.is_file():
        return Marts(False, "No mart file is shipped with this release.")
    data = json.loads(path.read_text())
    if data.get("status") == "not_built":
        return Marts(False, "Aggregate tables have not been built from the recorded archive yet.")
    if data.get("schema") != 1 or not isinstance(data.get("tables"), dict) or not data["tables"]:
        raise ValueError("Invalid mart file.")
    if content_digest(data["tables"]) != data.get("content_sha256"):
        raise ValueError("Mart content digest mismatch.")
    if data.get("archive_sha256") != archive_sha256:
        return Marts(False, "Marts were built from a different data release than the published study.")
    for name, table in data["tables"].items():
        if not name.isidentifier() or not name.endswith("_v1") or name.lower() != name:
            raise ValueError(f"Invalid mart name: {name}")
        columns = table.get("columns", {})
        if not columns or any(meta.get("type") not in COLUMN_TYPES for meta in columns.values()):
            raise ValueError(f"Invalid columns in {name}.")
        if any(not col.isidentifier() for col in columns):
            raise ValueError(f"Invalid column name in {name}.")
        for row in table.get("rows", []):
            if set(row) != set(columns):
                raise ValueError(f"Row columns differ from the declared schema in {name}.")
            if "orders" in row and isinstance(row["orders"], int) and row["orders"] < MIN_CELL:
                raise ValueError(f"{name} contains a cell below the {MIN_CELL}-order minimum.")
    provenance = {k: data.get(k) for k in ("version", "built_at", "archive_sha256", "content_sha256", "min_cell")}
    return Marts(True, "Verified aggregate tables.", data["tables"], provenance)
