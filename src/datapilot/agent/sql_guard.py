"""Static validation of untrusted SQL before it can reach DuckDB.

Policy: exactly one read-only query (SELECT / WITH / UNION) built only from the
syntax and functions listed below; every table reference must resolve, in its own
scope, to an allow-listed table or to a CTE of the same query; a LIMIT is always
enforced. Anything not listed is rejected, so a new DuckDB function is closed until
someone opens it here. The executor adds independent runtime defences (no external
access, timeout, read-only data).
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.scope import traverse_scope

MAX_SQL_CHARS = 4_000
DEFAULT_LIMIT = 1_000
MAX_NODES = 400
MAX_DEPTH = 40


def _types(names: str) -> frozenset[type[exp.Expression]]:
    return frozenset(getattr(exp, name) for name in names.split())


# Nothing here can build long strings or lists, read files or settings, or generate rows.
_ALLOWED_NODES = (
    _types("""Select From Where Group Having Order Ordered Limit Offset Distinct With CTE Union Subquery Join Table
              TableAlias Alias Identifier Column Star Literal Null Boolean Paren Tuple DataType Cast TryCast Qualify
              Window WindowSpec Filter WithinGroup Interval Var""")
    | _types("And Or Not EQ NEQ GT GTE LT LTE Is In Between Like ILike Add Sub Mul Div Mod Neg Case If Exists")
    | _types("""Count CountIf Sum Avg Min Max Stddev StddevSamp StddevPop Variance VariancePop Quantile PercentileCont
                Median Corr CovarSamp CovarPop RowNumber Rank DenseRank PercentRank CumeDist Ntile Lag Lead FirstValue
                LastValue""")
    | _types("""Abs Round Floor Ceil Sqrt Ln Log Exp Pow Coalesce Nullif Greatest Least Sign Substring TimestampTrunc
                DateTrunc Extract Year Month""")
)
_ALLOWED_CASTS = frozenset(
    "TINYINT SMALLINT INT BIGINT FLOAT DOUBLE DECIMAL VARCHAR TEXT DATE TIMESTAMP BOOLEAN".split()
)
_TOO_COMPLEX = "The query is too large or nested too deeply."


class SqlRejected(ValueError):
    """The SQL violated the read-only analytics policy."""


@dataclass(frozen=True)
class GuardedQuery:
    sql: str
    tables: tuple[str, ...]
    limit: int


def guard_sql(
    sql: str,
    allowed_tables: Collection[str],
    max_rows: int = DEFAULT_LIMIT,
    *,
    max_tables: int | None = None,
    require_table: bool = False,
) -> GuardedQuery:
    """Return one bounded, regenerated query or raise ``SqlRejected`` with a plain reason.

    Callers that take SQL from a visitor or a model also set ``max_tables`` (counts every
    reference, so a self-join counts twice) and ``require_table``.
    """
    if not isinstance(sql, str) or not sql.strip():
        raise SqlRejected("Empty SQL.")
    if len(sql) > MAX_SQL_CHARS:
        raise SqlRejected(f"SQL exceeds {MAX_SQL_CHARS} characters.")
    if not 1 <= max_rows <= 10_000:
        raise ValueError("max_rows must be between 1 and 10,000.")
    allowed = {name.lower() for name in allowed_tables}
    try:
        tree = _parse(sql)
        references = _check_syntax(tree)
        if max_tables is not None and len(references) > max_tables:
            raise SqlRejected(f"At most {max_tables} table references are allowed.")
        tables = _resolve_tables(tree, references, allowed)
        if require_table and not tables:
            raise SqlRejected("The query must read one of the available tables.")
        limit = _row_limit(tree, max_rows)
        bounded = (
            tree.limit(limit, copy=True)
            if isinstance(tree, exp.Select)
            else exp.select("*").from_(tree.subquery("q")).limit(limit)
        )
        return GuardedQuery(sql=bounded.sql(dialect="duckdb"), tables=tuple(sorted(tables)), limit=limit)
    except SqlglotError as exc:
        # Since 30.41 sqlglot reports its own recursion limit as a parse error.
        if "recursion depth" in str(exc):
            raise SqlRejected(_TOO_COMPLEX) from exc
        raise SqlRejected(f"SQL could not be parsed: {str(exc).splitlines()[0][:160]}") from exc
    except RecursionError as exc:
        raise SqlRejected(_TOO_COMPLEX) from exc


def _parse(sql: str) -> exp.Select | exp.Union:
    statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    if len(statements) != 1:
        raise SqlRejected("Exactly one statement is allowed.")
    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SqlRejected("Only read-only SELECT queries are allowed.")
    return tree


def _check_syntax(tree: exp.Expression) -> list[exp.Table]:
    """Check every node against the allow-list; return the table references."""
    references = []
    for count, node in enumerate(tree.walk(), start=1):
        if count > MAX_NODES or node.depth > MAX_DEPTH:
            raise SqlRejected(_TOO_COMPLEX)
        if type(node) not in _ALLOWED_NODES:
            raise SqlRejected(f"{_label(node)} is not allowed.")
        if isinstance(node, exp.With) and node.args.get("recursive"):
            raise SqlRejected("Recursive queries are not allowed.")
        if isinstance(node, exp.DataType) and (node.this.name not in _ALLOWED_CASTS or node.args.get("nested")):
            raise SqlRejected("Only plain number, text, date and boolean types are allowed.")
        if isinstance(node, exp.Table):
            if not isinstance(node.this, exp.Identifier):
                raise SqlRejected("Table functions are not allowed.")
            if node.args.get("db") or node.args.get("catalog"):
                raise SqlRejected("Schema-qualified table names are not allowed.")
            references.append(node)
    return references


def _label(node: object) -> str:
    if isinstance(node, exp.Anonymous):
        return f"Function '{node.name[:40].lower()}'"
    if isinstance(node, exp.Func):
        return f"Function '{node.sql_name().lower()}'"
    return f"{type(node).__name__} syntax"


def _resolve_tables(tree: exp.Expression, references: list[exp.Table], allowed: set[str]) -> set[str]:
    """Names of the real tables read. A CTE hides a table only inside its own scope."""
    tables: set[str] = set()
    checked: set[int] = set()
    for scope in traverse_scope(tree):
        for table in scope.tables:
            checked.add(id(table))
            if table.name in scope.cte_sources:
                continue
            if table.name.lower() not in allowed:
                raise SqlRejected(f"Table '{table.name}' is not available. Allowed: {', '.join(sorted(allowed))}.")
            tables.add(table.name.lower())
    if any(id(table) not in checked for table in references):
        raise SqlRejected("A table reference could not be resolved.")
    return tables


def _row_limit(tree: exp.Expression, max_rows: int) -> int:
    existing = tree.args.get("limit")
    expression = existing.args.get("expression") if existing is not None else None
    if isinstance(expression, exp.Literal) and expression.is_int:
        return min(int(expression.name), max_rows)
    return max_rows
