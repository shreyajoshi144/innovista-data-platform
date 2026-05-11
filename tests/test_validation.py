"""
tests/test_validation.py
Unit tests for the InnoVista validation layer.
These tests are entirely offline — no DB, no API, no S3.
Run with:  pytest tests/test_validation.py -v
"""

from datetime import datetime, timezone, timedelta
import pytest

from validation.rules import (
    check_required_fields,
    check_null_fields,
    check_numeric_types,
    check_field_ranges,
    check_timestamp_parseable,
    check_timestamp_freshness,
)
from validation.validator import validate_event, validate_batch

# ── Fixtures ──────────────────────────────────────────────────────────────────
def _good_event(overrides: dict = None) -> dict:
    """Returns a fully valid normalized event for testing."""
    now = datetime.now(timezone.utc).isoformat()
    base = {
        "event_id":        "test-uuid-001",
        "source":          "open_meteo",
        "city":            "Indore",
        "latitude":        22.7196,
        "longitude":       75.8577,
        "event_timestamp": now,
        "temperature":     31.2,
        "humidity":        60.0,
        "wind_speed":      12.0,
        "pressure":        1010.0,
        "precipitation":   0.0,
        "ingestion_time":  now,
    }
    if overrides:
        base.update(overrides)
    return base

# ── check_required_fields ─────────────────────────────────────────────────────

def test_required_fields_all_present():
    failures = check_required_fields(_good_event())
    assert failures == [], f"Expected no failures, got: {failures}"

def test_required_fields_missing_one():
    event = _good_event()
    del event["temperature"]
    failures = check_required_fields(event)
    assert len(failures) == 1
    assert failures[0][0] == "missing_required_field"
    assert "temperature" in failures[0][1]

def test_required_fields_missing_multiple():
    event = _good_event()
    del event["temperature"]
    del event["humidity"]
    del event["event_timestamp"]
    failures = check_required_fields(event)
    assert len(failures) == 3
    assert all(f[0] == "missing_required_field" for f in failures)

# ── check_null_fields ─────────────────────────────────────────────────────────

def test_null_fields_none_present():
    failures = check_null_fields(_good_event())
    assert failures == []

def test_null_fields_temperature_null():
    event = _good_event({"temperature": None})
    failures = check_null_fields(event)
    assert len(failures) == 1
    assert failures[0][0] == "null_critical_field"
    assert "temperature" in failures[0][1]

def test_null_fields_event_timestamp_null():
    event = _good_event({"event_timestamp": None})
    failures = check_null_fields(event)
    assert any(f[0] == "null_critical_field" and "event_timestamp" in f[1] for f in failures)

# ── check_numeric_types ───────────────────────────────────────────────────────

def test_numeric_types_all_valid():
    failures = check_numeric_types(_good_event())
    assert failures == []

def test_numeric_types_temperature_string():
    event = _good_event({"temperature": "hot"})
    failures = check_numeric_types(event)
    assert len(failures) == 1
    assert failures[0][0] == "invalid_type"
    assert "temperature" in failures[0][1]

def test_numeric_types_skips_none():
    # None values are handled by check_null_fields, not check_numeric_types
    event = _good_event({"temperature": None})
    failures = check_numeric_types(event)
    assert failures == []

# ── check_field_ranges ────────────────────────────────────────────────────────

def test_field_ranges_all_valid():
    failures = check_field_ranges(_good_event())
    assert failures == []

def test_field_ranges_temperature_too_high():
    event = _good_event({"temperature": 150.0})
    failures = check_field_ranges(event)
    assert len(failures) == 1
    assert failures[0][0] == "invalid_range_temperature"

def test_field_ranges_temperature_too_low():
    event = _good_event({"temperature": -100.0})
    failures = check_field_ranges(event)
    assert failures[0][0] == "invalid_range_temperature"

def test_field_ranges_humidity_over_100():
    event = _good_event({"humidity": 105.0})
    failures = check_field_ranges(event)
    assert failures[0][0] == "invalid_range_humidity"

def test_field_ranges_boundary_values():
    # Boundary values (min/max) must pass
    event = _good_event({"temperature": -50.0, "humidity": 0.0, "precipitation": 0.0})
    failures = check_field_ranges(event)
    assert failures == [], f"Boundary values should pass: {failures}"

    event2 = _good_event({"temperature": 60.0, "humidity": 100.0})
    failures2 = check_field_ranges(event2)
    assert failures2 == [], f"Boundary max values should pass: {failures2}"

# ── check_timestamp_parseable ─────────────────────────────────────────────────

def test_timestamp_parseable_valid_iso():
    event = _good_event({"event_timestamp": "2026-03-11T18:00:00+00:00"})
    failures = check_timestamp_parseable(event)
    assert failures == []

