"""Run guarded SQL on an in-memory DuckDB holding only allow-listed frames."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

import duckdb
import pandas as pd

from ..data import records
from .sql_guard import GuardedQuery, SqlRejected, guard_sql


@dataclass(frozen=True)
class QueryResult:
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    elapsed_ms: float


class QueryRunner:
    """Read-only SQL over registered DataFrames (e.g. dbt marts exported to frames)."""

    def __init__(self, tables: dict[str, pd.DataFrame], timeout_s: float = 5.0, max_rows: int = 1_000):
        if not tables:
            raise ValueError("At least one table is required.")
        self.tables = {name.lower(): frame for name, frame in tables.items()}
        self.timeout_s = timeout_s
        self.max_rows = max_rows

    def schema(self) -> dict[str, list[dict[str, str]]]:
        return {name: [{"column": str(c), "type": str(t)} for c, t in frame.dtypes.items()]
                for name, frame in self.tables.items()}

    def run(self, sql: str) -> QueryResult:
        guarded: GuardedQuery = guard_sql(sql, self.tables.keys(), self.max_rows)
        connection = duckdb.connect(":memory:")
        try:
            for name in guarded.tables:
                connection.register(name, self.tables[name])
            connection.execute("SET enable_external_access=false")
            connection.execute("SET lock_configuration=true")
            timer = threading.Timer(self.timeout_s, connection.interrupt)
            timer.start()
            started = time.perf_counter()
            try:
                frame = connection.execute(guarded.sql).fetch_df()
            except duckdb.InterruptException as exc:
                raise SqlRejected(f"Query exceeded the {self.timeout_s:g}s time limit.") from exc
            except duckdb.Error as exc:
                raise SqlRejected(f"Query failed: {str(exc).splitlines()[0][:200]}") from exc
            finally:
                timer.cancel()
            elapsed = (time.perf_counter() - started) * 1000
        finally:
            connection.close()
        return QueryResult(sql=guarded.sql, columns=[str(c) for c in frame.columns], rows=records(frame),
                           row_count=len(frame), truncated=len(frame) >= guarded.limit,
                           elapsed_ms=round(elapsed, 2))
