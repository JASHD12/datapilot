# 5. Visitor SQL over the published study tables

**Status:** accepted (v0.9). Changes [ADR 2](0002-aggregate-marts-and-guarded-sql.md) for one route; its rules for model-written SQL stay. **Context:** visitors want to check the headline comparison themselves. ADR 2 kept row-level data and arbitrary SQL away from the public API. The six study tables, among them the 400-order sample, already ship with the site as JSON and hold no identifiers.

**Decision.** `POST /v1/analyst/sql` accepts one `SELECT` from a visitor.

- **Data.** A separate in-memory DuckDB holds only `sample_v1`, `queue_v1`, `volume_v1`, `scores_v1`, `reviews_v1` and `cohort_v1`. The marts and the analyst's own database are not in it.
- **Guard.** The allow-list in `sql_guard.py`: at most 3 table references, 400 syntax nodes, 1,500 characters, 200 rows, 30 columns.
- **Database.** One thread, 64 MB, no temporary files, no external access, no reading of Python variables, locked configuration, and an interrupt after 1 second. It must hold on its own if the guard is wrong; `tests/test_sandbox.py` tests it without the guard.
- **Load.** One slot of its own, so a slow query never takes an analyst slot. 10 requests a minute for each visitor.
- **Switch.** `DATAPILOT_SQL_SANDBOX` is off in the code and on in the `Dockerfile`. A Space variable set to `0` turns it off without a release. The route then answers 404 and the page hides the demo.
- **Privacy.** The metric counts outcomes. Query text is not logged, stored or traced.

**Consequences.** The worst a query can read is already public. The guard and the database share a process with the API, so a fault in DuckDB itself could stop the service until it restarts; a separate process is the next step if that ever happens. A new table joins the sandbox only when its content is already public.
