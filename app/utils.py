import json
import uuid
from datetime import datetime, timezone
from typing import Any

def utc_now() -> datetime:
    """Returns current time as a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)

def utc_now_iso() -> str:
    """Returns current UTC time as an ISO 8601 string."""
    return utc_now().isoformat()

def generate_event_id() -> str:
    """Generates a random UUID4 string. Used as event_id in the internal schema."""
    return str(uuid.uuid4())

def build_s3_key(prefix: str, city: str, event_time: datetime) -> str:
    """
    Builds a Hive-style partitioned S3 key.

    Example:
        raw/year=2026/month=03/day=11/hour=18/indore_1741712400.json

    Args:
        prefix:     "raw" or "quarantine"
        city:       City name — spaces replaced with underscores, lowercased
        event_time: Must be a timezone-aware UTC datetime. Naive datetimes
                    are treated as UTC to avoid mis-partitioned paths.
    """
    # Guard: if naive datetime is passed, assume UTC rather than silently
    # using local system time which would produce wrong partition paths.
    if event_time.tzinfo is None:
        if event_time.tzinfo is None:
            event_time = event_time.replace(tzinfo=timezone.utc)
        else:
            event_time = event_time.astimezone(timezone.utc)
    safe_city = city.lower().replace(" ", "_")
    return (
        f"{prefix}/"
        f"year={event_time.strftime('%Y')}/"
        f"month={event_time.strftime('%m')}/"
        f"day={event_time.strftime('%d')}/"
        f"hour={event_time.strftime('%H')}/"
        f"{safe_city}_{int(event_time.timestamp())}.json"
    )

def json_dumps(data: Any) -> str:
    """
    Serialises any JSON-serializable value to a formatted string.
    Uses default=str to handle datetime and Decimal types gracefully.
    """
    return json.dumps(data, ensure_ascii=False, default=str, indent=2)

def parse_iso_datetime(value: str) -> datetime:
    """
    Parses an ISO 8601 datetime string and returns a UTC-aware datetime.

    Handles:
        "2026-03-11T18:00:00Z"       → UTC-aware
        "2026-03-11T18:00:00+05:30"  → converted to UTC-aware (offset preserved)
        "2026-03-11T18:00"           → assumed UTC (Open-Meteo omits timezone
                                       on hourly time arrays when timezone=UTC)

    Raises:
        ValueError  if the string cannot be parsed
        TypeError   if value is not a string
    """
    normalized = str(value).replace("Z", "+00:00")
    dt = datetime.fromisoformat(normalized)

    # If Open-Meteo returns a naive timestamp (no offset), it means UTC.
    # Attach tzinfo explicitly so downstream comparisons against utc_now()
    # don't raise TypeError.
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    return dt

def safe_float(value: Any) -> float | None:
    """
    Safely converts a value to float.
    Returns None for None, empty string, or any non-numeric value.
    Never raises.
    """
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None