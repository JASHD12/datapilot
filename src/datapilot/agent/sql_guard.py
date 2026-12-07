"""Static validation of untrusted SQL before it can reach DuckDB.

Policy: exactly one statement; it must be a read-only query (SELECT / WITH /
UNION); only allow-listed tables may be referenced; no table functions or
file/network/system functions; a LIMIT is always enforced. The executor adds
independent runtime defences (no external access, timeout, read-only data).
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

MAX_SQL_CHARS = 4_000
DEFAULT_LIMIT = 1_000

_FORBIDDEN_NODES: tuple[type[exp.Expression], ...] = (
    exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Alter, exp.Merge,
    exp.Command, exp.Copy, exp.Set, exp.Use, exp.Pragma, exp.Attach, exp.Detach, exp.Transaction,
    exp.Into,
)
_FORBIDDEN_FUNCTION_PREFIXES = ("read_", "write_", "pragma_", "duckdb_", "glob", "getenv", "current_setting",
                                "load", "install", "query", "sniff_", "parquet_", "json_", "iceberg", "delta_",
                                "http", "list_files", "which_secret", "repeat_row", "range", "generate_series",
                                "unnest")


class SqlRejected(ValueError):
    """The SQL violated the read-only analytics policy."""


@dataclass(frozen=True)
class GuardedQuery:
    sql: str
    tables: tuple[str, ...]
    limit: int


def guard_sql(sql: str, allowed_tables: Collection[str], max_rows: int = DEFAULT_LIMIT) -> GuardedQuery:
    if not isinstance(sql, str) or not sql.strip():
        raise SqlRejected("Empty SQL.")
    if len(sql) > MAX_SQL_CHARS:
        raise SqlRejected(f"SQL exceeds {MAX_SQL_CHARS} characters.")
    if not 1 <= max_rows <= 10_000:
        raise ValueError("max_rows must be between 1 and 10,000.")
    allowed = {name.lower() for name in allowed_tables}
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except SqlglotError as exc:
        raise SqlRejected(f"SQL could not be parsed: {str(exc).splitlines()[0][:160]}") from exc
    if len(statements) != 1:
        raise SqlRejected("Exactly one statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Subquery)) or isinstance(tree, exp.Command):
        raise SqlRejected("Only read-only SELECT queries are allowed.")
    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    tables: set[str] = set()
    for node in tree.walk():
        node = node[0] if isinstance(node, tuple) else node
        if isinstance(node, _FORBIDDEN_NODES):
            raise SqlRejected(f"{type(node).__name__} statements are not allowed.")
        if isinstance(node, exp.Table):
            if not isinstance(node.this, exp.Identifier):
                raise SqlRejected("Table functions are not allowed.")
            if node.args.get("db") or node.args.get("catalog"):
                raise SqlRejected("Schema-qualified table names are not allowed.")
            name = node.name.lower()
            if name not in cte_names:
                if name not in allowed:
                    raise SqlRejected(f"Table '{node.name}' is not available. Allowed: {', '.join(sorted(allowed))}.")
                tables.add(name)
        elif isinstance(node, exp.Func):
            name = (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()
            if name.startswith(_FORBIDDEN_FUNCTION_PREFIXES):
                raise SqlRejected(f"Function '{name}' is not allowed.")
        elif isinstance(node, exp.Placeholder):
            raise SqlRejected("Parameter placeholders are not allowed.")
    existing = tree.args.get("limit")
    limit = max_rows
    if existing is not None:
        expression = existing.args.get("expression")
        if isinstance(expression, exp.Literal) and expression.is_int:
            limit = min(int(expression.name), max_rows)
    tree = tree.limit(limit, copy=True) if isinstance(tree, exp.Select) else exp.select("*").from_(tree.subquery("q")).limit(limit)
    return GuardedQuery(sql=tree.sql(dialect="duckdb"), tables=tuple(sorted(tables)), limit=limit)
