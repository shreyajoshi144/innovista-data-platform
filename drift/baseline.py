"""
drift/baseline.py
Fetches historical baseline statistics from MySQL for drift detection.
A baseline = mean and standard deviation of a metric over the last
BASELINE_WINDOW_DAYS days of clean data.
The current window = mean of the same metric over the last
CURRENT_WINDOW_HOURS hours.
Drift detection compares current mean vs baseline mean using Z-score.
"""
from app.constants import (
    TABLE_CLEAN_EVENTS,
    CITY_CONFIGS,
    DRIFT_METRICS,
    BASELINE_WINDOW_DAYS,
)
from app.logger import get_logger

logger = get_logger(__name__)

MIN_BASELINE_COUNT      = 10
MIN_BASELINE_COUNT_WARN = 30   # warn (but don't skip) if count is below this

def _validate_metric(metric: str) -> None:

    if metric not in DRIFT_METRICS:
        raise ValueError(
            f"Invalid metric '{metric}'. Must be one of: {DRIFT_METRICS}. "
            f"Column names cannot be parameterised and must be whitelisted."
        )

def get_baseline(city: str, metric: str) -> dict | None:
    _validate_metric(metric)

    from warehouse.db import get_cursor
    # metric is whitelisted above — safe to interpolate as column name.
    sql = f"""
        SELECT
            AVG({metric})    AS mean_val,
            STDDEV({metric}) AS std_val,
            COUNT(*)         AS data_count
        FROM {TABLE_CLEAN_EVENTS}
        WHERE city            = %s
          AND event_timestamp >= NOW() - INTERVAL %s DAY
          AND {metric}        IS NOT NULL
    """

    try:
        with get_cursor() as cursor:
            cursor.execute(sql, (city, BASELINE_WINDOW_DAYS))
            row = cursor.fetchone()

        count = int(row["data_count"]) if row and row["data_count"] else 0

        if count < MIN_BASELINE_COUNT:
            logger.debug(
                f"Insufficient baseline data for {city}/{metric} — "
                f"count={count} (need at least {MIN_BASELINE_COUNT}). "
                f"Z-score drift detection skipped for this pair."
            )
            return None

        if count < MIN_BASELINE_COUNT_WARN:
            logger.warning(
                f"Low baseline count for {city}/{metric} — "
                f"count={count} (recommend ≥ {MIN_BASELINE_COUNT_WARN} for reliable z-score). "
                f"Drift alerts may be unreliable until more data accumulates."
            )

        mean = float(row["mean_val"])
        std  = row["std_val"]

        if std is None or float(std) == 0.0:
            # std == 0 means all historical values are identical.
            # Z-score is not computable (division by zero).
            # Return None here rather than passing a zero-std baseline
            # that silently produces no alert two steps downstream.
            logger.debug(
                f"Baseline std is 0 for {city}/{metric} — "
                f"all {count} historical values are identical. "
                f"Z-score not computable — skipping."
            )
            return None

        logger.debug(
            f"Baseline {city}/{metric} — "
            f"mean={mean:.4f}, std={float(std):.4f}, count={count}"
        )

        return {
            "city":   city,
            "metric": metric,
            "mean":   mean,
            "std":    float(std),
            "count":  count,
        }

    except Exception as e:
        logger.error(f"Failed to fetch baseline for {city}/{metric}: {e}")
        return None

def get_current_window(city: str, metric: str, hours: int) -> dict | None:

    _validate_metric(metric)

    from warehouse.db import get_cursor

    sql = f"""
        SELECT
            AVG({metric}) AS mean_val,
            COUNT(*)      AS data_count
        FROM {TABLE_CLEAN_EVENTS}
        WHERE city            = %s
          AND event_timestamp >= NOW() - INTERVAL %s HOUR
          AND {metric}        IS NOT NULL
    """

    try:
        with get_cursor() as cursor:
            cursor.execute(sql, (city, hours))
            row = cursor.fetchone()

        count = int(row["data_count"]) if row and row["data_count"] else 0

        if count < 1:
            logger.debug(
                f"No current window data for {city}/{metric} "
                f"in last {hours} hour(s)"
            )
            return None

        return {
            "city":   city,
            "metric": metric,
            "mean":   float(row["mean_val"]),
            "count":  count,
        }

    except Exception as e:
        logger.error(f"Failed to fetch current window for {city}/{metric}: {e}")
        return None