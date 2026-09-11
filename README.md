# InnoVista

## AI-assisted data reliability platform

InnoVista is a production-style data engineering project that ingests live weather data, validates and monitors it, stores trusted records in a relational warehouse, and provides an AI-assisted investigation layer for diagnosing pipeline and data-quality problems.

The platform currently ingests weather data for 20 Indian cities from the Open-Meteo API.

The deterministic pipeline is intentionally independent of AI:

```text
Fetch → Normalize → Validate → Quarantine or Load → Monitor → Detect Drift
```

The AI layer sits on top of this pipeline as an investigation assistant. It does not generate SQL, write to the database, or have unrestricted access to the system.

Instead, it can investigate real pipeline state through a small set of whitelisted, read-only tools.

> **InnoVista treats AI as an interface for investigating an existing engineering system—not as a replacement for the deterministic pipeline underneath it.**

---

## The problem

A pipeline can fail in ways that are not immediately obvious.

An engineer may see:

* A sudden increase in validation failures
* A growing quarantine queue
* Missing or delayed data
* A metric drifting away from its historical baseline
* A pipeline run completing successfully while producing poor-quality data

Finding the reason often requires manually checking several sources:

```text
Pipeline runs
      ↓
Validation logs
      ↓
Quarantined records
      ↓
Warehouse metrics
      ↓
Drift alerts
      ↓
Historical baselines
```

InnoVista builds these signals into one pipeline and allows an engineer to investigate them through controlled AI tool calls.

The AI does not receive unrestricted database access. It gathers evidence through existing, tested read-only functions.

#Demo Visuals 

<img width="1470" height="956" alt="Screenshot 2026-09-11 at 10 44 51 AM" src="https://github.com/user-attachments/assets/d527f034-77bf-4f44-ad06-f330141de8ca" />
<img width="1470" height="956" alt="Screenshot 2026-09-11 at 10 45 00 AM" src="https://github.com/user-attachments/assets/0bd29b1a-4db3-4d8b-948d-5c44dca44c0c" />

---

# Architecture

## Deterministic data pipeline

The core pipeline works without an AI API key.

```mermaid
flowchart TD

    A[Open-Meteo API]
        --> B[Python Fetcher]

    B --> C[Optional Raw Archive in S3]
    B --> D[Normalization]

    D --> E[Validation Engine]

    E -->|Failed| F[Quarantine]

    F --> G[MySQL Quarantine Log]
    F --> H[Optional S3 Quarantine Archive]

    E -->|Passed| I[Clean Weather Events]

    I --> J[(MySQL Warehouse)]

    J --> K[Pipeline and Quality Metrics]
    J --> L[Drift Detection]

    L --> M[Drift Alerts]

    K --> N[Streamlit Dashboard]
    M --> N
```

Every decision in this pipeline is made through deterministic Python code.

The AI layer is not required for:

* Ingestion
* Validation
* Quarantine
* Warehouse loading
* Metrics
* Drift detection
* Dashboard monitoring

This separation is deliberate.

---

# AI Investigation Layer

The AI component is designed to investigate the pipeline rather than directly control it.

```mermaid
flowchart TD

    U[Engineer]
        --> Q[Investigation Question]

    Q --> A[Investigation Agent]

    A --> D{What evidence is needed?}

    D --> T1[Pipeline Status Tool]
    D --> T2[Recent Pipeline Runs Tool]
    D --> T3[Validation Failure Summary Tool]
    D --> T4[Quarantine Summary Tool]
    D --> T5[Recent Quarantined Records Tool]
    D --> T6[Active Drift Alerts Tool]
    D --> T7[Metric History Tool]
    D --> T8[Metric Baseline Tool]

    T1 --> W[Existing Read-Only Query Layer]
    T2 --> W
    T3 --> W
    T4 --> W
    T5 --> W
    T6 --> W
    T7 --> W
    T8 --> W

    W --> DB[(MySQL)]

    DB --> E[Structured Evidence]

    E --> A

    A --> R[Investigation Report]

    R --> O[Observation]
    R --> EV[Evidence]
    R --> H[Hypothesis]
    R --> L[Limitation]
    R --> N[Next Step]
```

The agent can perform multi-step investigation.

Its workflow is:

```text
Question
   ↓
Determine required evidence
   ↓
Call an approved tool
   ↓
Receive structured results
   ↓
Decide whether additional evidence is required
   ↓
Repeat if necessary
   ↓
Produce a structured investigation report
```

The model never queries MySQL directly.

---

# Controlled AI Tool Access

The AI investigation layer currently exposes eight controlled, read-only tools:

* `get_pipeline_status()`
* `get_recent_pipeline_runs()`
* `get_validation_failure_summary()`
* `get_quarantine_summary()`
* `get_recent_quarantined_records()`
* `get_active_drift_alerts()`
* `get_metric_history()`
* `get_metric_baseline()`

