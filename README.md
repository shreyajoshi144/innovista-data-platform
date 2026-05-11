# 🛡 InnoVista Data Platform

> **Real-Time Data Reliability Pipeline**
> Fetch → Normalize → Validate → Warehouse → Drift Detection → Dashboard

A production-grade data engineering platform built with Python that ingests hourly weather data from the Open-Meteo API, validates incoming records, quarantines bad data, archives raw payloads to AWS S3, detects statistical drift using Z-score analysis, and visualizes pipeline health through an interactive Streamlit dashboard.

---

# 📌 Project Overview

Most data engineering projects focus only on extracting and loading data. In real-world systems, the bigger challenge is ensuring that the data is trustworthy before it reaches analytics dashboards, machine learning models, or business reports.

InnoVista simulates how modern data engineering teams build reliable data pipelines by implementing:

* Real-time data ingestion
* Schema normalization
* Data quality validation
* Quarantine workflows
* Raw data lineage and replay
* Statistical drift detection
* Alert lifecycle management
* Operational metrics logging
* Monitoring dashboards
* Automated scheduling

The platform ensures that only validated, trustworthy data is loaded into the warehouse while preserving failed records for investigation and alerting engineers when data distributions shift unexpectedly.

---

# 🎯 Business Problem

Organizations rely on external APIs and third-party data providers for analytics and forecasting. If incoming data becomes corrupted, incomplete, duplicated, stale, or statistically abnormal, it can lead to:

* Incorrect dashboards and business reports
* Faulty machine learning predictions
* Poor operational decisions
* Reduced trust in analytics systems
* Downstream pipeline failures

InnoVista addresses this problem by building a reliability-focused data platform that validates, monitors, and observes the health of incoming data before it reaches analytical systems.

---

# 🏗 Architecture

```text
Open-Meteo API
      │
      ▼
Fetch Layer
      │
      ▼
Raw Archive (AWS S3)
      │
      ▼
Normalizer
      │
      ▼
Validator
   ├── Valid Records → MySQL Warehouse
   └── Invalid Records → Quarantine (MySQL + S3)
      │
      ▼
Quality Metrics Logging
      │
      ▼
Drift Detection (Z-score)
      │
      ▼
Alert Logging & Auto-Resolution
      │
      ▼
Streamlit Monitoring Dashboard
      │
      ▼
Scheduler (Every 5 Minutes)
```

---

<img width="1536" height="1024" alt="ChatGPT Image May 11, 2026, 02_33_13 PM" src="https://github.com/user-attachments/assets/f98483c5-623a-495a-a59e-01f737d7f755" />

# ⚙️ Core Features

## 🔹 Data Ingestion

* Fetches hourly weather data for 20 Indian cities from Open-Meteo API
* Implements retry logic and timeout handling
* Structured logging for observability
* Automated polling every 5 minutes

---

## 🔹 Schema Normalization

Converts raw API payloads into a standardized internal event schema for consistent downstream processing.

---

## 🔹 Data Quality Validation

Applies sequential validation rules including:

* Missing field checks
* Null checks
* Type validation
* Numeric range validation
* Timestamp validation
* Freshness validation
* Duplicate detection

---

## 🔹 Quarantine Workflow

Invalid records are prevented from entering the warehouse and instead stored for investigation.

Includes:

* Failure reason logging
* Quarantined record tracking
* Optional S3 archival

---

## 🔹 Raw Data Archival

Archives every raw API payload to AWS S3 using partitioned folder structures for:

* Data lineage
* Replay capability
* Auditability
* Historical debugging

---

## 🔹 Statistical Drift Detection

Detects abnormal changes in incoming weather metrics using Z-score analysis against historical baselines.

Monitored metrics:

* Temperature
* Humidity
* Wind speed
* Pressure

Severity levels:

* LOW
* MEDIUM
* HIGH

---

## 🔹 Alert Lifecycle Management

* Deduplicates active alerts
* Prevents alert flooding
* Automatically resolves alerts when metrics return to normal
* Tracks resolution timestamps

---

## 🔹 Monitoring Dashboard

Interactive Streamlit dashboard providing:

### Overview

* Pipeline KPIs
* Pass/fail rate
* Records processed
* Run duration
* Recent pipeline runs

### Data Quality & Quarantine

* Validation failure trends
* Failure reason distribution
* Quarantine insights

### Drift Monitoring

* Active alerts
* Severity breakdown
* Z-score analysis
* Auto-resolved alerts

---

## 🔹 Scheduler Automation

Pipeline runs automatically every 5 minutes using a scheduler service.

---

# 🛠 Tech Stack

| Layer              | Technology          |
| ------------------ | ------------------- |
| Language           | Python 3.11+        |
| Database           | MySQL               |
| Cloud Storage      | AWS S3 (Boto3)      |
| Dashboard          | Streamlit           |
| Data Processing    | Pandas              |
| Visualization      | Matplotlib, Seaborn |
| HTTP Client        | Requests            |
| Scheduler          | Schedule            |
| Environment Config | python-dotenv       |

---

# 📂 Project Structure

