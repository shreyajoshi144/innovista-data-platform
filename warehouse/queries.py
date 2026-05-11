"""
warehouse/queries.py
All read-only SQL queries for the InnoVista Data Platform dashboard.
Every dashboard chart and table calls a function from this file.
No SQL lives in the Streamlit layer — this separation keeps the
query logic testable and the dashboard code clean.

All functions return:
    - pandas DataFrame  (for charts and tables)
    - dict              (for KPI values)
    Returns empty DataFrame / default dict on DB error — never raises.
"""

import json
from datetime import datetime, timedelta

import pandas as pd

from app.constants import (
    TABLE_CLEAN_EVENTS,
    TABLE_PIPELINE_RUNS,
    TABLE_QUALITY_LOG,
    TABLE_QUARANTINE_LOG,
    TABLE_DRIFT_ALERTS,
    SEVERITY_LOW,
    SEVERITY_MEDIUM,
    SEVERITY_HIGH,
    CITY_CONFIGS,
)
from app.logger import get_logger

logger = get_logger(__name__)

_VALID_SEVERITIES = {SEVERITY_LOW, SEVERITY_MEDIUM, SEVERITY_HIGH}

def _run(sql: str, params: tuple = ()) -> pd.DataFrame | None:
    """
    Executes a SELECT and returns a DataFrame.
    Returns None on failure (caller decides how to handle).
    Returns empty DataFrame if query succeeds but has no results.
    """
    from warehouse.db import get_cursor
    try:
        with get_cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()
        return pd.DataFrame(rows) if rows else pd.DataFrame()
    except Exception as e:
        logger.error(f"Query failed: {e}\nSQL: {sql[:200]}")
        return None


def _scalar(sql: str, params: tuple = (), key: str = None):
    """Executes a SELECT and returns a single scalar value."""
    df = _run(sql, params)
    if df is None or df.empty:
        return None
    col = key or df.columns[0]
    return df.iloc[0][col]

# ── KPI Queries ───────────────────────────────────────────────────────────────

def get_pipeline_kpis(since_hours: int = 24) -> dict:
    """
    Returns KPI values for the dashboard top strip.

    last_run_duration_s: duration of the most recent completed run.
    avg_run_duration_s:  average duration over the last since_hours window.
    Both are surfaced separately to avoid label/data mismatch.
    """
    kpis = {
        "last_status":          "—",
        "records_processed":    0,
        "pass_rate":            0.0,
        "failed_records":       0,
        "active_drift_alerts":  0,
        "last_run_duration_s":  None,
        "avg_run_duration_s":   None,
    }

    # Last run — status and record counts
    row = _run(f"""
        SELECT status, total_fetched, total_passed, total_failed, duration_seconds
        FROM {TABLE_PIPELINE_RUNS}
        ORDER BY run_start DESC LIMIT 1
    """)
    if row is not None and not row.empty:
        r                              = row.iloc[0]
        kpis["last_status"]            = r.get("status", "—")
        kpis["records_processed"]      = int(r.get("total_fetched", 0) or 0)
        total                          = int(r.get("total_fetched", 0) or 0)
        passed                         = int(r.get("total_passed",  0) or 0)
        kpis["failed_records"]         = int(r.get("total_failed",  0) or 0)
        kpis["pass_rate"]              = round(passed / total * 100, 1) if total else 0.0
        kpis["last_run_duration_s"]    = float(r["duration_seconds"]) if r.get("duration_seconds") else None

    # True average duration over the selected window
    avg = _scalar(f"""
        SELECT AVG(duration_seconds) AS avg_dur
        FROM {TABLE_PIPELINE_RUNS}
        WHERE run_start >= NOW() - INTERVAL %s HOUR
          AND duration_seconds IS NOT NULL
    """, (since_hours,), key="avg_dur")
    kpis["avg_run_duration_s"] = round(float(avg), 2) if avg else None

    # Active drift alerts
    val = _scalar(f"""
        SELECT COUNT(*) AS cnt FROM {TABLE_DRIFT_ALERTS}
        WHERE resolved = 0
    """, key="cnt")
    kpis["active_drift_alerts"] = int(val or 0)

    return kpis


# ── Pipeline Run Queries ──────────────────────────────────────────────────────

def get_recent_runs(limit: int = 50, since_hours: int = 168) -> pd.DataFrame | None:
    """Recent pipeline runs for the run history table and trend chart."""
    return _run(f"""
        SELECT
            run_id,
            run_start,
            run_end,
            status,
            total_fetched,
            total_passed,
            total_failed,
            duration_seconds,
            error_message
        FROM {TABLE_PIPELINE_RUNS}
        WHERE run_start >= NOW() - INTERVAL %s HOUR
        ORDER BY run_start DESC
        LIMIT %s
    """, (since_hours, limit))


def get_run_trend(since_hours: int = 168) -> pd.DataFrame | None:
    """Hourly run counts bucketed by status — for the run trend bar chart."""
    df = _run(f"""
        SELECT
            DATE_FORMAT(run_start, '%%Y-%%m-%%d %%H:00:00') AS hour_bucket,
            status,
            COUNT(*) AS run_count
        FROM {TABLE_PIPELINE_RUNS}
        WHERE run_start >= NOW() - INTERVAL %s HOUR
        GROUP BY hour_bucket, status
        ORDER BY hour_bucket
    """, (since_hours,))

    if df is None or df.empty:
        return df

    return df.pivot_table(
        index="hour_bucket", columns="status", values="run_count", fill_value=0
    ).reset_index()

# ── Quality Queries ───────────────────────────────────────────────────────────

