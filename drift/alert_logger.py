"""
drift/alert_logger.py
Persists drift alerts to MySQL drift_alerts table.
Design decisions:
  - Deduplication: before inserting a new alert, we check if an active
    (unresolved) alert already exists for this city+metric. If yes, we
    skip the insert. This prevents unbounded table growth for persistent
    drift events.
  - Auto-resolve: only iterates city+metric pairs that have active alerts
    in the DB — not all 80 configured pairs — avoiding unnecessary UPDATEs.
"""

from app.constants import TABLE_DRIFT_ALERTS, DRIFT_METRICS
from app.logger import get_logger
from app.utils import utc_now

logger = get_logger(__name__)

def _active_alert_exists(cursor, city: str, metric: str) -> bool:
    cursor.execute(
        f"SELECT COUNT(*) AS cnt FROM {TABLE_DRIFT_ALERTS} "
        f"WHERE city = %s AND metric_name = %s AND resolved = 0",
        (city, metric),
    )
    row = cursor.fetchone()
    return bool(row and int(row["cnt"]) > 0)

def log_drift_alert(alert: dict) -> bool:
    from warehouse.db import get_cursor

    try:
        with get_cursor() as cursor:
            if _active_alert_exists(cursor, alert["city"], alert["metric_name"]):
                logger.debug(
                    f"Active alert already exists for "
                    f"{alert['city']}/{alert['metric_name']} — skipping insert"
                )
                return True   # not an error — deduplication is working correctly

            sql = f"""
                INSERT INTO {TABLE_DRIFT_ALERTS}
                    (detected_at, city, metric_name,
                     baseline_mean, baseline_std, current_mean,
                     z_score, severity, resolved)
                VALUES
                    (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """
            cursor.execute(sql, (
                utc_now().strftime("%Y-%m-%d %H:%M:%S"),
                alert["city"],
                alert["metric_name"],
                alert["baseline_mean"],
                alert["baseline_std"],
                alert["current_mean"],
                alert["z_score"],
                alert["severity"],
                0,
            ))

        logger.info(
            f"Alert logged — {alert['city']}/{alert['metric_name']} | "
            f"severity={alert['severity']} | z={alert['z_score']}"
        )
        return True

    except Exception as e:
        logger.error(
            f"Failed to log drift alert for "
            f"{alert.get('city')}/{alert.get('metric_name')}: {e}"
        )
        return False

def log_drift_alerts(alerts: list[dict]) -> int:
    if not alerts:
        logger.info("No drift alerts to log")
        return 0

    saved = sum(1 for alert in alerts if log_drift_alert(alert))
    logger.info(f"Drift alerts processed — {saved}/{len(alerts)}")
    return saved

def resolve_alerts(city: str, metric: str) -> int:
    from warehouse.db import get_cursor

    sql = f"""
        UPDATE {TABLE_DRIFT_ALERTS}
        SET
            resolved    = 1,
            resolved_at = %s
        WHERE city        = %s
          AND metric_name = %s
          AND resolved    = 0
    """

    try:
        with get_cursor() as cursor:
            cursor.execute(
                sql,
                (
                    utc_now().strftime("%Y-%m-%d %H:%M:%S"),
                    city,
                    metric,
                ),
            )
            rows_updated = cursor.rowcount

        if rows_updated:
            logger.info(
                f"Resolved {rows_updated} alert(s) for {city}/{metric}"
            )

        return rows_updated

    except Exception as e:
        logger.error(
            f"Failed to resolve alerts for {city}/{metric}: {e}"
        )
        return 0

def resolve_if_no_drift(city: str, metric: str, alerts: list[dict]) -> None:

    still_drifting = any(
        a["city"] == city and a["metric_name"] == metric
        for a in alerts
    )
    if not still_drifting:
        resolved = resolve_alerts(city, metric)
        if resolved:
            logger.info(
                f"Auto-resolved {resolved} alert(s) — "
                f"{city}/{metric} drift normalised"
            )

def run_auto_resolve(all_alerts: list[dict]) -> None:

    from warehouse.db import get_cursor
    try:
        with get_cursor() as cursor:
            cursor.execute(
                f"SELECT DISTINCT city, metric_name FROM {TABLE_DRIFT_ALERTS} "
                f"WHERE resolved = 0"
            )
            active_pairs = [(row["city"], row["metric_name"]) for row in cursor.fetchall()]
    except Exception as e:
        logger.error(f"Failed to fetch active alert pairs for auto-resolve: {e}")
        return

    if not active_pairs:
        return   # nothing to resolve — skip all further queries

    for city, metric in active_pairs:
        if metric not in DRIFT_METRICS:
            # Guard against stale rows from an old DRIFT_METRICS config.
            logger.warning(
                f"Active alert for unknown metric '{metric}' in {city} — "
                f"not in current DRIFT_METRICS. Skipping auto-resolve."
            )
            continue
        resolve_if_no_drift(city, metric, all_alerts)