"""
validation/duplicate_check.py
Detects duplicate events using the MySQL warehouse.
A duplicate is defined as a record where city + event_timestamp +
temperature + humidity all match an already-stored clean record.
WHY THESE FOUR FIELDS:
    event_id is a fresh UUID per pipeline run — useless for deduplication.
    Content-based matching on city + timestamp + temperature + humidity
    catches the case where the pipeline restarts mid-run and processes
    the same API response a second time.
FAIL-OPEN DESIGN:
    If the DB query fails for any reason, returns False (not duplicate).
    We prefer loading a potential duplicate over losing a valid record.
    Duplicates are caught by the UNIQUE KEY on event_id at the MySQL level
    anyway — INSERT IGNORE in loader.py handles any that slip through.

"""

from app.constants import TABLE_CLEAN_EVENTS
from app.logger import get_logger
from app.utils import parse_iso_datetime

logger = get_logger(__name__)

def is_duplicate(event: dict) -> bool:
    from warehouse.db import get_cursor

    city     = event.get("city")
    ts       = event.get("event_timestamp")
    temp     = event.get("temperature")
    humidity = event.get("humidity")

    # If any key field is missing or null, skip the check —
    # null_critical_field rule will catch these upstream.
    if any(v is None for v in [city, ts, temp, humidity]):
        return False

    # Normalize timestamp to MySQL DATETIME format for comparison.
    try:
        dt           = parse_iso_datetime(str(ts))
        ts_normalized = dt.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return False

    # Use EXISTS with LIMIT 1 — we only care whether a match exists,
    # not how many matches there are.
    sql = f"""
        SELECT 1
        FROM {TABLE_CLEAN_EVENTS}
        WHERE city            = %s
          AND event_timestamp = %s
          AND temperature     = %s
          AND humidity        = %s
        LIMIT 1
    """

    try:
        with get_cursor() as cursor:
            cursor.execute(sql, (city, ts_normalized, temp, humidity))
            row = cursor.fetchone()

        if row is not None:
            logger.info(
                f"Duplicate detected — {city} @ {ts} "
                f"(temp={temp}, humidity={humidity})"
            )
            return True

        return False

    except Exception as e:
        logger.warning(
            f"Duplicate check failed for {city} @ {ts} — "
            f"treating as non-duplicate (fail-open). Error: {e}"
        )
        return False