Each tool wraps an existing query or calculation already used by the application.

The model therefore operates on this boundary:

```mermaid
flowchart LR

    LLM[LLM Agent]

    LLM -->|Allowed| TOOLS[Whitelisted Read-Only Tools]

    TOOLS --> QUERY[Existing Query and Baseline Logic]

    QUERY --> DB[(MySQL)]

    LLM -.->|Not Allowed| SQL[Direct SQL]
    LLM -.->|Not Allowed| WRITE[Database Writes]
    LLM -.->|Not Allowed| SCHEMA[Arbitrary Schema Access]
```

This design provides the AI layer with useful evidence while limiting the actions it can perform.

---

# Investigation Output

Every investigation follows a fixed five-part structure:

## Observation

What the available data directly shows.

## Evidence

The specific pipeline, validation, quarantine, or drift information supporting the observation.

## Hypothesis

A possible explanation based on the evidence.

## Limitation

What the available data cannot establish.

## Next Step

A practical action or investigation that could provide additional evidence.

This distinction is important.

```text
Observed Symptom
      ≠
Confirmed Root Cause
```

For example, a validation failure pattern may show that timestamps are stale without proving whether the root cause is:

* The upstream API
* Network delay
* Ingestion timing
* A pipeline configuration problem

The investigation report is designed to keep that distinction explicit.

---

# Data Ingestion

InnoVista retrieves live weather data through the Open-Meteo REST API.

The ingestion layer includes:

* HTTP requests
* Request timeouts
* Retry handling
* Backoff
* API response parsing
* Normalization into an internal event schema

```mermaid
sequenceDiagram

    participant P as Pipeline
    participant API as Open-Meteo API
    participant N as Normalizer
    participant V as Validation Engine
    participant DB as MySQL

    P->>API: Request weather data

    alt Successful response
        API-->>P: Raw weather payload
        P->>N: Normalize response
        N->>V: Validate event

        alt Validation passed
            V->>DB: Load clean record
        else Validation failed
            V->>DB: Log quarantined record
        end

    else Request failure
        API-->>P: Error or timeout
        P->>P: Retry with backoff
    end
```

---

# Data Validation

Validation is implemented as deterministic Python rules.

The validation layer contains six independent, testable rule functions.

Records can pass through the pipeline or be quarantined with reason information.

```mermaid
flowchart TD

    A[Normalized Weather Event]

    A --> B[Validation Rule 1]
    B --> C[Validation Rule 2]
    C --> D[Validation Rule 3]
    D --> E[Validation Rule 4]
    E --> F[Validation Rule 5]
    F --> G[Validation Rule 6]

    G --> H{Valid?}

    H -->|Yes| I[Clean Dataset]
    H -->|No| J[Quarantine Record]

    J --> K[Reason Codes]
    J --> L[Quarantine Log]
```

The validation system is separate from the AI layer.

An LLM does not decide whether a record passes validation.

---

# Quarantine and Data Quality Monitoring

Failed records are separated from trusted records.

The quarantine flow allows the pipeline to preserve problematic data for investigation rather than silently discarding it.

```text
Invalid Record
      ↓
Validation Failure
      ↓
Reason Code
      ↓
Quarantine Log
      ↓
Optional S3 Archive
      ↓
Dashboard / AI Investigation
```

This makes data-quality failures observable after ingestion.

---

# Duplicate Detection

InnoVista uses content-based duplicate detection.

A fresh event UUID alone is not sufficient because restarting a pipeline can cause the same API response to be processed again with a new identifier.

Duplicate checks therefore consider event characteristics including:

```text
City
+
Event Timestamp
+
Temperature
+
Humidity
```

This approach is designed to detect repeated processing of the same event rather than relying only on generated identifiers.

The duplicate-check behavior is also intentionally separated from record quarantine:

* If the duplicate-check query fails, the pipeline prefers a possible duplicate over unnecessarily losing a valid record.
* MySQL constraints remain an additional persistence-level safety mechanism.

---

# MySQL Warehouse

Trusted records and operational metadata are stored in MySQL.

The warehouse schema contains five primary tables:

* `clean_weather_events`
* `pipeline_runs`
* `quality_log`
* `quarantine_log`
* `drift_alerts`

```mermaid
erDiagram

    PIPELINE_RUNS ||--o{ QUALITY_LOG : produces
    PIPELINE_RUNS ||--o{ CLEAN_WEATHER_EVENTS : loads
    PIPELINE_RUNS ||--o{ QUARANTINE_LOG : quarantines

    CLEAN_WEATHER_EVENTS ||--o{ DRIFT_ALERTS : monitored_for

    PIPELINE_RUNS {
        string run_id
        datetime started_at
        datetime completed_at
    }

    CLEAN_WEATHER_EVENTS {
        string event_id
        string city
        datetime event_timestamp
    }

    QUALITY_LOG {
        string run_id
        string metric_name
        string metric_value
    }

    QUARANTINE_LOG {
        string record_id
        string reason_code
    }

    DRIFT_ALERTS {
        string alert_id
        string city
        string metric
        string severity
    }
```

