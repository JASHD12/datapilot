# 2. Model-written SQL only over aggregate marts

**Status:** accepted (v0.7); [ADR 5](0005-visitor-sql-over-published-tables.md) adds a separate route for visitor SQL (v0.9). **Context:** open questions need slices the six tools do not offer, but row-level data and arbitrary SQL would make the public API a data-exfiltration surface.

**Decision.** Build seven aggregate tables offline from the pinned archive, with every cell covering at least 20 orders (smaller cells merged into "other"), no identifiers, and a content hash checked at load. Model SQL runs only after `sql_guard` accepts it: one `SELECT`, allow-listed tables, bounded `LIMIT`, 2 s timeout, 200 rows, on a locked DuckDB connection.

**Consequences.** The worst a hostile prompt can extract is a published aggregate. Questions that need row-level detail are refused. The marts must be rebuilt (and re-pinned) whenever the archive or definitions change.
