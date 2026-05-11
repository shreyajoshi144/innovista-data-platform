"""
validation/validator.py
Orchestrates all quality checks for normalized events.

This is the main entry point for the validation layer.
It runs rule checks in sequence, collects failures, and returns
structured results that the pipeline uses to decide whether to:

    - load the event into clean MySQL storage
    - quarantine the event for audit handling
    - skip the event as a duplicate

Rule dependency order (strictly enforced):
    1. missing_required_field  — all 12 schema keys must be present
    2. null_critical_field     — no required field may be None
    3. invalid_type            — numeric fields must be int or float
    4. invalid_range_<field>   — only runs if types are valid (ranges are
                                  meaningless on a string value)
    5. bad_timestamp           — event_timestamp must be ISO 8601 parseable
    6. future/stale_timestamp  — only runs if timestamp is parseable
    7. duplicate_record        — content-based dedup against clean warehouse
"""
from app.logger import get_logger
from validation.rules import (
    check_required_fields,
    check_null_fields,
    check_numeric_types,
    check_field_ranges,
    check_timestamp_parseable,
    check_timestamp_freshness,
)

logger = get_logger(__name__)


def validate_event(event: dict) -> list[tuple[str, str]]:
    """
    Run all quality rules against a single event in dependency order.

    Returns a list of (reason_code, detail) tuples. An empty list means
    the event passed all checks. The list may contain multiple entries if
    multiple independent rules fail (e.g. a bad range AND a bad timestamp),
    but downstream-dependent rules are skipped when their prerequisite fails.
    """
    failures: list[tuple[str, str]] = []

    # ── Rule 1: Required fields ───────────────────────────────────────────────
    failures += check_required_fields(event)
    if failures:
        return failures   # No point running further checks without all keys

    # ── Rule 2: Null critical fields ──────────────────────────────────────────
    failures += check_null_fields(event)
    if failures:
        return failures   # Null values break type and range checks below

    # ── Rule 3: Numeric types ─────────────────────────────────────────────────
    type_failures = check_numeric_types(event)
    failures += type_failures

    # ── Rule 4: Field ranges ──────────────────────────────────────────────────
    # Only run if types are valid. Calling check_field_ranges on a string value
    # (e.g. temperature="N/A") produces a misleading range error on a type error.
    if not type_failures:
        failures += check_field_ranges(event)

    # ── Rule 5: Timestamp parseable ───────────────────────────────────────────
    # Independent of numeric type failures — event_timestamp is a string field,
    # not a numeric one, so type failures above do not affect this check.
    failures += check_timestamp_parseable(event)

    # ── Rule 6: Timestamp freshness ───────────────────────────────────────────
    # Only run if the timestamp is parseable; freshness is meaningless otherwise.
    ts_failures = [f for f in failures if f[0] == "bad_timestamp"]
    if not ts_failures:
        failures += check_timestamp_freshness(event)

    return failures


def validate_batch(events: list[dict], check_duplicates: bool = True) -> dict:
    """
    Validate a list of normalized events and return a structured result.

    Duplicate detection runs after all rule checks pass. The import of
    is_duplicate is intentionally deferred to the first call rather than
    placed at the module top — this lets the dashboard start and show
    validation errors even when the DB is temporarily unreachable.
    """
    passed:              list[dict] = []
    failed:              list[dict] = []
    skipped_duplicates:  list[dict] = []
    failure_summary:     dict[str, int] = {}

    # Resolve the duplicate-check function once per batch, not once per event.
    # Kept as a local import (not module-level) so a DB outage at startup does
    # not prevent the rest of the validation layer from functioning.
    _is_duplicate = None
    if check_duplicates:
        try:
            from validation.duplicate_check import is_duplicate as _is_duplicate_fn
            _is_duplicate = _is_duplicate_fn
        except Exception as e:
            logger.warning(
                f"Could not import duplicate_check — duplicate detection disabled for this batch. "
                f"Error: {e}"
            )

    for event in events:
        failures = validate_event(event)

        # ── Duplicate check (only after all rules pass) ───────────────────────
        if not failures and _is_duplicate is not None:
            try:
                if _is_duplicate(event):
                    skipped_duplicates.append({
                        "event":  event,
                        "reason": "duplicate_record",
                        "detail": "Record already exists in clean_weather_events",
                    })
                    logger.info(
                        f"SKIP DUPLICATE — {event.get('city')} @ {event.get('event_timestamp')}"
                    )
                    continue

            except Exception as e:
                # Fail-open: a DB error during dedup does not quarantine the record.
                # INSERT IGNORE in the loader acts as the schema-level safety net.
                logger.warning(
                    f"Duplicate check failed for {event.get('city')} @ "
                    f"{event.get('event_timestamp')} — proceeding as non-duplicate. Error: {e}"
                )

        if failures:
            primary_reason, detail = failures[0]

            failed.append({
                "event":        event,
                "reason":       primary_reason,
                "detail":       "; ".join([f"{r}: {d}" for r, d in failures]),
                "all_failures": failures,
            })

            failure_summary[primary_reason] = failure_summary.get(primary_reason, 0) + 1

            logger.info(
                f"FAIL — {event.get('city')} @ {event.get('event_timestamp')} | "
                f"{len(failures)} failure(s): {', '.join(r for r, _ in failures)}"
            )
        else:
            passed.append(event)

    total          = len(events)
    pass_count     = len(passed)
    fail_count     = len(failed)
    duplicate_count = len(skipped_duplicates)

    # Quality score excludes skipped duplicates from the failure rate.
    # Duplicates are not data quality failures — they are expected idempotency.
    effective_total = pass_count + fail_count
    quality_score   = (
        round((pass_count / effective_total) * 100, 1)
        if effective_total > 0
        else 100.0
    )

    logger.info(
        f"Validation complete — {pass_count}/{total} passed | "
        f"{fail_count} failed | {duplicate_count} duplicates skipped | "
        f"quality={quality_score}% | "
        f"failures={failure_summary if failure_summary else 'none'}"
    )

    return {
        "passed":             passed,
        "failed":             failed,
        "skipped_duplicates": skipped_duplicates,
        "total":              total,
        "pass_count":         pass_count,
        "fail_count":         fail_count,
        "duplicate_count":    duplicate_count,
        "quality_score":      quality_score,
        "failure_summary":    failure_summary,
    }