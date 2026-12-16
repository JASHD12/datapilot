"""Shared fixtures. Mart rows here are synthetic test values, not published results."""

import json
import shutil
from pathlib import Path

import pytest

from datapilot.analyst.marts import MART_FILE, content_digest

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = json.loads((ROOT / "frontend" / "olist-snapshot.json").read_text())["source"]["archive_sha256"]


def synthetic_marts() -> dict:
    states = [("SP", 400, 20), ("RJ", 150, 18), ("MG", 120, 9), ("other", 60, 7)]
    months = [("2018-01-01", 300, 15), ("2018-02-01", 280, 22), ("2018-03-01", 150, 17)]
    return {
        "late_by_customer_state_v1": {
            "description": "Synthetic test table: orders and late orders by customer state.",
            "columns": {
                "split": {"type": "string", "description": "all"},
                "customer_state": {"type": "string", "description": "State code or other"},
                "orders": {"type": "integer", "description": "Delivered orders"},
                "late_orders": {"type": "integer", "description": "Delivered after the promised date"},
            },
            "rows": [{"split": "all", "customer_state": s, "orders": n, "late_orders": late} for s, n, late in states],
        },
        "orders_by_month_v1": {
            "description": "Synthetic test table: orders by purchase month.",
            "columns": {
                "month": {"type": "date", "description": "First day of purchase month"},
                "orders": {"type": "integer", "description": "Delivered orders"},
                "late_orders": {"type": "integer", "description": "Delivered after the promised date"},
            },
            "rows": [{"month": m, "orders": n, "late_orders": late} for m, n, late in months],
        },
    }


def write_marts(frontend: Path, archive: str = ARCHIVE, tables: dict | None = None) -> dict:
    tables = tables or synthetic_marts()
    data = {
        "schema": 1,
        "version": "test",
        "built_at": "2026-01-01",
        "archive_sha256": archive,
        "min_cell": 20,
        "tables": tables,
        "content_sha256": content_digest(tables),
    }
    (frontend / MART_FILE).write_text(json.dumps(data))
    return data


@pytest.fixture
def mart_root(tmp_path, monkeypatch):
    """A copy of the repository's frontend with synthetic marts, used as DATAPILOT_ROOT."""
    root = tmp_path / "root"
    shutil.copytree(ROOT / "frontend", root / "frontend")
    write_marts(root / "frontend")
    monkeypatch.setenv("DATAPILOT_ROOT", str(root))
    monkeypatch.setenv("DATAPILOT_STATE_DIR", str(tmp_path / "state"))
    monkeypatch.setenv("DATAPILOT_LOG_PREDICTIONS", "0")
    monkeypatch.delenv("DATAPILOT_RETRIEVAL_DIR", raising=False)
    return root
