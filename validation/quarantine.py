"""
validation/quarantine.py
Handles quarantine operations for failed records.
When a record fails validation it goes to:
    1. MySQL quarantine_log      — required metadata for dashboard + audit trail
    2. AWS S3 quarantine prefix  — optional full-payload archive for cloud-enabled deployments
MySQL is the required operational store.
S3 is an optional archive layer used when AWS is configured.
"""
from app.logger import get_logger
from app.utils import utc_now, parse_iso_datetime
from app.constants import TABLE_QUARANTINE_LOG
from ingestion.s3_writer import write_quarantine
logger = get_logger(__name__)

_MAX_DETAIL_LENGTH = 5000

def _log_to_mysql(
    event: dict,
    run_id: str,
    reason: str,
    detail: str,
    s3_key: str | None,
) -> bool:
    """
    Inserts one row into quarantine_log.
    Returns True on success, False on failure.
    """
    from warehouse.db import get_cursor

    city = event.get("city")
    event_id = event.get("event_id")

    raw_ts = event.get("event_timestamp")
    event_ts = None
    if raw_ts:
        try:
            event_ts = parse_iso_datetime(str(raw_ts)).strftime("%Y-%m-%d %H:%M:%S")
        except (ValueError, TypeError):
            pass

    sql = f"""
        INSERT INTO {TABLE_QUARANTINE_LOG}
            (event_id, run_id, city, event_timestamp,
             failure_reason, failure_detail, quarantined_at, s3_quarantine_key)
        VALUES
            (%s, %s, %s, %s, %s, %s, %s, %s)
    """

    params = (
        event_id,
        run_id,
        city,
        event_ts,
        reason,
        detail[:_MAX_DETAIL_LENGTH] if detail else None,
        utc_now().strftime("%Y-%m-%d %H:%M:%S"),
        s3_key,
    )

    try:
        with get_cursor() as cursor:
            cursor.execute(sql, params)
        return True
    except Exception as e:
        logger.error(f"Failed to log quarantine record to MySQL for {city}: {e}")
        return False

def quarantine_event(validation_result: dict, run_id: str) -> dict:

    event = validation_result.get("event", {})
    reason = validation_result.get("primary_reason") or "unknown"
    detail = validation_result.get("detail") or ""
    city = event.get("city", "unknown")

    s3_key = write_quarantine(event, reason, detail)
    s3_ok = s3_key is not None

    mysql_ok = _log_to_mysql(event, run_id, reason, detail, s3_key)

    if s3_ok:
        logger.info(f"Quarantine archive stored in S3 for {city}: {s3_key}")
    else:
        logger.info(f"S3 quarantine archive skipped for {city} — running in local mode or S3 unavailable")

    if not mysql_ok:
        logger.error(f"MySQL quarantine log failed for {city}")

    return {"s3_ok": s3_ok, "mysql_ok": mysql_ok, "s3_key": s3_key}

def quarantine_batch(failed_results: list[dict], run_id: str) -> dict:

    total = len(failed_results)
    s3_ok = 0
    mysql_ok = 0
    both_ok = 0

    for result in failed_results:
        outcome = quarantine_event(result, run_id)
        if outcome["s3_ok"]:
            s3_ok += 1
        if outcome["mysql_ok"]:
            mysql_ok += 1
        if outcome["s3_ok"] and outcome["mysql_ok"]:
            both_ok += 1

    logger.info(
        f"Quarantine batch — {total} records | "
        f"S3: {s3_ok}/{total} | MySQL: {mysql_ok}/{total} | both: {both_ok}/{total}"
    )

    return {
        "total": total,
        "s3_ok": s3_ok,
        "mysql_ok": mysql_ok,
        "both_ok": both_ok,
    }