def test_timestamp_parseable_valid_z_suffix():
    event = _good_event({"event_timestamp": "2026-03-11T18:00:00Z"})
    failures = check_timestamp_parseable(event)
    assert failures == []

def test_timestamp_parseable_invalid_string():
    event = _good_event({"event_timestamp": "not-a-date"})
    failures = check_timestamp_parseable(event)
    assert len(failures) == 1
    assert failures[0][0] == "bad_timestamp"

def test_timestamp_parseable_none_skipped():
    # None is handled by check_null_fields
    event = _good_event({"event_timestamp": None})
    failures = check_timestamp_parseable(event)
    assert failures == []

# ── check_timestamp_freshness ─────────────────────────────────────────────────

def test_freshness_current_timestamp():
    failures = check_timestamp_freshness(_good_event())
    assert failures == []

def test_freshness_stale_timestamp():
    stale = (datetime.now(timezone.utc) - timedelta(hours=10)).isoformat()
    event = _good_event({"event_timestamp": stale})
    failures = check_timestamp_freshness(event)
    assert len(failures) == 1
    assert failures[0][0] == "stale_timestamp"

def test_freshness_future_timestamp():
    future = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    event = _good_event({"event_timestamp": future})
    failures = check_timestamp_freshness(event)
    assert len(failures) == 1
    assert failures[0][0] == "future_timestamp"

def test_freshness_just_within_stale_limit():
    # 5h 59m old — should pass (limit is 6 hours)
    ts = (datetime.now(timezone.utc) - timedelta(hours=5, minutes=59)).isoformat()
    event = _good_event({"event_timestamp": ts})
    failures = check_timestamp_freshness(event)
    assert failures == []

def test_freshness_none_timestamp_skipped():
    event = _good_event({"event_timestamp": None})
    failures = check_timestamp_freshness(event)
    assert failures == []

# ── validate_event integration ────────────────────────────────────────────────

def test_validate_event_passes_good_record():
    result = validate_event(_good_event(), check_duplicates=False)
    assert result["passed"] is True
    assert result["failures"] == []
    assert result["primary_reason"] is None
    assert result["detail"] is None

def test_validate_event_fails_missing_field():
    event = _good_event()
    del event["temperature"]
    result = validate_event(event, check_duplicates=False)
    assert result["passed"] is False
    assert result["primary_reason"] == "missing_required_field"
    assert "temperature" in result["detail"]

def test_validate_event_fails_out_of_range():
    event = _good_event({"temperature": 999.0})
    result = validate_event(event, check_duplicates=False)
    assert result["passed"] is False
    assert result["primary_reason"] == "invalid_range_temperature"

def test_validate_event_early_exit_on_missing_field():
    # If required field is missing, null check should NOT run
    # (validator stops at first blocking layer)
    event = _good_event()
    del event["temperature"]
    result = validate_event(event, check_duplicates=False)
    # Only missing_required_field should appear, not null_critical_field
    reason_codes = [f[0] for f in result["failures"]]
    assert "missing_required_field" in reason_codes
    assert "null_critical_field" not in reason_codes

def test_validate_event_returns_event_passthrough():
    event = _good_event()
    result = validate_event(event, check_duplicates=False)
    assert result["event"] is event

# ── validate_batch ────────────────────────────────────────────────────────────

def test_validate_batch_all_pass():
    events = [_good_event({"event_id": f"id-{i}"}) for i in range(5)]
    result = validate_batch(events, check_duplicates=False)
    assert result["total"] == 5
    assert result["pass_count"] == 5
    assert result["fail_count"] == 0
    assert result["quality_score"] == 100.0
    assert result["passed"] == events

def test_validate_batch_all_fail():
    events = [_good_event({"event_id": f"id-{i}", "temperature": 999.0}) for i in range(3)]
    result = validate_batch(events, check_duplicates=False)
    assert result["total"] == 3
    assert result["pass_count"] == 0
    assert result["fail_count"] == 3
    assert result["quality_score"] == 0.0
    assert result["failure_summary"]["invalid_range_temperature"] == 3

def test_validate_batch_mixed():
    good  = _good_event({"event_id": "good-1"})
    bad   = _good_event({"event_id": "bad-1", "temperature": 999.0})
    result = validate_batch([good, bad], check_duplicates=False)
    assert result["pass_count"] == 1
    assert result["fail_count"] == 1
    assert result["quality_score"] == 50.0

def test_validate_batch_empty():
    result = validate_batch([], check_duplicates=False)
    assert result["total"] == 0
    assert result["quality_score"] == 0.0
    assert result["passed"] == []
    assert result["failed"] == []