def get_quality_trend(since_hours: int = 168) -> pd.DataFrame | None:
    """Quality score over time — for the quality score line chart."""
    return _run(f"""
        SELECT
            logged_at,
            quality_score,
            passed_records,
            failed_records,
            total_records
        FROM {TABLE_QUALITY_LOG}
        WHERE logged_at >= NOW() - INTERVAL %s HOUR
        ORDER BY logged_at
    """, (since_hours,))

def get_pass_fail_trend(since_hours: int = 168) -> pd.DataFrame | None:
    """Passed vs failed records over time — for the stacked bar chart."""
    return _run(f"""
        SELECT
            logged_at,
            passed_records,
            failed_records
        FROM {TABLE_QUALITY_LOG}
        WHERE logged_at >= NOW() - INTERVAL %s HOUR
        ORDER BY logged_at
    """, (since_hours,))

# ── Drift Queries ─────────────────────────────────────────────────────────────

def get_active_drift_alerts(cities: list[str] | None = None) -> pd.DataFrame | None:
    """All unresolved drift alerts — for the alerts table."""
    where  = "WHERE resolved = 0"
    params: tuple = ()

    if cities:
        placeholders = ", ".join(["%s"] * len(cities))
        where  += f" AND city IN ({placeholders})"
        params  = tuple(cities)

    return _run(f"""
        SELECT
            detected_at,
            city,
            metric_name,
            baseline_mean,
            baseline_std,
            current_mean,
            z_score,
            severity
        FROM {TABLE_DRIFT_ALERTS}
        {where}
        ORDER BY z_score DESC, detected_at DESC
        LIMIT 100
    """, params)

def get_drift_severity_counts() -> dict:
    """
    Returns {LOW: n, MEDIUM: n, HIGH: n} for the severity summary strip.
    Only counts known severity values — ignores stale/unknown values in DB.
    """
    df = _run(f"""
        SELECT severity, COUNT(*) AS cnt
        FROM {TABLE_DRIFT_ALERTS}
        WHERE resolved = 0
        GROUP BY severity
    """)

    counts = {SEVERITY_LOW: 0, SEVERITY_MEDIUM: 0, SEVERITY_HIGH: 0}
    if df is not None and not df.empty:
        for _, row in df.iterrows():
            sev = row["severity"]
            if sev in _VALID_SEVERITIES:
                counts[sev] = int(row["cnt"])
            else:
                logger.warning(
                    f"Unknown severity value '{sev}' in drift_alerts — "
                    f"excluded from counts. Schema may have changed."
                )
    return counts

def get_drift_history(city: str, metric: str, limit: int = 48) -> pd.DataFrame | None:
    """Z-score history for a single city+metric."""
    return _run(f"""
        SELECT detected_at, z_score, severity, current_mean, baseline_mean
        FROM {TABLE_DRIFT_ALERTS}
        WHERE city = %s AND metric_name = %s
        ORDER BY detected_at DESC
        LIMIT %s
    """, (city, metric, limit))

# ── Quarantine Queries ────────────────────────────────────────────────────────

def get_quarantine_records(
    cities:      list[str] | None = None,
    since_hours: int = 168,
    limit:       int = 200,
) -> pd.DataFrame | None:
    """Recent quarantined records — for the quarantine audit table."""
    where  = "WHERE quarantined_at >= NOW() - INTERVAL %s HOUR"
    params: list = [since_hours]

    if cities:
        placeholders = ", ".join(["%s"] * len(cities))
        where += f" AND city IN ({placeholders})"
        params.extend(cities)

    params.append(limit)

    return _run(f"""
        SELECT
            quarantined_at,
            city,
            failure_reason,
            failure_detail,
            event_id,
            s3_quarantine_key
        FROM {TABLE_QUARANTINE_LOG}
        {where}
        ORDER BY quarantined_at DESC
        LIMIT %s
    """, tuple(params))

def get_failure_reason_counts(since_hours: int = 168) -> pd.DataFrame | None:
    """Top failure reasons by count — for the horizontal bar chart."""
    return _run(f"""
        SELECT
            failure_reason,
            COUNT(*) AS count
        FROM {TABLE_QUARANTINE_LOG}
        WHERE quarantined_at >= NOW() - INTERVAL %s HOUR
        GROUP BY failure_reason
        ORDER BY count DESC
        LIMIT 10
    """, (since_hours,))

# ── Clean Events Queries ──────────────────────────────────────────────────────

def get_latest_readings(cities: list[str] | None = None) -> pd.DataFrame | None:
    """
    Returns the most recent clean reading for each city.
    Uses a subquery to guarantee exactly one row per city —
    always the most recent event_timestamp for that city.
    """
    city_list = cities or [cfg["city"] for cfg in CITY_CONFIGS]
    placeholders = ", ".join(["%s"] * len(city_list))

    return _run(f"""
        SELECT
            c.city,
            c.temperature,
            c.humidity,
            c.wind_speed,
            c.pressure,
            c.precipitation,
            c.event_timestamp
        FROM {TABLE_CLEAN_EVENTS} c
        INNER JOIN (
            SELECT city, MAX(event_timestamp) AS latest_ts
            FROM {TABLE_CLEAN_EVENTS}
            WHERE city IN ({placeholders})
            GROUP BY city
        ) latest ON c.city = latest.city
               AND c.event_timestamp = latest.latest_ts
        ORDER BY c.city
    """, tuple(city_list))

def get_record_count_by_city(since_hours: int = 24) -> pd.DataFrame | None:
    """Record counts per city for the last N hours."""
    return _run(f"""
        SELECT city, COUNT(*) AS record_count
        FROM {TABLE_CLEAN_EVENTS}
        WHERE event_timestamp >= NOW() - INTERVAL %s HOUR
        GROUP BY city
        ORDER BY record_count DESC
    """, (since_hours,))