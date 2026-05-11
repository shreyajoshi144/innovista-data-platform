"""
validation/rules.py
Individual, reusable rule functions for data quality checks.
Each function takes one event dict and returns a list of
(reason_code, detail_string) tuples for every failure found.
An empty list means the record passed that check.

WHY THIS DESIGN:
    Every rule is a standalone function — testable in isolation.
    validator.py calls them in order and collects all failures.
    If you need a new rule later, you add one function here
    and one line in validator.py. Nothing else changes.

REASON CODES (match the final spec exactly):
    missing_required_field
    null_critical_field
    invalid_type
    invalid_range_temperature
    invalid_range_humidity
    invalid_range_wind_speed
    invalid_range_pressure
    invalid_range_precipitation
    bad_timestamp
    future_timestamp
    stale_timestamp
"""

from datetime import datetime, timezone
from typing import Any

from app.constants import (
    REQUIRED_FIELDS,
    NUMERIC_FIELDS,
    FIELD_RANGES,
    MAX_FUTURE_TIMESTAMP_MINUTES,
    MAX_STALE_TIMESTAMP_HOURS,
)
from app.logger import get_logger
from app.utils import parse_iso_datetime

logger = get_logger(__name__)

# Type alias — every rule returns a list of these
Failure = tuple[str, str]

# ── Rule 1: Required Fields ───────────────────────────────────────────────────

def check_required_fields(event: dict) -> list[Failure]:
    """
    Checks that every field in REQUIRED_FIELDS is present in the event.
    A field is considered missing if the key does not exist at all.
    Null values are caught by check_null_fields().
    """
    failures: list[Failure] = []

    for field in REQUIRED_FIELDS:
        if field not in event:
            failures.append((
                "missing_required_field",
                f"Required field '{field}' is absent from event"
            ))

    return failures

# ── Rule 2: Null Check ────────────────────────────────────────────────────────

def check_null_fields(event: dict) -> list[Failure]:
    """
    Checks that no required field has a None value.
    Catches cases where the field key exists but normalization
    couldn't extract a value (e.g. API returned null for temperature).
    """
    failures: list[Failure] = []

    for field in REQUIRED_FIELDS:
        if field in event and event[field] is None:
            failures.append((
                "null_critical_field",
                f"Required field '{field}' is present but null"
            ))

    return failures

# ── Rule 3: Numeric Type Check ────────────────────────────────────────────────

def check_numeric_types(event: dict) -> list[Failure]:
    """
    Checks that all numeric fields contain numeric values (int or float).
    Catches cases where a field like temperature comes through as a string.
    """
    failures: list[Failure] = []

    for field in NUMERIC_FIELDS:
        value: Any = event.get(field)

        if value is None:
            continue  # null already caught by check_null_fields

        if not isinstance(value, (int, float)):
            failures.append((
                "invalid_type",
                f"Field '{field}' expected numeric, got {type(value).__name__}: {value!r}"
            ))

    return failures

# ── Rule 4: Range Checks ──────────────────────────────────────────────────────
def check_field_ranges(event: dict) -> list[Failure]:
    """
    Checks that numeric weather fields are within physically possible ranges.
    Values outside FIELD_RANGES are impossible in reality and indicate
    sensor malfunction, API bugs, or data corruption.

    Each field gets its own reason code so dashboard can show which
    fields are failing most often.
    """
    failures: list[Failure] = []

    for field, (min_val, max_val) in FIELD_RANGES.items():
        value = event.get(field)

        if value is None:
            continue  # null already caught above

        if not isinstance(value, (int, float)):
            continue  # type already caught above

        if not (min_val <= value <= max_val):
            failures.append((
                f"invalid_range_{field}",
                f"Field '{field}' value {value} is outside valid range [{min_val}, {max_val}]"
            ))

    return failures


# ── Rule 5: Timestamp Parseability ────────────────────────────────────────────

def check_timestamp_parseable(event: dict) -> list[Failure]:
    """
    Checks that event_timestamp is a valid, parseable ISO 8601 datetime string.
    If it can't be parsed, all timestamp-based checks downstream will break.
    """
    ts = event.get("event_timestamp")

    if ts is None:
        return []  # null caught by check_null_fields

    try:
        parse_iso_datetime(str(ts))
        return []
    except (ValueError, TypeError, AttributeError):
        return [(
            "bad_timestamp",
            f"event_timestamp '{ts}' is not a valid ISO 8601 datetime"
        )]


# ── Rule 6: Timestamp Freshness & Sanity ──────────────────────────────────────

def check_timestamp_freshness(event: dict) -> list[Failure]:
    """
    Checks that event_timestamp is:
        1. Not too far in the future
        2. Not too old / stale

    IMPORTANT:
    This pipeline uses forecast-style hourly weather API data, so a timestamp
    somewhat ahead of "now" is valid and expected. We therefore allow a wider
    future window (configured in constants) to avoid falsely quarantining
    normal API records.

    Thresholds from constants:
        MAX_FUTURE_TIMESTAMP_MINUTES = allowed future window
        MAX_STALE_TIMESTAMP_HOURS    = max staleness
    """
    ts = event.get("event_timestamp")

    if ts is None:
        return []

    try:
        event_dt = parse_iso_datetime(str(ts))
    except (ValueError, TypeError):
        return []  # parse failure already caught above

    now = datetime.now(timezone.utc)
    delta_secs = (now - event_dt).total_seconds()

    # Future check: event_timestamp is too far ahead of now
    future_limit = MAX_FUTURE_TIMESTAMP_MINUTES * 60
    if delta_secs < -future_limit:
        return [(
            "future_timestamp",
            f"event_timestamp '{ts}' is too far in the future "
            f"({abs(delta_secs)/60:.1f} minutes ahead; "
            f"max allowed: {MAX_FUTURE_TIMESTAMP_MINUTES} minutes)"
        )]

    # Staleness check: event_timestamp is older than allowed
    stale_limit = MAX_STALE_TIMESTAMP_HOURS * 3600
    if delta_secs > stale_limit:
        return [(
            "stale_timestamp",
            f"event_timestamp '{ts}' is {delta_secs/3600:.1f} hours old "
            f"(max allowed: {MAX_STALE_TIMESTAMP_HOURS} hours)"
        )]

    return []