The schema and indexes are designed around the operational queries used by the pipeline, dashboard, and AI investigation layer.

---

# Drift Detection

InnoVista monitors selected metrics against a rolling seven-day baseline.

The drift process:

```mermaid
flowchart LR

    A[Clean Historical Events]

    A --> B[Group by City and Metric]

    B --> C[Rolling 7-Day Baseline]

    C --> D[Mean]
    C --> E[Standard Deviation]

    F[New Observation]
        --> G[Z-Score Calculation]

    D --> G
    E --> G

    G --> H{Drift Threshold Exceeded?}

    H -->|No| I[No Alert]

    H -->|Yes| J[Classify Severity]

    J --> K[Persist Drift Alert]

    K --> L[Dashboard]
    K --> M[AI Investigation]
```

Drift is treated as a statistical signal rather than proof that a data source is broken.

An alert indicates that a metric differs significantly from its recent baseline and may require investigation.

---

# Drift Query Safety

Metric names cannot be safely parameterized in the same way as ordinary SQL values.

For this reason, metrics used by drift detection are selected from an explicit whitelist.

The same approach is used by the AI tool layer.

Arguments such as city and metric are validated against controlled values before the application constructs or executes the corresponding read query.

This prevents an LLM tool call from becoming an unrestricted query interface.

---

# Dashboard

InnoVista includes a four-page Streamlit monitoring console.

## Overview

Pipeline and system-level monitoring.

## Data Quality & Quarantine

Validation outcomes and quarantined records.

## Drift Monitoring

Historical metrics and active drift alerts.

## AI Investigation

Natural-language investigation of pipeline and data-quality problems using the controlled agent workflow.

```mermaid
flowchart LR

    D[Streamlit Dashboard]

    D --> O[Overview]
    D --> Q[Data Quality]
    D --> DR[Drift Monitoring]
    D --> AI[AI Investigation]

    O --> DB[(MySQL)]
    Q --> DB
    DR --> DB

    AI --> TOOLS[Read-Only Tool Layer]
    TOOLS --> DB
```

---

# Technology Stack

| Area            | Technology                    | Purpose                                    |
| --------------- | ----------------------------- | ------------------------------------------ |
| Language        | Python                        | Pipeline and application logic             |
| Data Source     | Open-Meteo REST API           | Live weather ingestion                     |
| Validation      | Pure Python                   | Deterministic data-quality rules           |
| Database        | MySQL 8.0                     | Clean data and operational metadata        |
| Cloud Storage   | AWS S3 + boto3                | Optional raw and quarantine archival       |
| Drift Detection | Statistical z-score analysis  | Monitoring against rolling baselines       |
| Scheduling      | `schedule`                    | Lightweight in-process pipeline scheduling |
| Dashboard       | Streamlit                     | Operational monitoring interface           |
| Data Analysis   | pandas                        | Data processing                            |
| Visualization   | matplotlib                    | Dashboard visualizations                   |
| Visualization   | seaborn                       | Dashboard visualizations                   |
| AI              | Anthropic Claude Messages API | Investigation agent                        |
| AI Control      | Tool use / structured schemas | Controlled evidence retrieval              |
| Testing         | pytest                        | Unit and integration testing               |

---

# Project Structure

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
│   ├── rules.py
│   ├── validator.py
│   ├── duplicate_check.py
│   └── quarantine.py
│
├── drift/
│   ├── baseline.py
│   ├── detector.py
│   └── alert_logger.py
│
├── warehouse/
│   ├── schema.sql
│   ├── db.py
│   ├── loader.py
│   ├── metrics_logger.py
│   └── queries.py
│
├── ai/
│   ├── llm_client.py
│   ├── tools.py
│   ├── prompts.py
│   ├── agent.py
│   ├── schemas.py
│   └── errors.py
│
├── pipeline/
│   ├── main.py
│   └── run_pipeline.py
│
├── dashboard/
│   └── streamlit_app.py
│
├── tests/
│
├── requirements.txt
├── .env.example
└── README.md
```

---

# Testing

The project includes:

* **67 offline unit tests**
* Integration smoke tests

The offline tests cover areas including:

* Validation rules
* Duplicate detection
* Drift calculations
* Baseline calculations
* AI tool behavior
* Agent-layer logic

These tests are designed to run without requiring:

* A database connection
* An API key
* Network access

Integration smoke tests exercise the pipeline against its runtime dependencies.

---

# Getting Started

## Prerequisites

* Python 3.11+
* MySQL 8.0+
* Optional AWS account and S3 bucket for archival
* Optional Anthropic API key for AI Investigation

The deterministic pipeline does not require the AI API key.

---

## 1. Clone the repository

```bash
git clone <your-repository-url> innovista
cd innovista
```

---

## 2. Create and activate a virtual environment

```bash
python -m venv venv
```

### macOS / Linux

```bash
source venv/bin/activate
```

### Windows

```bash
venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

