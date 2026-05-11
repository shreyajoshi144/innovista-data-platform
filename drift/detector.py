"""
drift/detector.py
Core drift detection logic — computes Z-scores and determines severity.

Z-score formula:
    z = abs(current_mean - baseline_mean) / baseline_std

Severity thresholds (inclusive lower bounds):
    LOW:    z >= 2.0 and z < 2.5
    MEDIUM: z >= 2.5 and z < 3.5
    HIGH:   z >= 3.5

If baseline_std == 0 or baseline has insufficient data, no alert is produced.

Minimum baseline requirement:
    At least _MIN_BASELINE_RECORDS clean records must exist for a city+metric
    pair before drift detection runs. Below this threshold the baseline mean
    and std are statistically unreliable (small N inflates Z-scores), so
    the pair is skipped with a warning. The threshold is 24 records — roughly
    one full day of hourly data — which ensures the baseline reflects a
    meaningful distribution before alerts are fired.

    This guard only activates when get_baseline() returns a "count" key.
    If baseline.py does not expose record counts, the guard is silently
    skipped and existing behaviour is preserved.

Performance note:
    This implementation queries MySQL once per city+metric pair.
    For 20 cities × 4 metrics = 80 pairs, this is 160 queries per run
    (1 baseline + 1 current window each). Acceptable for a portfolio
    pipeline running every 5 minutes.
"""

from app.constants import (
    CITY_CONFIGS,
    DRIFT_METRICS,
    CURRENT_WINDOW_HOURS,
    DRIFT_LOW_THRESHOLD,
    DRIFT_MEDIUM_THRESHOLD,
    DRIFT_HIGH_THRESHOLD,
    SEVERITY_LOW,
    SEVERITY_MEDIUM,
    SEVERITY_HIGH,
)
from app.logger import get_logger
from drift.baseline import get_baseline, get_current_window

logger = get_logger(__name__)

# ── Module-level constants ────────────────────────────────────────────────────

# Pre-built list of city names extracted from CITY_CONFIGS once at import time.
# CITY_CONFIGS is static for the lifetime of the process, so there is no
# benefit in reconstructing this list on every detect_all_drift() call.
_CITY_NAMES: list[str] = [cfg["city"] for cfg in CITY_CONFIGS]

# Minimum number of clean records required in the baseline window before
# drift detection is considered statistically reliable for a city+metric pair.
# 24 records ≈ one full day of hourly observations for a single city.
# Move this to app/constants.py if you want it configurable via environment.
_MIN_BASELINE_RECORDS: int = 24


# ── Internal helpers ──────────────────────────────────────────────────────────

def _compute_z_score(
    current_mean:  float,
    baseline_mean: float,
    baseline_std:  float,
) -> float | None:
    """
    Compute the absolute Z-score for a single city+metric window pair.

    Returns None if the computation is not possible (zero or missing std).
    A zero std means all baseline values were identical — any deviation
    would produce an infinite Z-score, so we conservatively skip the alert.
    """
    if not baseline_std:   # covers None and 0.0
        return None

    try:
        return abs(current_mean - baseline_mean) / baseline_std
    except (TypeError, ValueError):
        return None


def _determine_severity(z_score: float) -> str | None:
    """
    Map a Z-score to a severity level.

    Returns None if the Z-score is below the lowest threshold (no alert).
    Thresholds are evaluated from highest to lowest to ensure correct
    bucketing — a z=3.8 must return HIGH, not MEDIUM.
    """
    if z_score >= DRIFT_HIGH_THRESHOLD:
        return SEVERITY_HIGH
    if z_score >= DRIFT_MEDIUM_THRESHOLD:
        return SEVERITY_MEDIUM
    if z_score >= DRIFT_LOW_THRESHOLD:
        return SEVERITY_LOW
    return None


# ── Public API ────────────────────────────────────────────────────────────────

def detect_drift_for_pair(city: str, metric: str) -> dict | None:
    """
    Run drift detection for a single city + metric combination.

    Returns an alert dict if drift is detected above the LOW threshold,
    or None if the pair is clean, has insufficient data, or cannot be
    computed.
    """
    baseline = get_baseline(city, metric)
    if baseline is None:
        logger.debug(f"No baseline for {city}/{metric} — skipping drift check")
        return None

    # ── Minimum baseline data guard ───────────────────────────────────────────
    # Only active when get_baseline() returns a "count" key. If it does not,
    # this block is a no-op and existing behaviour is fully preserved.
    baseline_count = baseline.get("count")
    if baseline_count is not None and baseline_count < _MIN_BASELINE_RECORDS:
        logger.warning(
            f"Insufficient baseline data for {city}/{metric} — "
            f"{baseline_count} record(s) found, minimum is {_MIN_BASELINE_RECORDS}. "
            f"Skipping drift check to avoid unreliable Z-scores on a small sample."
        )
        return None

    current = get_current_window(city, metric, hours=CURRENT_WINDOW_HOURS)
    if current is None:
        logger.debug(f"No current data for {city}/{metric} — skipping drift check")
        return None

    baseline_mean = baseline["mean"]
    baseline_std  = baseline["std"]
    current_mean  = current["mean"]

    z_score = _compute_z_score(current_mean, baseline_mean, baseline_std)
    if z_score is None:
        logger.debug(
            f"Drift not computable for {city}/{metric} — "
            f"baseline_std={baseline_std}"
        )
        return None

    severity = _determine_severity(z_score)
    if severity is None:
        logger.debug(
            f"No drift — {city}/{metric} | "
            f"z={z_score:.4f} below threshold {DRIFT_LOW_THRESHOLD}"
        )
        return None

    alert = {
        "city":          city,
        "metric_name":   metric,
        "baseline_mean": round(baseline_mean, 4),
        "baseline_std":  round(baseline_std,  4),
        "current_mean":  round(current_mean,  4),
        "z_score":       round(z_score,       4),
        "severity":      severity,
    }

    logger.info(
        f"DRIFT DETECTED — {city}/{metric} | "
        f"z={z_score:.4f} | severity={severity} | "
        f"baseline={baseline_mean:.2f} → current={current_mean:.2f}"
    )

    return alert


def detect_all_drift() -> list[dict]:
    """
    Run drift detection across all city + metric combinations.

    Iterates over _CITY_NAMES (pre-built from CITY_CONFIGS at import time)
    and DRIFT_METRICS. A single pair failure is caught and logged without
    aborting detection for remaining pairs.

    Returns a list of alert dicts for all pairs that exceeded the LOW
    severity threshold.
    """
    alerts:  list[dict] = []
    checked: int = 0
    skipped: int = 0

    logger.info(
        f"Running drift detection — "
        f"{len(_CITY_NAMES)} cities × {len(DRIFT_METRICS)} metrics"
    )

    for city in _CITY_NAMES:
        for metric in DRIFT_METRICS:
            checked += 1
            try:
                alert = detect_drift_for_pair(city, metric)
                if alert:
                    alerts.append(alert)
            except Exception as e:
                # A single pair failure must not abort drift detection for all others.
                skipped += 1
                logger.error(
                    f"Drift detection failed for {city}/{metric}: {e} — skipping pair"
                )

    alert_summary = [
        f"{a['city']}/{a['metric_name']}={a['severity']}" for a in alerts
    ]
    logger.info(
        f"Drift detection complete — "
        f"checked={checked} | alerts={len(alerts)} | skipped={skipped}"
        + (f" | {alert_summary}" if alerts else "")
    )

    return alerts