# 🛡 InnoVista Data Platform

> **Real-Time Weather Data Reliability Pipeline**  
> Fetch → Normalize → Validate → Warehouse → Drift Detection → Dashboard

A production-grade data engineering pipeline that ingests hourly weather data for 20 Indian cities from the Open-Meteo API, enforces data quality rules, archives payloads to AWS S3 (optional), stores clean records in MySQL, detects statistical drift via Z-score analysis, and visualises everything on a live Streamlit dashboard.

---

## Architecture Overview

```
Open-Meteo API
     │
     ▼
[fetch_api.py]  ──── HTTP GET (retry + backoff) for 20 cities
     │
     ▼
[s3_writer.py]  ──── Archive raw payloads → S3 raw/  (optional)
     │
     ▼
[normalizer.py] ──── Raw JSON → Internal event schema (closest hourly index)
     │
     ▼
[validator.py]  ──── 7 sequential quality rules → passed / failed lists
     │
   ┌─┴──────────────────┐
   ▼                    ▼
[loader.py]       [quarantine.py]
MySQL             MySQL quarantine_log
clean_weather     + S3 quarantine/ (optional)
_events
   │
   ▼
[detector.py] ──── Z-score per city × metric vs 7-day baseline
   │
   ▼
[alert_logger.py] ── drift_alerts table (insert / auto-resolve)
   │
   ▼
[metrics_logger.py] ─ pipeline_runs + quality_log tables
   │
   ▼
[streamlit_app.py] ── 3-page live dashboard
```

---

## Project Structure

```
innovista/
│
├── app/                        # Shared application layer
│   ├── config.py               # Pydantic settings (reads .env)
│   ├── constants.py            # All magic values (thresholds, table names, city list)
│   ├── logger.py               # Structured logging setup
│   └── utils.py                # UTC helpers, UUID gen, safe_float, S3 key builder
│
├── warehouse/                  # MySQL layer
│   ├── db.py                   # Connection + cursor context manager
│   ├── loader.py               # INSERT clean records
│   ├── metrics_logger.py       # pipeline_runs + quality_log writes
│   ├── queries.py              # All read-only dashboard queries
│   └── schema.sql              # DDL — run once to initialise DB
│
├── ingestion/                  # Data acquisition layer
│   ├── fetch_api.py            # Open-Meteo HTTP client (retry logic)
│   ├── normalizer.py           # Raw JSON → internal event schema
│   ├── s3_writer.py            # Raw + quarantine S3 archival
│   └── scheduler.py           # APScheduler wrapper
│
├── validation/                 # Data quality layer
│   ├── rules.py                # Individual rule functions
│   ├── validator.py            # Rule orchestrator (dependency order)
│   ├── duplicate_check.py      # Content-based dedup vs MySQL
│   └── quarantine.py           # Failed record routing (MySQL + S3)
│
├── drift/                      # Statistical drift detection
│   ├── baseline.py             # 7-day historical mean/std from MySQL
│   ├── detector.py             # Z-score computation + severity mapping
│   └── alert_logger.py        # drift_alerts insert + auto-resolve
│
├── pipeline/
│   └── run_pipeline.py         # 12-step single pipeline run
│
├── dashboard/
│   └── streamlit_app.py        # 3-page Streamlit dashboard
│
├── main.py                     # Entry point — startup checks → scheduler
├── .env                        # ← YOU CREATE THIS (see below)
└── requirements.txt
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.12 |
| Weather API | [Open-Meteo](https://open-meteo.com/) (free, no key required) |
| Database | MySQL 8.0+ |
| ORM / DB Driver | `mysql-connector-python` |
| Cloud Storage | AWS S3 via `boto3` (optional) |
| Scheduler | `schedule` |
| Dashboard | Streamlit + Matplotlib + Seaborn |
| Data Processing | Pandas |
| Config | Pydantic Settings (`.env` file) |

---

## Prerequisites

- Python **3.12+**
- MySQL **8.0+** running locally or remotely
- (Optional) AWS account with an S3 bucket and IAM credentials

---

## Installation

```bash
# 1. Clone the repository
git clone https://github.com/your-username/innovista-data-platform.git
cd innovista-data-platform

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Linux / macOS
.venv\Scripts\activate           # Windows

# 3. Install dependencies
pip install -r requirements.txt
```

**`requirements.txt` (minimum):**
```
mysql-connector-python>=8.3
boto3>=1.34
requests>=2.31
pandas>=2.2
streamlit>=1.35
matplotlib>=3.8
seaborn>=0.13
schedule>=1.2
pydantic-settings>=2.2
python-dotenv>=1.0
```

---

## Environment Configuration

Create a `.env` file in the project root. **Never commit this file.**

```dotenv
# ── MySQL ────────────────────────────────────────────
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=innovista
MYSQL_USER=your_db_user
MYSQL_PASSWORD=your_db_password

# ── AWS S3 (optional — leave blank to run in local mode) ──
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_DEFAULT_REGION=ap-south-1
S3_BUCKET_NAME=

# ── Pipeline tuning ───────────────────────────────────
POLL_INTERVAL_SECONDS=300       # 5 minutes

# ── API ───────────────────────────────────────────────
OPEN_METEO_BASE_URL=https://api.open-meteo.com/v1/forecast

