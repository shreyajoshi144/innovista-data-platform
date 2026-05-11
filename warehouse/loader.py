"""
warehouse/loader.py
Loads clean, validated weather events into MySQL clean_weather_events.

Only records that have passed ALL validation checks arrive here.
Uses INSERT IGNORE as a defensive final safeguard against duplicate event_id
inserts. Primary duplicate protection across reruns is handled earlier by the
content-based duplicate check in validation.
"""

from app.constants import TABLE_CLEAN_EVENTS
from app.logger import get_logger
from app.utils import parse_iso_datetime

logger = get_logger(__name__)

def _format_dt(value: str | None) -> str | None:
    """
    Converts an ISO 8601 string to MySQL DATETIME format (YYYY-MM-DD HH:MM:SS).
    Returns None if value is None or unparseable — the schema will reject None
    on NOT NULL fields, which is caught by the caller's exception handler.
    """
    if not value:
        return None
    try:
        return parse_iso_datetime(str(value)).strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return None

def load_clean_event(event: dict) -> dict:
    """
    Inserts one validated event into clean_weather_events.

    Returns:
        {"ok": bool, "action": "inserted" | "skipped" | "failed"}

        "inserted" — new row created
        "skipped"  — duplicate event_id, INSERT IGNORE silently skipped
        "failed"   — database error
    """
    from warehouse.db import get_cursor

    sql = f"""
        INSERT IGNORE INTO {TABLE_CLEAN_EVENTS}
            (event_id, source, city, latitude, longitude,
             event_timestamp, temperature, humidity, wind_speed,
             pressure, precipitation, ingestion_time)
        VALUES
            (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    """

    params = (
        event.get("event_id"),
        event.get("source"),
        event.get("city"),
        event.get("latitude"),
        event.get("longitude"),
        _format_dt(event.get("event_timestamp")),
        event.get("temperature"),
        event.get("humidity"),
        event.get("wind_speed"),
        event.get("pressure"),
        event.get("precipitation"),
        _format_dt(event.get("ingestion_time")),
    )

    try:
        with get_cursor() as cursor:
            cursor.execute(sql, params)
            rows_affected = cursor.rowcount   # 1 = inserted, 0 = skipped by IGNORE

        if rows_affected:
            logger.debug(
                f"Inserted — {event.get('city')} @ {event.get('event_timestamp')}"
            )
            return {"ok": True, "action": "inserted"}
        else:
            logger.debug(
                f"Skipped (duplicate) — event_id={event.get('event_id')}"
            )
            return {"ok": True, "action": "skipped"}

    except Exception as e:
        logger.error(
            f"Failed to load event for {event.get('city')} "
            f"@ {event.get('event_timestamp')}: {e}"
        )
        return {"ok": False, "action": "failed"}


def load_clean_batch(events: list[dict]) -> dict:
    """
    Loads a batch of validated events into clean_weather_events.
    Processes individually so one failure doesn't block others.

    Returns:
        {
            "total":    int,   # events attempted
            "inserted": int,   # new rows created
            "skipped":  int,   # duplicates silently ignored
            "failed":   int,   # database errors
        }
    """
    total    = len(events)
    inserted = 0
    skipped  = 0
    failed   = 0

    for event in events:
        result = load_clean_event(event)
        action = result.get("action", "failed")
        if action == "inserted":
            inserted += 1
        elif action == "skipped":
            skipped += 1
        else:
            failed += 1

    logger.info(
        f"Warehouse load — {inserted} inserted | "
        f"{skipped} skipped (duplicates) | "
        f"{failed} failed | total={total}"
    )

    return {
        "total":    total,
        "inserted": inserted,
        "skipped":  skipped,
        "failed":   failed,
    }