"""
tests/test_drift.py
Unit tests for the InnoVista drift detection logic.
These tests are entirely offline — they test the pure mathematical
and logical functions without requiring a database connection.
Run with:  pytest tests/test_drift.py -v
"""

import pytest
from drift.detector import _compute_z_score, _determine_severity
from app.constants import (
    DRIFT_LOW_THRESHOLD,
    DRIFT_MEDIUM_THRESHOLD,
    DRIFT_HIGH_THRESHOLD,
    SEVERITY_LOW,
    SEVERITY_MEDIUM,
    SEVERITY_HIGH,
)

# ── _compute_z_score ──────────────────────────────────────────────────────────

def test_z_score_basic():
    # z = |32.0 - 30.0| / 2.0 = 1.0
    result = _compute_z_score(32.0, 30.0, 2.0)
    assert result == pytest.approx(1.0)


def test_z_score_zero_std_returns_none():
    result = _compute_z_score(32.0, 30.0, 0.0)
    assert result is None

def test_z_score_none_std_returns_none():
    result = _compute_z_score(32.0, 30.0, None)
    assert result is None

def test_z_score_is_absolute_value():
    # Z-score must be positive regardless of direction
    result_up   = _compute_z_score(35.0, 30.0, 2.0)
    result_down = _compute_z_score(25.0, 30.0, 2.0)
    assert result_up is not None
    assert result_down is not None
    assert result_up == pytest.approx(result_down)

def test_z_score_current_equals_baseline():
    # No drift — current == baseline → z = 0
    result = _compute_z_score(30.0, 30.0, 2.0)
    assert result == pytest.approx(0.0)

def test_z_score_large_deviation():
    # z = |50.0 - 30.0| / 2.0 = 10.0
    result = _compute_z_score(50.0, 30.0, 2.0)
    assert result == pytest.approx(10.0)

# ── _determine_severity ───────────────────────────────────────────────────────

def test_severity_below_low_threshold():
    result = _determine_severity(1.9)
    assert result is None

def test_severity_exactly_at_low_threshold():
    result = _determine_severity(DRIFT_LOW_THRESHOLD)  # 2.0
    assert result == SEVERITY_LOW

def test_severity_between_low_and_medium():
    result = _determine_severity(2.3)
    assert result == SEVERITY_LOW

def test_severity_exactly_at_medium_threshold():
    result = _determine_severity(DRIFT_MEDIUM_THRESHOLD)  # 2.5
    assert result == SEVERITY_MEDIUM

def test_severity_between_medium_and_high():
    result = _determine_severity(3.0)
    assert result == SEVERITY_MEDIUM

def test_severity_exactly_at_high_threshold():
    result = _determine_severity(DRIFT_HIGH_THRESHOLD)  # 3.5
    assert result == SEVERITY_HIGH

def test_severity_well_above_high():
    result = _determine_severity(10.0)
    assert result == SEVERITY_HIGH

def test_severity_thresholds_are_inclusive():
    # All threshold boundaries must be inclusive (>=)
    assert _determine_severity(2.0) == SEVERITY_LOW,    "2.0 must be LOW"
    assert _determine_severity(2.5) == SEVERITY_MEDIUM, "2.5 must be MEDIUM"
    assert _determine_severity(3.5) == SEVERITY_HIGH,   "3.5 must be HIGH"

# ── z_score + severity integration ───────────────────────────────────────────

def test_full_drift_detection_low():
    z = _compute_z_score(34.8, 30.0, 2.0)   # z = 2.4
    sev = _determine_severity(z)
    assert sev == SEVERITY_LOW

def test_full_drift_detection_medium():
    z = _compute_z_score(35.2, 30.0, 2.0)   # z = 2.6
    sev = _determine_severity(z)
    assert sev == SEVERITY_MEDIUM

def test_full_drift_detection_high():
    z = _compute_z_score(37.2, 30.0, 2.0)   # z = 3.6
    sev = _determine_severity(z)
    assert sev == SEVERITY_HIGH

def test_full_drift_no_alert():
    z = _compute_z_score(31.0, 30.0, 2.0)   # z = 0.5
    sev = _determine_severity(z)
    assert sev is None