# ── Dashboard contact (optional) ─────────────────────
CONTACT_EMAIL=your@email.com
```

> **S3 mode detection:** If all three AWS fields are non-empty, S3 archival is enabled. If any are blank, the pipeline runs fully in local/MySQL-only mode — no S3 calls are made.

---

## Database Setup

Run the schema exactly once against a running MySQL instance:

```bash
mysql -u root -p < warehouse/schema.sql
```

Or inside the MySQL shell:
```sql
source warehouse/schema.sql;
```

This creates the `innovista` database and five tables:

| Table | Purpose |
|---|---|
| `clean_weather_events` | Validated weather records |
| `pipeline_runs` | Heartbeat — one row per run |
| `quality_log` | Aggregated pass/fail metrics per run |
| `quarantine_log` | One row per failed record |
| `drift_alerts` | Z-score breach alerts with auto-resolve |

---

## Running the Pipeline

```bash
# Start the pipeline + scheduler (runs every 5 minutes)
python main.py
```

Startup performs two checks before the scheduler starts:
1. MySQL connectivity + all 5 tables verified
2. S3 bucket access verified (only if AWS credentials are set)

If either check fails, the process exits with a clear error message pointing to the exact `.env` setting to fix.

---

## Running the Dashboard

In a **separate terminal** (pipeline and dashboard run independently):

```bash
streamlit run dashboard/streamlit_app.py
```

Open `http://localhost:8501` in your browser.

**Dashboard pages:**
- **Overview** — KPI strip, run history table, pass/fail trend, latest city readings
- **Data Quality & Quarantine** — quality score chart, failure reasons bar chart, quarantine audit table
- **Drift Monitoring** — severity summary, Z-score scatter by metric, alerts table, per-city alert bar chart

Use the sidebar to filter cities (minimum 4) and select a time window (24h / 7d / 30d). The **Run Pipeline Now** button triggers an immediate run and refreshes the dashboard.

> **Note:** Drift baselines require at least 7 days of clean data to produce statistically reliable Z-scores. The dashboard will show "No drift data yet" until this threshold is met.

---

## Pipeline Step Map

Each `run_once()` call executes 12 sequential steps:

```
Step  1  Fetch          HTTP GET Open-Meteo for each city (retry + backoff)
Step  2  Archive raw    Write raw payloads to S3 raw/ prefix (optional)
Step  3  Normalize      Raw JSON → internal event schema (closest hour)
Step  4  Validate       7 sequential quality rules per event
Step  5  Load clean     INSERT IGNORE into clean_weather_events
Step  6  Quarantine     Write failed events → MySQL quarantine_log + S3
Step  7  Log quality    Aggregated pass/fail counts → quality_log
Step  8  Drift detect   Z-score per city × metric vs 7-day baseline
Step  9  Log alerts     Insert new drift alerts → drift_alerts
Step 10  Auto-resolve   Mark alerts that dropped below threshold
Step 11  Determine      SUCCESS / PARTIAL based on failure counts
Step 12  Finalise       Write run_end, duration to pipeline_runs
```

**Run status logic:**
- `SUCCESS` — zero validation failures and zero load failures
- `PARTIAL` — some records failed, but pipeline completed
- `FAILED` — pipeline crashed or produced zero processable events

---

## Data Quality Rules

Rules run in strict dependency order. Failing an early rule skips downstream rules that would produce misleading results:

| # | Rule | Reason Code | Skips next if fail? |
|---|---|---|---|
| 1 | All 12 schema keys present | `missing_required_field` | Yes — all further checks |
| 2 | No required field is `None` | `null_critical_field` | Yes — type/range checks |
| 3 | Numeric fields are `int`/`float` | `invalid_type` | Skips range checks only |
| 4 | Values within physical ranges | `invalid_range_<field>` | No |
| 5 | Timestamp is valid ISO 8601 | `bad_timestamp` | Yes — freshness check |
| 6 | Timestamp not future / not stale | `future_timestamp` / `stale_timestamp` | No |
| 7 | Content-based duplicate check | `duplicate_record` | — (skips load, not quarantine) |

**Range bounds (mirrors MySQL CHECK constraints):**

| Field | Min | Max | Unit |
|---|---|---|---|
| temperature | -50 | 60 | °C |
| humidity | 0 | 100 | % |
| wind_speed | 0 | 150 | km/h |
| pressure | 800 | 1200 | hPa |
| precipitation | 0 | ∞ | mm |

---

## Drift Detection

Z-score formula:

```
z = |current_mean − baseline_mean| / baseline_std
```

- **Baseline window:** 7 days of clean hourly records per city × metric
- **Current window:** last 1 hour of clean records
- **Minimum baseline:** 24 records (≈ 1 full day) required before alerts fire
- **Metrics monitored:** temperature, humidity, wind_speed, pressure

| Severity | Z-score threshold |
|---|---|
| LOW | z ≥ 2.0 |
| MEDIUM | z ≥ 2.5 |
| HIGH | z ≥ 3.5 |

**Deduplication:** Only one active (unresolved) alert per city + metric combination is stored. Persistent drift does not create unbounded rows.

**Auto-resolve:** Each run checks all active alerts. If the current window Z-score has dropped below the LOW threshold, the alert is marked `resolved = 1` with a `resolved_at` timestamp (enabling MTTR analytics).

---

## S3 Archival (Optional)

When AWS credentials are configured two S3 prefixes are used:

```
s3://<bucket>/raw/<city>/<YYYY>/<MM>/<DD>/<HH>/<event_id>.json
s3://<bucket>/quarantine/<city>/<YYYY>/<MM>/<DD>/<HH>/<event_id>.json
```

Keys use **ingestion time** (when the pipeline ran), not `event_timestamp`. To find raw archives for a specific weather time, cross-reference against `pipeline_runs.run_start`.

The pipeline continues fully if S3 writes fail — MySQL is the required operational layer. S3 is an optional lineage and replay archive.

---

