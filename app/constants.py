# ── S3 Prefixes ───────────────────────────────────────────────────────────────
RAW_S3_PREFIX        = "raw"
QUARANTINE_S3_PREFIX = "quarantine"

# ── Source ────────────────────────────────────────────────────────────────────
SOURCE_NAME = "open_meteo"

# ── Cities ────────────────────────────────────────────────────────────────────
CITY_CONFIGS = [
    {"city": "Indore",         "latitude": 22.7196, "longitude": 75.8577},
    {"city": "Mumbai",         "latitude": 19.0760, "longitude": 72.8777},
    {"city": "Delhi",          "latitude": 28.6139, "longitude": 77.2090},
    {"city": "Bangalore",      "latitude": 12.9716, "longitude": 77.5946},
    {"city": "Hyderabad",      "latitude": 17.3850, "longitude": 78.4867},
    {"city": "Pune",           "latitude": 18.5204, "longitude": 73.8567},
    {"city": "Chennai",        "latitude": 13.0827, "longitude": 80.2707},
    {"city": "Kolkata",        "latitude": 22.5726, "longitude": 88.3639},
    {"city": "Ahmedabad",      "latitude": 23.0225, "longitude": 72.5714},
    {"city": "Jaipur",         "latitude": 26.9124, "longitude": 75.7873},
    {"city": "Lucknow",        "latitude": 26.8467, "longitude": 80.9462},
    {"city": "Bhopal",         "latitude": 23.2599, "longitude": 77.4126},
    {"city": "Chandigarh",     "latitude": 30.7333, "longitude": 76.7794},
    {"city": "Kochi",          "latitude":  9.9312, "longitude": 76.2673},
    {"city": "Patna",          "latitude": 25.5941, "longitude": 85.1376},
    {"city": "Surat",          "latitude": 21.1702, "longitude": 72.8311},
    {"city": "Nagpur",         "latitude": 21.1458, "longitude": 79.0882},
    {"city": "Bhubaneswar",    "latitude": 20.2961, "longitude": 85.8245},
    {"city": "Visakhapatnam",  "latitude": 17.6868, "longitude": 83.2185},
    {"city": "Noida",          "latitude": 28.5355, "longitude": 77.3910},
]

# ── Internal Event Contract ───────────────────────────────────────────────────
# Every normalized event must have these fields.
REQUIRED_FIELDS = [
    "event_id",
    "source",
    "city",
    "latitude",
    "longitude",
    "event_timestamp",
    "temperature",
    "humidity",
    "wind_speed",
    "pressure",
    "precipitation",
    "ingestion_time",
]

# These must be numeric (int or float) — a string value triggers invalid_type.
NUMERIC_FIELDS = [
    "latitude",
    "longitude",
    "temperature",
    "humidity",
    "wind_speed",
    "pressure",
    "precipitation",
]

# ── Validation Ranges ─────────────────────────────────────────────────────────
# (min, max) inclusive — values outside these are physically impossible.
FIELD_RANGES = {
    "temperature":   (-50.0,  60.0),   # °C
    "humidity":      (  0.0, 100.0),   # %
    "wind_speed":    (  0.0, 150.0),   # km/h
    "pressure":      (800.0, 1200.0),  # hPa
    "precipitation": (  0.0, 500.0),   # mm
}

# Timestamp sanity bounds
MAX_FUTURE_TIMESTAMP_MINUTES = 360 # event_timestamp can't be more than 10m ahead of now
MAX_STALE_TIMESTAMP_HOURS    = 6    # event_timestamp can't be older than 6 hours

# Fields used together for content-based duplicate detection.
# event_id is UUID-per-run so can't be used — we deduplicate on content instead.
DUPLICATE_KEY_FIELDS = [
    "city",
    "event_timestamp",
    "temperature",
    "humidity",
]

# ── Open-Meteo API ────────────────────────────────────────────────────────────
# Fields to request from the hourly forecast endpoint.
OPEN_METEO_HOURLY_PARAMS = [
    "temperature_2m",
    "relative_humidity_2m",
    "wind_speed_10m",
    "surface_pressure",
    "precipitation",
]

# API fetch settings — tune here, not inside fetch_api.py.
REQUEST_TIMEOUT_SECONDS = 10   # seconds before a single city fetch is abandoned
MAX_FETCH_RETRIES       = 3    # not yet implemented — reserved for retry logic

# ── Drift Detection ───────────────────────────────────────────────────────────
# Metrics tracked for z-score drift.
# precipitation is intentionally excluded: it is episodic and highly skewed,
# making z-score an unreliable drift signal for rainfall.
DRIFT_METRICS = [
    "temperature",
    "humidity",
    "wind_speed",
    "pressure",
]

BASELINE_WINDOW_DAYS = 7   # days of historical data used to build the baseline
CURRENT_WINDOW_HOURS = 1   # most recent N hours treated as the "current" window

# Z-score severity thresholds (inclusive lower bounds).
DRIFT_LOW_THRESHOLD    = 2.0
DRIFT_MEDIUM_THRESHOLD = 2.5
DRIFT_HIGH_THRESHOLD   = 3.5

# ── MySQL Table Names ─────────────────────────────────────────────────────────
TABLE_CLEAN_EVENTS   = "clean_weather_events"
TABLE_PIPELINE_RUNS  = "pipeline_runs"
TABLE_QUALITY_LOG    = "quality_log"
TABLE_QUARANTINE_LOG = "quarantine_log"
TABLE_DRIFT_ALERTS   = "drift_alerts"

# ── Severity Levels ───────────────────────────────────────────────────────────
SEVERITY_LOW    = "LOW"
SEVERITY_MEDIUM = "MEDIUM"
SEVERITY_HIGH   = "HIGH"

# ── Pipeline Run Statuses ─────────────────────────────────────────────────────
STATUS_SUCCESS = "SUCCESS"   # all records passed, no errors
STATUS_PARTIAL = "PARTIAL"   # some records failed validation, pipeline continued
STATUS_FAILED  = "FAILED"    # pipeline crashed — no data loaded