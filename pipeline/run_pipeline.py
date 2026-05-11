"""
pipeline/run_pipeline.py
Single pipeline run — fetch → normalize → validate → load → drift.

S3 archival is optional:
- if AWS is configured, raw/quarantine payloads are archived to S3
- if AWS is not configured, the pipeline runs fully in MySQL/local mode

Run status is based on actual pipeline processing outcomes:
- SUCCESS  — records processed with no validation/load failures
- PARTIAL  — some records failed validation or warehouse loading
- FAILED   — pipeline crashed or produced no processable events

Step map (12 steps, matching pipeline_runs heartbeat contract):
    1.  Fetch              — HTTP GET for each city, retry on failure
    2.  Archive raw (S3)   — write raw payloads before any processing
    3.  Normalize          — raw JSON → internal event schema
    4.  Validate           — 7 sequential quality rules per event
    5.  Load clean         — INSERT IGNORE into clean_weather_events
    6.  Quarantine         — write failed events to S3 + quarantine_log
    7.  Log quality        — aggregated pass/fail counts to quality_log
    8.  Drift detection    — Z-score per city+metric vs 7-day baseline
    9.  Log drift alerts   — insert new alerts into drift_alerts
    10. Auto-resolve       — mark alerts that normalised back below threshold
    11. Determine status   — SUCCESS / PARTIAL based on failure counts
    12. Finalise run       — write run_end, duration to pipeline_runs

Failure safety:
    run_id is created before the try block. A try/finally guarantees that
    finish_run (or log_failed_run) is always called — even on KeyboardInterrupt
    or SystemExit — so no pipeline_runs row is ever left dangling with
    run_end=NULL after the process exits.
"""

from app.logger import get_logger
from app.constants import STATUS_SUCCESS, STATUS_PARTIAL, STATUS_FAILED, SOURCE_NAME

logger = get_logger(__name__)


