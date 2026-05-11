"""
warehouse/metrics_logger.py
Logs pipeline run metadata and quality metrics to MySQL.
Run lifecycle:
    1. start_run()     → inserts PARTIAL row, returns run_id (UUID)
    2. [pipeline runs]
    3. log_quality()   → inserts quality metrics row
    4. finish_run()    → updates run row with final status + duration

If the pipeline crashes, log_failed_run() is a convenience wrapper
that calls finish_run() with STATUS_FAILED.
"""

import json
from datetime import timezone

from app.constants import (
    TABLE_PIPELINE_RUNS,
    TABLE_QUALITY_LOG,
    STATUS_SUCCESS,
    STATUS_PARTIAL,
    STATUS_FAILED,
)
from app.logger import get_logger
from app.utils import generate_event_id, utc_now

logger = get_logger(__name__)

def start_run() -> str:
    """
    Creates a new pipeline_runs row at run start.
    Status defaults to PARTIAL — updated to SUCCESS/FAILED by finish_run().
    A row stuck at PARTIAL with no run_end indicates a crashed run.

    Returns run_id (UUID4). Returns the run_id even if the INSERT fails —
    subsequent operations will fail silently on UPDATE 0 rows, but the
    pipeline will continue rather than crashing on a metrics failure.
    """
    from warehouse.db import get_cursor

    run_id    = generate_event_id()
    run_start = utc_now().strftime("%Y-%m-%d %H:%M:%S")

    sql = f"""
        INSERT INTO {TABLE_PIPELINE_RUNS}
            (run_id, run_start, status, total_fetched, total_passed, total_failed)
        VALUES
            (%s, %s, %s, %s, %s, %s)
    """

    try:
        with get_cursor() as cursor:
            cursor.execute(sql, (run_id, run_start, STATUS_PARTIAL, 0, 0, 0))

        logger.info(f"Pipeline run started — run_id={run_id}")
        return run_id

    except Exception as e:
        # CRITICAL: pipeline will run but produce no DB record for this run.
        # The dashboard heartbeat table will be silent for this run.
        logger.critical(
            f"Failed to create pipeline_runs row — "
            f"run_id={run_id} will produce no dashboard record: {e}"
        )
        return run_id

def finish_run(
    run_id:        str,
    status:        str,
    total_fetched: int,
    total_passed:  int,
    total_failed:  int,
    error_message: str | None = None,
) -> bool:
    """
    Updates the pipeline_runs row with final status and duration.
    Duration is computed from the stored run_start vs current UTC time.

    Returns True if updated successfully, False otherwise.
    """
    from warehouse.db import get_cursor
    run_end   = utc_now()
    run_end_s = run_end.strftime("%Y-%m-%d %H:%M:%S")

    sql = f"""
        UPDATE {TABLE_PIPELINE_RUNS}
        SET
            run_end          = %s,
            status           = %s,
            total_fetched    = %s,
            total_passed     = %s,
            total_failed     = %s,
            duration_seconds = %s,
            error_message    = %s
        WHERE run_id = %s
    """

    try:
        # Fetch run_start and compute duration in the same connection as the UPDATE.
        with get_cursor() as cursor:
            cursor.execute(
                f"SELECT run_start FROM {TABLE_PIPELINE_RUNS} WHERE run_id = %s",
                (run_id,)
            )
            row = cursor.fetchone()

            duration = None
            if row and row.get("run_start"):
                start = row["run_start"]
                # MySQL DATETIME has no timezone — treat as UTC explicitly
                # to avoid incorrect duration if system timezone differs.
                if hasattr(start, "replace"):
                    start = start.replace(tzinfo=timezone.utc)
                duration = round(
                    (run_end - start).total_seconds(), 2
                )

            cursor.execute(sql, (
                run_end_s,
                status,
                total_fetched,
                total_passed,
                total_failed,
                duration,
                error_message[:2000] if error_message else None,
                run_id,
            ))

        log_fn = logger.error if status == STATUS_FAILED else logger.info
        log_fn(
            f"Pipeline run finished — run_id={run_id} | "
            f"status={status} | "
            f"fetched={total_fetched} | passed={total_passed} | failed={total_failed} | "
            f"duration={duration}s"
        )
        return True

    except Exception as e:
        logger.error(f"Failed to update pipeline_runs for run_id={run_id}: {e}")
        return False

def log_quality(
    run_id:          str,
    total:           int,
    passed:          int,
    failed:          int,
    failure_summary: dict | None = None,
) -> bool:
    """
    Inserts one quality_log row for this pipeline run.
    quality_score = (passed / total) * 100, capped to 2 decimal places.

    Returns True on success, False on failure.
    """
    from warehouse.db import get_cursor

    quality_score   = round((passed / total * 100), 2) if total > 0 else 0.0
    logged_at       = utc_now().strftime("%Y-%m-%d %H:%M:%S")
    failure_reasons = json.dumps(failure_summary) if failure_summary else None

    sql = f"""
        INSERT INTO {TABLE_QUALITY_LOG}
            (run_id, logged_at, total_records, passed_records,
             failed_records, quality_score, failure_reasons)
        VALUES
            (%s, %s, %s, %s, %s, %s, %s)
    """

    try:
        with get_cursor() as cursor:
            cursor.execute(sql, (
                run_id, logged_at,
                total, passed, failed,
                quality_score, failure_reasons,
            ))

        logger.info(
            f"Quality logged — run_id={run_id} | "
            f"score={quality_score}% | "
            f"passed={passed}/{total} | "
            f"failures={failure_summary or 'none'}"
        )
        return True

    except Exception as e:
        logger.error(f"Failed to write quality_log for run_id={run_id}: {e}")
        return False

def log_failed_run(run_id: str, error_message: str) -> None:
    """
    Convenience wrapper: marks a run as FAILED with the given error.
    Called by run_pipeline.py when the pipeline crashes or aborts early.
    """
    finish_run(
        run_id        = run_id,
        status        = STATUS_FAILED,
        total_fetched = 0,
        total_passed  = 0,
        total_failed  = 0,
        error_message = error_message,
    )
    # finish_run() already logs at ERROR level for FAILED status.
    # No duplicate log needed here.
