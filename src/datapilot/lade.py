"""LaDe-P courier pickups: loading, hourly lists and point-in-time inputs (docs/EXPERIMENT_PROTOCOL_LADE.md).

Each clock hour ends at time t. A list holds one city's jobs accepted in that hour that are still
open at t and whose window has not ended. History inputs use only events strictly before t: an
acceptance or pickup at exactly t is not known yet, so such a job still counts as open.
A pickup's lateness is known only once the pickup happened.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

REVISION = "f1ddd8dd163028dd5a8ab7d7c83b198ebd2f2167"
YEAR = 2022  # The timestamps carry no year; the authors' code repository gives May to October 2022.
FILES = {
    "pickup_cq-00000-of-00001-a172031e5392f9d3.parquet": "2aaf370433a6b0f346980493c9f4d145d6feda642d492282eb0b50a0b39fc212",
    "pickup_hz-00000-of-00001-2641abebfe50648a.parquet": "89be9318ed7a7231cc66155df351e4d01c5c998f5c9b8eb372e691943b9cffdc",
    "pickup_jl-00000-of-00001-9b430a56a935f284.parquet": "043bdc91ff0c5906ac810e6097407226bc2c51da68bda6f40727f57aaf2737f9",
    "pickup_sh-00000-of-00001-79fabe8088e723a2.parquet": "b2e52986c9e3f9c9b62bf966cfa54db2034337922a9b6baa2aede12a663179a2",
    "pickup_yt-00000-of-00001-6d21a4dccd28ee03.parquet": "4c0263b4f33d5c21cc057842d96d18fb893d0bf79356e6cc784edf4c27b07a21",
}
SMOOTHING = 20.0


@dataclass(frozen=True)
class Input:
    name: str
    source: str  # "job" or "history"
    kind: str  # "numeric" or "categorical"
    description: str


REGISTRY: tuple[Input, ...] = (
    Input("minutes_left", "job", "numeric", "Minutes from the end of the hour until the window ends"),
    Input("window_minutes", "job", "numeric", "Length of the time window"),
    Input("minutes_to_start", "job", "numeric", "Minutes until the window starts; negative once it has started"),
    Input("hour", "job", "numeric", "Hour of the day at the end of the hour"),
    Input("weekday", "job", "categorical", "Day of the week"),
    Input("city", "job", "categorical", "City"),
    Input("area_type", "job", "categorical", "Publisher's type of the area"),
    Input("courier_open", "history", "numeric", "Jobs the courier has accepted and not picked up"),
    Input("courier_done", "history", "numeric", "Pickups the courier has finished"),
    Input("courier_done_3h", "history", "numeric", "Of those, in the last three hours"),
    Input("courier_late_share", "history", "numeric", "Smoothed late share of the courier's finished pickups"),
    Input("region_late_share", "history", "numeric", "Smoothed late share of finished pickups in the region"),
    Input("area_late_share", "history", "numeric", "Smoothed late share of finished pickups in the area"),
    Input("city_late_share_7d", "history", "numeric", "Late share of the city's pickups in the last seven days"),
)
NAMES = tuple(i.name for i in REGISTRY)
JOB_ONLY = tuple(i.name for i in REGISTRY if i.source == "job")
CATEGORICAL = tuple(i.name for i in REGISTRY if i.kind == "categorical")
JOB_COLUMNS = ("job_id", "city", "courier", "region", "area", "area_type", "accepted", "opens", "ends", "picked")


def load(folder: Path) -> tuple[pd.DataFrame, dict[str, int]]:
    """All usable jobs of the pinned files, and how many rows were dropped for which reason."""
    for name, expected in FILES.items():
        with (folder / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"{name} is not the pinned file.")
    con = duckdb.connect()
    con.read_parquet([str(folder / name) for name in FILES]).create_view("raw")

    def stamp(column: str) -> str:
        return f"try_strptime('{YEAR}-' || {column}, '%Y-%m-%d %H:%M:%S')"

    con.execute(
        f"""
        CREATE TABLE jobs AS
        SELECT order_id AS job_id, city, courier_id AS courier, region_id AS region, aoi_id AS area,
               CAST(aoi_type AS VARCHAR) AS area_type, {stamp("accept_time")} AS accepted,
               {stamp("time_window_start")} AS opens, {stamp("time_window_end")} AS ends,
               {stamp("pickup_time")} AS picked
        FROM raw
        """
    )
    missing = "accepted IS NULL OR opens IS NULL OR ends IS NULL OR picked IS NULL"
    counted = con.execute(
        f"""
        SELECT count(*), count(*) FILTER ({missing}), count(*) FILTER (ends < opens),
               count(*) FILTER (picked < accepted), count(*) - count(DISTINCT job_id)
        FROM jobs
        """
    ).fetchone()
    assert counted is not None
    counts = dict(zip(("rows", "missing_time", "window_ends_first", "picked_before_accepted", "repeated_ids"), counted))
    frame = con.execute(
        f"""
        SELECT * FROM jobs WHERE NOT ({missing}) AND ends >= opens AND picked >= accepted
        ORDER BY accepted, city, job_id
        """
    ).df()
    con.close()
    counts["usable"] = len(frame)
    return frame, counts


def build_lists(jobs: pd.DataFrame) -> pd.DataFrame:
    """One row per listed job: ids, list time ``t``, every registered input, ``picked`` and ``late`` (NaN if open)."""
    missing = set(JOB_COLUMNS).difference(jobs.columns)
    if missing:
        raise ValueError(f"Jobs are missing columns: {', '.join(sorted(missing))}.")
    con = duckdb.connect()
    con.register("source", jobs[list(JOB_COLUMNS)])
    con.execute(
        """
        CREATE TABLE jobs AS
        SELECT *, date_trunc('hour', accepted) + INTERVAL 1 HOUR AS t, 'all' AS everyone,
               CASE WHEN picked IS NULL THEN NULL ELSE CAST(picked > ends AS INTEGER) END AS late
        FROM source;
        CREATE TABLE listed AS
        SELECT * FROM jobs WHERE (picked IS NULL OR picked >= t) AND ends > t;
        """
    )

    def before(name: str, group: str, event: str, late: bool, shift: str = "") -> None:
        """Table ``name``: per group and list time, events strictly before t (minus ``shift``)."""
        total = "sum(late)" if late else "0"
        con.execute(
            f"""
            CREATE TABLE {name} AS
            WITH per_time AS (
                SELECT {group} AS g, {event} AS et, count(*) AS n, {total} AS bad
                FROM jobs WHERE {event} IS NOT NULL GROUP BY 1, 2
            ),
            running AS (
                SELECT g, et, sum(n) OVER w AS n, sum(bad) OVER w AS bad
                FROM per_time WINDOW w AS (PARTITION BY g ORDER BY et)
            ),
            wanted AS (SELECT DISTINCT {group} AS g, t FROM listed)
            SELECT q.g, q.t, coalesce(r.n, 0) AS n, coalesce(r.bad, 0) AS bad
            FROM wanted q ASOF LEFT JOIN running r ON q.g = r.g AND q.t{shift} > r.et
            """
        )

    before("c_accepted", "courier", "accepted", late=False)
    before("c_done", "courier", "picked", late=True)
    before("c_done_3h", "courier", "picked", late=False, shift=" - INTERVAL 3 HOUR")
    before("r_done", "region", "picked", late=True)
    before("a_done", "area", "picked", late=True)
    before("y_done", "city", "picked", late=True)
    before("y_done_7d", "city", "picked", late=True, shift=" - INTERVAL 7 DAY")
    before("e_done", "everyone", "picked", late=True)

    def smoothed(table: str) -> str:
        return f"({table}.bad + {SMOOTHING} * e_done.bad / nullif(e_done.n, 0)) / ({table}.n + {SMOOTHING})"

    out = con.execute(
        f"""
        SELECT l.job_id, l.t, l.accepted, l.picked, l.late,
               date_diff('minute', l.t, l.ends) AS minutes_left,
               date_diff('minute', l.opens, l.ends) AS window_minutes,
               date_diff('minute', l.t, l.opens) AS minutes_to_start,
               hour(l.t) AS hour, dayname(l.t) AS weekday, l.city, l.area_type,
               c_accepted.n - c_done.n AS courier_open, c_done.n AS courier_done,
               c_done.n - c_done_3h.n AS courier_done_3h,
               {smoothed("c_done")} AS courier_late_share,
               {smoothed("r_done")} AS region_late_share,
               {smoothed("a_done")} AS area_late_share,
               (y_done.bad - y_done_7d.bad) / nullif(y_done.n - y_done_7d.n, 0) AS city_late_share_7d
        FROM listed l
        JOIN c_accepted ON c_accepted.g = l.courier AND c_accepted.t = l.t
        JOIN c_done ON c_done.g = l.courier AND c_done.t = l.t
        JOIN c_done_3h ON c_done_3h.g = l.courier AND c_done_3h.t = l.t
        JOIN r_done ON r_done.g = l.region AND r_done.t = l.t
        JOIN a_done ON a_done.g = l.area AND a_done.t = l.t
        JOIN y_done ON y_done.g = l.city AND y_done.t = l.t
        JOIN y_done_7d ON y_done_7d.g = l.city AND y_done_7d.t = l.t
        JOIN e_done ON e_done.g = l.everyone AND e_done.t = l.t
        ORDER BY l.t, l.city, l.accepted, l.job_id
        """
    ).df()
    con.close()
    numeric = [i.name for i in REGISTRY if i.kind == "numeric"]
    out[[*numeric, "late"]] = out[[*numeric, "late"]].astype(float)
    return out[["job_id", "t", "accepted", "picked", "late", *NAMES]]


def truncate_at(jobs: pd.DataFrame, cutoff: pd.Timestamp) -> pd.DataFrame:
    """What was known at ``cutoff``: earlier acceptances, and pickups only if they happened before it."""
    known = jobs.loc[jobs["accepted"] < cutoff].copy()
    known.loc[~(known["picked"] < cutoff), "picked"] = pd.NaT
    return known.reset_index(drop=True)


def list_ids(lists: pd.DataFrame) -> np.ndarray:
    """A number per city and hour, increasing with time."""
    return lists.groupby(["t", "city"], sort=True, observed=True).ngroup().to_numpy()