---

## 3. Configure the environment

```bash
cp .env.example .env
```

Configure MySQL at minimum:

```env
MYSQL_USER=your_mysql_user
MYSQL_PASSWORD=your_mysql_password
```

S3 and AI configuration are optional.

To enable AI Investigation:

```env
ANTHROPIC_API_KEY=your_api_key
```

If the AI key is not configured, the deterministic pipeline and dashboard remain usable.

---

## 4. Create the database schema

```bash
mysql -u root -p < warehouse/schema.sql
```

This creates the InnoVista database and its warehouse tables.

---

## 5. Run the pipeline

```bash
python pipeline/main.py
```

The application performs startup checks and then runs the pipeline.

The scheduler continues to run according to `POLL_INTERVAL_SECONDS`.

---

## 6. Run the dashboard

```bash
streamlit run dashboard/streamlit_app.py
```

The Streamlit console provides access to pipeline, quality, drift, and AI investigation views.

---

## 7. Run tests

### Offline tests

```bash
pytest tests/test_validation.py tests/test_drift.py tests/test_ai.py -v
```

### Integration smoke tests

```bash
pytest tests/test_pipeline.py -v -s
```

Integration tests require the corresponding runtime dependencies.

---

# Design Decisions

## The deterministic pipeline comes first

The pipeline was designed to work completely without AI.

```text
Pipeline reliability
        ↓
Validation
        ↓
Warehouse
        ↓
Monitoring
        ↓
Drift detection
        ↓
Optional AI investigation
```

This prevents an external LLM dependency from becoming part of the core data-processing path.

---

## The AI agent investigates but does not control

The AI layer cannot:

* Write SQL
* Execute arbitrary SQL
* Modify the warehouse
* Write pipeline records
* Change validation rules
* Bypass controlled query functions

It can only call approved functions that return structured evidence.

---

## Observations and hypotheses are separated

The investigation format distinguishes:

```text
What the data shows
        ↓
Observation

What might explain it
        ↓
Hypothesis
```

The model is also required to state limitations when the available evidence cannot establish a root cause.

---

## AI configuration is optional

The AI client is configured so that the application can start without an AI API key.

The absence of an LLM configuration should not prevent:

* Pipeline ingestion
* Validation
* Warehouse loading
* Drift monitoring
* Dashboard operation

The AI Investigation feature becomes available only when the corresponding configuration is present.

---

# What I Would Build Next

Potential next steps include:

* Moving from the in-process scheduler to Airflow or Dagster
* Adding another data source with a different schema
* Supporting time-window comparison as an AI investigation tool
* Allowing the agent to request additional dashboard visualizations through controlled application logic
* Adding integration-test markers
* Adding a CI workflow that runs offline tests on every push

These are future improvements rather than current claims.

---

# Why This Project Is Different

Many portfolio projects add an LLM directly on top of data and call it an AI system.

InnoVista takes a different approach.

The engineering system exists first:

```text
Live Data
    ↓
Deterministic Pipeline
    ↓
Validation
    ↓
Quarantine
    ↓
Warehouse
    ↓
Quality Monitoring
    ↓
Drift Detection
```

The AI layer then investigates that system through controlled access:

```text
Engineer Question
    ↓
Investigation Agent
    ↓
Whitelisted Read-Only Tools
    ↓
Real Pipeline Evidence
    ↓
Observation + Evidence + Hypothesis + Limitation + Next Step
```

The result is an AI-assisted engineering workflow where the model can reason over real system evidence without receiving unrestricted control over the underlying data infrastructure.

---

## Project Summary

InnoVista demonstrates an end-to-end data engineering workflow combining:

* Live API ingestion
* Data normalization
* Deterministic validation
* Content-based duplicate detection
* Quarantine handling
* MySQL warehousing
* Optional cloud archival
* Pipeline quality monitoring
* Statistical drift detection
* Streamlit operational monitoring
* Controlled LLM tool calling
* Multi-step AI investigation
* Read-only database access for AI
* Structured investigation reports
* Offline unit testing and integration smoke testing

> **The central idea behind InnoVista is simple: make the data pipeline deterministic and observable first, then give AI controlled access to investigate what the system is already measuring.**

---

