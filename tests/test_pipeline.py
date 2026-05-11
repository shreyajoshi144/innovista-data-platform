"""
tests/test_pipeline.py
Integration smoke test for the InnoVista Data Platform pipeline.

This test requires:
    - MySQL running with schema applied
    - .env configured (MYSQL credentials)
    - Internet access (Open-Meteo API)
    - AWS S3 optional (duplicate check only needs MySQL)

Run with:  pytest tests/test_pipeline.py -v -s
These are integration tests — they make real API calls and real DB queries.
Mark with @pytest.mark.integration if you want to skip them in fast test runs.

"""

import pytest
# ── DB connectivity ───────────────────────────────────────────────────────────

def test_database_connection():
    """Verifies MySQL is reachable and all 5 tables exist."""
    from warehouse.db import test_connection
    result = test_connection()
    assert result is True, (
        "Database connection failed. "
        "Run: mysql -u root -p < warehouse/schema.sql "
        "and verify .env credentials."
    )

# ── Config loading ────────────────────────────────────────────────────────────

def test_config_loads():
    """Verifies .env is readable and app_name is set correctly."""
    from app.config import get_settings
    settings = get_settings()
    assert settings.app.app_name == "InnoVista", (
        f"Expected app_name='InnoVista', got '{settings.app.app_name}'"
    )
    assert settings.mysql.database != "", "MYSQL_DATABASE must be set"

def test_city_configs_loaded():
    """Verifies CITY_CONFIGS is non-empty and each city has required keys."""
    from app.constants import CITY_CONFIGS
    assert len(CITY_CONFIGS) >= 10, f"Expected at least 10 cities, got {len(CITY_CONFIGS)}"
    for cfg in CITY_CONFIGS:
        assert "city"      in cfg, f"Missing 'city' key: {cfg}"
        assert "latitude"  in cfg, f"Missing 'latitude' key: {cfg}"
        assert "longitude" in cfg, f"Missing 'longitude' key: {cfg}"

# ── API fetch ─────────────────────────────────────────────────────────────────

def test_api_fetch_returns_results():
    """Verifies at least one city fetch succeeds from the live API."""
    from ingestion.fetch_api import fetch_all_cities
    results = fetch_all_cities()
    assert len(results) > 0, (
        "All city fetches failed. Check internet connectivity and "
        "OPEN_METEO_BASE_URL in .env."
    )


def test_api_fetch_result_structure():
    """Verifies each fetch result has the expected keys."""
    from ingestion.fetch_api import fetch_all_cities
    results = fetch_all_cities()
    for result in results:
        assert "city_cfg" in result, f"Missing 'city_cfg': {result.keys()}"
        assert "raw"      in result, f"Missing 'raw': {result.keys()}"
        assert "hourly"   in result["raw"], (
            f"Missing 'hourly' in raw response for {result['city_cfg']['city']}"
        )

# ── Normalization ─────────────────────────────────────────────────────────────

def test_normalization_produces_events():
    """Verifies normalization converts fetch results to internal schema."""
    from ingestion.fetch_api import fetch_all_cities
    from ingestion.normalizer import normalize_all

    raw_results = fetch_all_cities()
    events      = normalize_all(raw_results)

    assert len(events) > 0, "Normalization produced no events from API results"
    assert len(events) == len(raw_results), (
        f"Expected {len(raw_results)} events, got {len(events)}"
    )

def test_normalized_event_has_all_required_fields():
    """Verifies each normalized event contains all fields from REQUIRED_FIELDS."""
    from ingestion.fetch_api import fetch_all_cities
    from ingestion.normalizer import normalize_all
    from app.constants import REQUIRED_FIELDS

    raw_results = fetch_all_cities()
    events      = normalize_all(raw_results)

    for event in events:
        for field in REQUIRED_FIELDS:
            assert field in event, (
                f"Normalized event for {event.get('city')} missing field: {field}"
            )

# ── Validation (offline — no DB duplicate check) ──────────────────────────────

def test_validation_passes_real_api_data():
    """
    Verifies that real API data passes all validation rules
    (excluding duplicate check which requires DB).
    """
    from ingestion.fetch_api import fetch_all_cities
    from ingestion.normalizer import normalize_all
    from validation.validator import validate_batch

    raw_results = fetch_all_cities()
    events      = normalize_all(raw_results)
    result      = validate_batch(events, check_duplicates=False)

    assert result["total"] == len(events)
    assert result["pass_count"] > 0, (
        f"All events failed validation. Failure summary: {result['failure_summary']}"
    )

    # Quality score must be a valid percentage
    assert 0.0 <= result["quality_score"] <= 100.0

    print(f"\nValidation summary:")
    print(f"  Total:         {result['total']}")
    print(f"  Passed:        {result['pass_count']}")
    print(f"  Failed:        {result['fail_count']}")
    print(f"  Quality score: {result['quality_score']}%")
    if result["failure_summary"]:
        print(f"  Failures:      {result['failure_summary']}")