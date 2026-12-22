"""Visitor-written SQL over the six published study tables.

The tables live in a database of their own, so a query that passes the guard can reach nothing else.
Everything in them already ships with the site as JSON.
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any

import duckdb
import pandas as pd

from ..agent.sql_guard import SqlRejected, guard_sql

MAX_CHARS = 1_500
MAX_ROWS = 200
MAX_COLUMNS = 30
TABLES = {
    "sample_v1": "400 holdout orders: whether each arrived late, and what was known at purchase.",
    "queue_v1": "The same 400 orders with their place in each of the three review lists.",
    "volume_v1": "Delivered orders per day.",
    "scores_v1": "Offline results of the delivery models.",
    "reviews_v1": "Reviews in each rating group.",
    "cohort_v1": "Order counts of the study, from the raw file to the test set.",
}


def _plain(value: Any) -> Any:
    return float(value) if isinstance(value, Decimal) else str(value)


class SqlSandbox:
    def __init__(self, frames: Mapping[str, pd.DataFrame], timeout: float = 1.0):
        if set(frames) != set(TABLES):
            raise ValueError("The sandbox holds exactly the published study tables.")
        self.timeout = timeout
        self.db = duckdb.connect(config={"threads": 1, "memory_limit": "64MB", "temp_directory": ""})
        for name, frame in frames.items():
            self.db.register("batch", frame)
            self.db.execute(f"CREATE TABLE {name} AS SELECT * FROM batch")
            self.db.unregister("batch")
        # In this order: DuckDB refuses the first two once the configuration is locked.
        self.db.execute("SET python_enable_replacements = false")
        self.db.execute("SET enable_external_access = false")
        self.db.execute("SET lock_configuration = true")
        # One query at a time, and never in a slot of the analyst.
        self.slot = threading.BoundedSemaphore(1)
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sandbox")
        self.waiting = 0

    def schema(self) -> list[dict]:
        tables = []
        for name, description in TABLES.items():
            described = self.db.cursor().execute(f"DESCRIBE {name}").fetchall()
            count = self.db.cursor().execute(f"SELECT count(*) FROM {name}").fetchall()[0][0]
            columns = [{"name": row[0], "type": row[1]} for row in described]
            tables.append({"name": name, "description": description, "rows": count, "columns": columns})
        return tables

    async def admit(self) -> bool:
        """Wait up to two seconds for the slot. More than four waiting requests are turned away."""
        if self.slot.acquire(blocking=False):
            return True
        if self.waiting >= 4:
            return False
        self.waiting += 1
        try:
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                await asyncio.sleep(0.02)
                if self.slot.acquire(blocking=False):
                    return True
            return False
        finally:
            self.waiting -= 1

    def run(self, sql: str) -> dict:
        """Check, run and describe one query. A refusal is a normal result."""
        started = time.perf_counter()
        stage = "guard"
        try:
            guarded = guard_sql(sql, TABLES, MAX_ROWS, max_tables=3, require_table=True)
            stage = "database"
            columns, rows = self._fetch(guarded.sql)
        except SqlRejected as exc:
            return {"status": "rejected", "stage": stage, "reason": str(exc), "ms": _elapsed(started)}
        from .tools import chart_spec

        return {
            "status": "ok",
            "sql": guarded.sql,
            "tables": list(guarded.tables),
            "columns": columns,
            "rows": rows,
            "row_limit": guarded.limit,
            "chart": chart_spec(columns, rows),
            "ms": _elapsed(started),
        }

    def _fetch(self, sql: str) -> tuple[list[str], list[dict]]:
        with self.db.cursor() as con:
            timer = threading.Timer(self.timeout, con.interrupt)
            timer.start()
            try:
                result = con.execute(sql)
                columns = _unique([column[0] for column in result.description])
                if len(columns) > MAX_COLUMNS:
                    raise SqlRejected(f"At most {MAX_COLUMNS} columns are allowed.")
                values = result.fetchall()
            except duckdb.InterruptException as exc:
                raise SqlRejected(f"The query was stopped after {self.timeout:g} s.") from exc
            except duckdb.OutOfMemoryException as exc:
                raise SqlRejected("The query needs more than the 64 MB it may use.") from exc
            except duckdb.Error as exc:
                raise SqlRejected("The query failed: " + str(exc).splitlines()[0][:200]) from exc
            finally:
                timer.cancel()
        rows = [dict(zip(columns, row, strict=True)) for row in values]
        try:
            return columns, json.loads(json.dumps(rows, default=_plain, allow_nan=False))
        except ValueError as exc:  # for example 1/0, which DuckDB returns as infinity
            raise SqlRejected("The result contains a value that is not a finite number.") from exc


def _elapsed(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 3)


def _unique(names: list[str]) -> list[str]:
    """Two columns may share a name in SQL, but not in a JSON row."""
    result: list[str] = []
    for name in names:
        candidate, number = name, 2
        while candidate in result:
            candidate, number = f"{name}_{number}", number + 1
        result.append(candidate)
    return result