```text
InnoVista/
│
├── app/
│   ├── config.py
│   ├── constants.py
│   ├── logger.py
│   └── utils.py
│
├── ingestion/
│   ├── fetch_api.py
│   ├── normalizer.py
│   ├── s3_writer.py
│   └── scheduler.py
│
├── validation/
│   ├── validator.py
│   └── quarantine.py
│
├── warehouse/
│   ├── db.py
│   ├── loader.py
│   ├── metrics_logger.py
│   ├── queries.py
│   └── schema.sql
│
├── drift/
│   ├── baseline.py
│   ├── detector.py
│   └── alert_logger.py
│
├── pipeline/
│   └── run_pipeline.py
│
├── dashboard/
│   └── streamlit_app.py
│
├── logs/
├── .env
├── main.py
├── requirements.txt
└── README.md
```

---

# 🗄 Database Tables

| Table                  | Purpose                          |
| ---------------------- | -------------------------------- |
| `clean_weather_events` | Stores validated weather records |
| `pipeline_runs`        | Tracks each pipeline execution   |
| `quality_log`          | Stores validation metrics        |
| `quarantine_log`       | Stores failed records            |
| `drift_alerts`         | Stores statistical drift alerts  |

---

# 🔧 Environment Variables

Create a `.env` file in the project root.

```env
# Application
APP_ENV=development
APP_NAME=InnoVista
LOG_LEVEL=INFO
POLL_INTERVAL_SECONDS=300

# MySQL
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DATABASE=innovista
MYSQL_USER=root
MYSQL_PASSWORD=your_password

# API
OPEN_METEO_BASE_URL=https://api.open-meteo.com/v1/forecast

# AWS S3 (Optional)
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_DEFAULT_REGION=ap-south-1
S3_BUCKET_NAME=
```

---

# 🚀 Setup Instructions

## 1️⃣ Clone Repository

```bash
git clone https://github.com/yourusername/innovista-data-platform.git
cd innovista-data-platform
```

---

## 2️⃣ Create Virtual Environment

### macOS/Linux

```bash
python -m venv .venv
source .venv/bin/activate
```

### Windows

```bash
python -m venv .venv
.venv\Scripts\activate
```

---

## 3️⃣ Install Dependencies

```bash
pip install -r requirements.txt
```

---

## 4️⃣ Configure Environment Variables

Create a `.env` file using the configuration above.

---

## 5️⃣ Create Database Schema

```bash
mysql -u root -p < warehouse/schema.sql
```

---

## 6️⃣ Run Pipeline Service

```bash
python main.py
```

---

## 7️⃣ Launch Dashboard

In a separate terminal:

```bash
streamlit run dashboard/streamlit_app.py
```

Open:

```text
http://localhost:8501
```

---

# 🔄 Pipeline Execution Flow

Each pipeline run executes the following stages:

```text
1. Fetch weather data from Open-Meteo
2. Archive raw payloads to S3
3. Normalize API responses
4. Validate records
5. Load clean data into MySQL
6. Quarantine invalid records
7. Log quality metrics
8. Detect statistical drift
9. Generate alerts
10. Auto-resolve recovered alerts
11. Log pipeline status
12. Refresh dashboard metrics
```

---

# 📊 Data Quality Rules

Validation rules include:

| Rule                      | Purpose                          |
| ------------------------- | -------------------------------- |
| Required field validation | Prevent incomplete records       |
| Null checks               | Prevent missing critical values  |
| Type validation           | Ensure numeric correctness       |
| Range validation          | Enforce realistic weather ranges |
| Timestamp validation      | Ensure proper formatting         |
| Freshness validation      | Detect stale/future data         |
| Duplicate detection       | Prevent duplicate inserts        |

---

# 📈 Drift Detection

Drift detection uses Z-score analysis:

z = \frac{|x - \mu|}{\sigma}

Where:

* `x` = current metric mean
* `μ` = historical baseline mean
* `σ` = baseline standard deviation

Severity thresholds:

| Severity | Threshold |
| -------- | --------- |
| LOW      | z ≥ 2.0   |
| MEDIUM   | z ≥ 2.5   |
| HIGH     | z ≥ 3.5   |

---

# ☁️ S3 Archival Structure

```text
raw/<city>/<YYYY>/<MM>/<DD>/<HH>/<event_id>.json

quarantine/<city>/<YYYY>/<MM>/<DD>/<HH>/<event_id>.json
```

---

# 📊 Dashboard Sections

## Overview

* Pipeline health KPIs
* Records processed
* Pass/fail trends
* Recent pipeline runs

## Data Quality & Quarantine

* Validation failure reasons
* Quarantined records
* Quality trends

## Drift Monitoring

* Active alerts
* Z-score monitoring
* Severity distribution
* Auto-resolved alerts

---

# 📈 Example Use Cases

* Data reliability engineering
* Real-time ETL monitoring
* Data quality observability
* Weather analytics pipelines
* MLOps feature monitoring
* Operational analytics systems

---

# 🧠 Key Engineering Concepts Demonstrated

* ETL pipeline orchestration
* Data quality frameworks
* Statistical anomaly detection
* Cloud object storage
* Scheduler-based automation
* Operational monitoring
* Data lineage and replay
* Alert lifecycle management
* Reliability engineering principles

---

# ✅ Future Improvements

* Docker containerization
* Kafka streaming ingestion
* Airflow orchestration
* CI/CD pipeline integration
* Great Expectations integration
* Grafana monitoring
* Slack/email alert notifications
* Multi-source ingestion support