def run_once() -> dict:
    # ── Why are imports deferred inside this function? ────────────────────────
    # All heavy imports (warehouse, ingestion, validation, drift) are placed
    # here rather than at the module top. This prevents circular import errors
    # that arise from the shared app.constants / app.logger layer being imported
    # by multiple sub-packages simultaneously at module load time.
    # Each sub-package is imported exactly once by Python's module cache, so
    # there is no runtime performance cost to this pattern.
    from warehouse.metrics_logger import start_run, finish_run, log_quality, log_failed_run
    from ingestion.fetch_api       import fetch_all_cities
    from ingestion.normalizer      import normalize_all
    from ingestion.s3_writer       import write_raw_batch
    from validation.validator      import validate_batch
    from warehouse.loader          import load_clean_batch
    from validation.quarantine     import quarantine_batch
    from drift.detector            import detect_all_drift
    from drift.alert_logger        import log_drift_alerts, run_auto_resolve

    run_id        = start_run()
    _run_finished = False   # tracks whether finish_run / log_failed_run was called

    logger.info(f"═══ Pipeline run started — run_id={run_id} ═══")

    try:
        # ── Step 1: Fetch ─────────────────────────────────────────────────────
        fetch_results = fetch_all_cities()

        if not fetch_results:
            logger.error("All city fetches failed — no data to process")
            log_failed_run(run_id, "All API fetches failed")
            _run_finished = True
            return _summary(
                run_id, STATUS_FAILED, 0, 0, 0, 0,
                error="All API fetches failed"
            )

        # ── Step 2: Archive raw payloads (optional S3 layer) ──────────────────
        raw_result   = write_raw_batch(fetch_results)
        raw_uploaded = raw_result.get("uploaded", 0)
        raw_failed   = raw_result.get("failed",   0)
        total_raw    = raw_uploaded + raw_failed

        if total_raw > 0 and raw_failed > 0:
            logger.warning(
                f"Raw archival incomplete — {raw_failed}/{total_raw} uploads failed. "
                f"Pipeline continuing with MySQL as the required operational layer."
            )
        elif total_raw == 0:
            logger.info("Raw archival skipped — running in local mode or no records to archive")

        # ── Step 3: Normalize ──────────────────────────────────────────────────
        events = normalize_all(fetch_results)

        if not events:
            logger.error("Normalization produced no events")
            log_failed_run(run_id, "Normalization produced no events")
            _run_finished = True
            return _summary(
                run_id, STATUS_FAILED, 0, 0, 0, 0,
                raw_uploaded=raw_uploaded,
                raw_failed=raw_failed,
                error="Normalization produced no events",
            )

        total_fetched = len(events)

        # ── Step 4: Validate ───────────────────────────────────────────────────
        val_result    = validate_batch(events)
        passed_events = val_result["passed"]
        failed_results = val_result["failed"]
        total_passed  = val_result["pass_count"]
        total_failed  = val_result["fail_count"]

        # ── Step 5: Load clean records ─────────────────────────────────────────
        load_failures = 0
        if passed_events:
            load_result   = load_clean_batch(passed_events)
            load_failures = load_result.get("failed", 0)

            if load_failures > 0:
                logger.warning(
                    f"Warehouse load incomplete — "
                    f"{load_failures}/{len(passed_events)} inserts failed."
                )

        # ── Step 6: Quarantine failed records ──────────────────────────────────
        if failed_results:
            q_result = quarantine_batch(failed_results, run_id)
            if q_result.get("s3_ok", 0) < len(failed_results):
                logger.info(
                    f"Quarantine archival incomplete — "
                    f"{len(failed_results) - q_result.get('s3_ok', 0)} "
                    f"S3 archive writes skipped or failed."
                )

        # ── Step 7: Log quality metrics ────────────────────────────────────────
        log_quality(
            run_id=run_id,
            total=val_result["total"],
            passed=total_passed,
            failed=total_failed,
            failure_summary=val_result["failure_summary"],
        )

        # ── Step 8: Drift detection ────────────────────────────────────────────
        drift_alerts = detect_all_drift()

        # ── Step 9: Log drift alerts ───────────────────────────────────────────
        log_drift_alerts(drift_alerts)

        # ── Step 10: Auto-resolve normalised alerts ────────────────────────────
        run_auto_resolve(drift_alerts)

        # ── Step 11: Determine final status ───────────────────────────────────
        has_any_failure = total_failed > 0 or load_failures > 0
        status = STATUS_PARTIAL if has_any_failure else STATUS_SUCCESS

        # ── Step 12: Finalise run record ───────────────────────────────────────
        finish_run(
            run_id=run_id,
            status=status,
            total_fetched=total_fetched,
            total_passed=total_passed,
            total_failed=total_failed,
        )
        _run_finished = True

        logger.info(
            f"═══ Pipeline run complete — "
            f"status={status} | "
            f"passed={total_passed}/{total_fetched} | "
            f"drift_alerts={len(drift_alerts)} ═══"
        )

        return _summary(
            run_id,
            status,
            total_fetched,
            total_passed,
            total_failed,
            len(drift_alerts),
            raw_uploaded=raw_uploaded,
            raw_failed=raw_failed,
        )

    except Exception as e:
        error_msg = str(e)
        logger.exception(f"Pipeline run FAILED — run_id={run_id}: {error_msg}")
        if not _run_finished:
            log_failed_run(run_id, error_msg)
            _run_finished = True
        return _summary(
            run_id, STATUS_FAILED, 0, 0, 0, 0, error=error_msg
        )

    finally:
        # Safety net for non-Exception exits (KeyboardInterrupt, SystemExit,
        # or any BaseException subclass that bypasses the except block above).
        # Without this, a Ctrl-C mid-run leaves the pipeline_runs row with
        # run_end=NULL, which the dashboard correctly reads as a crashed run —
        # but the status stays PARTIAL indefinitely rather than being marked FAILED.
        if not _run_finished:
            try:
                log_failed_run(run_id, "Pipeline terminated unexpectedly")
            except Exception:
                pass  # Nothing more we can do at this point


def _summary(
    run_id:        str,
    status:        str,
    total_fetched: int,
    total_passed:  int,
    total_failed:  int,
    drift_alerts:  int,
    raw_uploaded:  int = 0,
    raw_failed:    int = 0,
    error:         str | None = None,
) -> dict:
    return {
        "run_id":        run_id,
        "source":        SOURCE_NAME,
        "status":        status,
        "total_fetched": total_fetched,
        "total_passed":  total_passed,
        "total_failed":  total_failed,
        "drift_alerts":  drift_alerts,
        "raw_uploaded":  raw_uploaded,
        "raw_failed":    raw_failed,
        "error":         error,
    }
