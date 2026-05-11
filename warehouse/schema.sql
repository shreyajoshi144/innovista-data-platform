-- ─────────────────────────────────────────────────────────────────────────────
-- InnoVista Data Platform — MySQL Schema
--
-- Prerequisites:
--   MySQL 8.0+ recommended. Minimum 5.7.8 required (for JSON column type).
--   MySQL 8.0+ required for CHECK constraints to be enforced (5.7 parses
--   but silently ignores them).
--
-- HOW TO RUN:
--   mysql -u root -p < warehouse/schema.sql
--
-- Or inside MySQL shell:
--   source warehouse/schema.sql
--
-- IMPORTANT — .env alignment:
--   The database name below is "innovista". Make sure your .env has:
--     MYSQL_DATABASE=innovista
--   If you previously used the default "pulseguard", update .env and
--   re-run this script, or rename: ALTER DATABASE pulseguard RENAME TO innovista;
-- ─────────────────────────────────────────────────────────────────────────────

CREATE DATABASE IF NOT EXISTS innovista
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE innovista;

-- ─────────────────────────────────────────────────────────────────────────────
-- TABLE 1: clean_weather_events
-- Stores only validated, trusted weather records.
-- Every row here has passed all quality checks.
-- This is what drift detection and dashboard analytics query against.
-- All weather fields are NOT NULL — the validation layer guarantees this
-- before any record reaches the loader. The schema constraint acts as a
-- final safety net: any record that somehow slips past with a null value
-- will be rejected here and logged as a loader failure.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS clean_weather_events (
    id                BIGINT          NOT NULL AUTO_INCREMENT,
    event_id          VARCHAR(36)     NOT NULL,          -- UUID from normalizer
    source            VARCHAR(50)     NOT NULL,          -- "open_meteo"
    city              VARCHAR(100)    NOT NULL,
    latitude          DECIMAL(9, 6)   NOT NULL,
    longitude         DECIMAL(9, 6)   NOT NULL,
    event_timestamp   DATETIME        NOT NULL,          -- when weather was recorded (UTC)
    temperature       DECIMAL(6, 2)   NOT NULL,          -- °C  [-50, 60]
    humidity          DECIMAL(6, 2)   NOT NULL,          -- %   [0, 100]
    wind_speed        DECIMAL(7, 2)   NOT NULL,          -- km/h [0, 150]
    pressure          DECIMAL(8, 2)   NOT NULL,          -- hPa [800, 1200]
    precipitation     DECIMAL(7, 2)   NOT NULL,          -- mm  [0, ∞)
    ingestion_time    DATETIME        NOT NULL,          -- when pipeline received it (UTC)

    PRIMARY KEY (id),
    UNIQUE KEY uq_event_id (event_id),

    INDEX idx_city            (city),
    INDEX idx_event_timestamp (event_timestamp),
    INDEX idx_city_timestamp  (city, event_timestamp),   -- used by drift baseline queries
    INDEX idx_ingestion_time  (ingestion_time),

    -- Range guards: mirror the validation layer rules.
    -- MySQL 8.0+ enforces these; 5.7 parses but ignores them silently.
    CONSTRAINT chk_temperature  CHECK (temperature  BETWEEN -50.00 AND  60.00),
    CONSTRAINT chk_humidity     CHECK (humidity     BETWEEN   0.00 AND 100.00),
    CONSTRAINT chk_wind_speed   CHECK (wind_speed   BETWEEN   0.00 AND 150.00),
    CONSTRAINT chk_pressure     CHECK (pressure     BETWEEN 800.00 AND 1200.00),
    CONSTRAINT chk_precipitation CHECK (precipitation >= 0.00)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ─────────────────────────────────────────────────────────────────────────────
-- TABLE 2: pipeline_runs
-- One row per pipeline execution — the heartbeat table.
-- A row stuck at status=PARTIAL with run_end=NULL indicates a crashed run.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS pipeline_runs (
    id                BIGINT          NOT NULL AUTO_INCREMENT,
    run_id            VARCHAR(36)     NOT NULL,          -- UUID for this run
    run_start         DATETIME        NOT NULL,
    run_end           DATETIME,                          -- NULL until run finishes
    status            ENUM(
                          'SUCCESS',                     -- all records passed, no errors
                          'PARTIAL',                     -- some records failed, pipeline continued
                          'FAILED'                       -- pipeline crashed entirely
                      )               NOT NULL DEFAULT 'PARTIAL',
    total_fetched     INT             NOT NULL DEFAULT 0,
    total_passed      INT             NOT NULL DEFAULT 0,
    total_failed      INT             NOT NULL DEFAULT 0,
    duration_seconds  DECIMAL(8, 2),                    -- computed at run end
    error_message     TEXT,                              -- NULL unless status=FAILED

    PRIMARY KEY (id),
    UNIQUE KEY uq_run_id (run_id),
    INDEX idx_run_start (run_start),
    INDEX idx_status    (status),

    CONSTRAINT chk_run_counts CHECK (
        total_fetched >= 0
        AND total_passed >= 0
        AND total_failed >= 0
        AND total_passed + total_failed <= total_fetched
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ─────────────────────────────────────────────────────────────────────────────
-- TABLE 3: quality_log
-- Aggregated quality metrics per pipeline run.
-- Requires MySQL 5.7.8+ for the JSON column type.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS quality_log (
    id                BIGINT          NOT NULL AUTO_INCREMENT,
    run_id            VARCHAR(36)     NOT NULL,          -- references pipeline_runs.run_id
    logged_at         DATETIME        NOT NULL,
    total_records     INT             NOT NULL DEFAULT 0,
    passed_records    INT             NOT NULL DEFAULT 0,
    failed_records    INT             NOT NULL DEFAULT 0,
    quality_score     DECIMAL(5, 2)   NOT NULL DEFAULT 0.00,  -- passed/total * 100
    failure_reasons   JSON,           -- e.g. {"null_critical_field": 2, "invalid_range_temperature": 1}

    PRIMARY KEY (id),
    INDEX idx_run_id    (run_id),
    INDEX idx_logged_at (logged_at),

    CONSTRAINT chk_quality_score   CHECK (quality_score   BETWEEN 0.00 AND 100.00),
    CONSTRAINT chk_quality_records CHECK (
        total_records  >= 0
        AND passed_records >= 0
        AND failed_records >= 0
        AND passed_records + failed_records <= total_records
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ─────────────────────────────────────────────────────────────────────────────
-- TABLE 4: quarantine_log
-- One row per failed record — what failed, why, and where it went in S3.
-- Enables full auditability: S3 quarantine/ path links to the raw payload.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS quarantine_log (
    id                BIGINT          NOT NULL AUTO_INCREMENT,
    event_id          VARCHAR(36),                       -- may be NULL if event_id itself failed
    run_id            VARCHAR(36)     NOT NULL,          -- references pipeline_runs.run_id
    city              VARCHAR(100),
    event_timestamp   DATETIME,                          -- NULL if timestamp was unparseable
    failure_reason    VARCHAR(100)    NOT NULL,          -- e.g. "invalid_range_temperature"
    failure_detail    TEXT,                              -- e.g. "temperature=150.0 exceeds max 60.0"
    quarantined_at    DATETIME        NOT NULL,
    s3_quarantine_key VARCHAR(500),                      -- full S3 path to quarantined payload

    PRIMARY KEY (id),
    INDEX idx_run_id         (run_id),
    INDEX idx_city           (city),
    INDEX idx_failure_reason (failure_reason),
    INDEX idx_quarantined_at (quarantined_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ─────────────────────────────────────────────────────────────────────────────
-- TABLE 5: drift_alerts
-- One row per detected drift event — per city, per metric.
-- resolved=0 = active alert, resolved=1 = normalised.
--
-- resolved_at records exactly when the alert was auto-resolved, enabling
-- mean-time-to-resolution (MTTR) analytics on drift events.
--
-- Deduplication note:
--   MySQL does not support partial unique indexes (e.g. UNIQUE WHERE resolved=0).
--   Duplicate active alerts for the same city+metric are prevented at the
--   application layer in drift/alert_logger.py — not at the schema level.
--   This is the correct approach given MySQL's constraint limitations.
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS drift_alerts (
    id                BIGINT          NOT NULL AUTO_INCREMENT,
    detected_at       DATETIME        NOT NULL,
    city              VARCHAR(100)    NOT NULL,
    metric_name       VARCHAR(50)     NOT NULL,          -- "temperature", "humidity", etc.
    baseline_mean     DECIMAL(10, 4)  NOT NULL,          -- 7-day historical mean
    baseline_std      DECIMAL(10, 4)  NOT NULL,          -- 7-day standard deviation
    current_mean      DECIMAL(10, 4)  NOT NULL,          -- last-hour mean
    z_score           DECIMAL(8, 4)   NOT NULL,          -- |current - baseline| / std
    severity          ENUM(
                          'LOW',                         -- z >= 2.0
                          'MEDIUM',                      -- z >= 2.5
                          'HIGH'                         -- z >= 3.5
                      )               NOT NULL,
    resolved          TINYINT(1)      NOT NULL DEFAULT 0, -- 0 = active, 1 = resolved
    resolved_at       DATETIME        NULL DEFAULT NULL,  -- when auto-resolve fired; NULL = still active

    PRIMARY KEY (id),
    INDEX idx_city        (city),
    INDEX idx_metric      (metric_name),
    INDEX idx_detected_at (detected_at),
    INDEX idx_severity    (severity),
    INDEX idx_resolved    (resolved),
    INDEX idx_city_metric (city, metric_name),           -- drift queries always filter by both
    INDEX idx_resolved_at (resolved_at),                 -- MTTR analytics

    CONSTRAINT chk_z_score     CHECK (z_score >= 0),
    CONSTRAINT chk_resolved_at CHECK (
        -- resolved_at must be NULL when active, and set only when resolved
        (resolved = 0 AND resolved_at IS NULL)
        OR (resolved = 1 AND resolved_at IS NOT NULL)
    )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;