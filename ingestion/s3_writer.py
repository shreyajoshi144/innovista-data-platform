"""
ingestion/s3_writer.py
Handles all S3 write operations for InnoVista Data Platform.
Two write paths:
  - raw/         : every API payload archived before validation
                   (enables lineage and replay)
  - quarantine/  : failed records archived with failure reason attached
S3 keys use ingestion time (not event_timestamp) for partitioning.
This means the key reflects when the pipeline ran, not when weather
was recorded. Find raw archives by run time, not by weather time.
"""

import boto3
from botocore.exceptions import BotoCoreError, ClientError
from app.config import get_settings
from app.constants import RAW_S3_PREFIX, QUARANTINE_S3_PREFIX
from app.logger import get_logger
from app.utils import build_s3_key, json_dumps, utc_now

logger = get_logger(__name__)

def _s3_enabled() -> bool:
    return get_settings().s3.is_configured()

def _get_s3_client():
    settings = get_settings()
    s3_cfg = settings.s3
    return boto3.client(
        "s3",
        aws_access_key_id=s3_cfg.aws_access_key_id,
        aws_secret_access_key=s3_cfg.aws_secret_access_key,
        region_name=s3_cfg.aws_default_region,
    )

def _upload(payload: dict, s3_key: str) -> bool:
    settings = get_settings()
    bucket = settings.s3.s3_bucket_name

    if not _s3_enabled():
        logger.info("S3 archival disabled — running in local mode")
        return False

    try:
        _get_s3_client().put_object(
            Bucket=bucket,
            Key=s3_key,
            Body=json_dumps(payload).encode("utf-8"),
            ContentType="application/json",
        )
        logger.debug(f"S3 upload OK — s3://{bucket}/{s3_key}")
        return True

    except ClientError as e:
        code = e.response["Error"]["Code"]
        logger.error(f"S3 ClientError ({code}) uploading to {s3_key}: {e}")
    except BotoCoreError as e:
        logger.error(f"S3 BotoCoreError uploading to {s3_key}: {e}")

    return False

def write_raw(raw_payload: dict, city_cfg: dict) -> str | None:
    if not _s3_enabled():
        logger.info("S3 archival disabled — running in local mode")
        return None

    now = utc_now()
    city = city_cfg.get("city", "unknown")
    s3_key = build_s3_key(RAW_S3_PREFIX, city, now)

    archive_payload = {
        "city_cfg": city_cfg,
        "archived_at": now.isoformat(),
        "raw_api_response": raw_payload,
    }

    success = _upload(archive_payload, s3_key)

    if success:
        logger.info(f"Raw archived — {city} → {s3_key}")
        return s3_key

    logger.error(f"Failed to archive raw payload for {city}")
    return None

def write_quarantine(event: dict, reason: str, detail: str = "") -> str | None:
    if not _s3_enabled():
        logger.info("S3 archival disabled — running in local mode")
        return None

    now = utc_now()
    city = event.get("city", "unknown")
    s3_key = build_s3_key(QUARANTINE_S3_PREFIX, city, now)

    quarantine_payload = {
        "event": event,
        "failure_reason": reason,
        "failure_detail": detail,
        "quarantined_at": now.isoformat(),
    }

    success = _upload(quarantine_payload, s3_key)

    if success:
        logger.info(f"Quarantined — {city} | reason={reason} → {s3_key}")
        return s3_key

    logger.error(f"Failed to write quarantine record for {city} (reason: {reason})")
    return None

def write_raw_batch(fetch_results: list[dict]) -> dict:
    if not _s3_enabled():
        logger.info("S3 archival disabled — running in local mode")
        return {"uploaded": 0, "failed": 0, "keys": []}

    uploaded: int = 0
    failed: int = 0
    keys: list[str] = []

    for result in fetch_results:
        city_cfg = result.get("city_cfg", {})
        raw = result.get("raw", {})
        city = city_cfg.get("city", "unknown")

        key = write_raw(raw, city_cfg)

        if key:
            uploaded += 1
            keys.append(key)
        else:
            failed += 1
            logger.warning(f"Raw archive failed for {city}")

    logger.info(f"Raw batch upload — {uploaded} uploaded, {failed} failed")
    return {"uploaded": uploaded, "failed": failed, "keys": keys}

def verify_bucket_access() -> bool:
    settings = get_settings()
    bucket = settings.s3.s3_bucket_name

    if not settings.s3.is_configured():
        logger.info("S3 archival disabled — running in local mode")
        return True

    try:
        _get_s3_client().head_bucket(Bucket=bucket)
        logger.info(f"S3 bucket access verified — s3://{bucket}")
        return True

    except ClientError as e:
        code = e.response["Error"]["Code"]
        if code == "404":
            logger.error(f"S3 bucket not found: '{bucket}'")
        elif code == "403":
            logger.error(
                f"S3 access denied to bucket '{bucket}' — "
                f"check IAM permissions (s3:HeadBucket, s3:PutObject)"
            )
        else:
            logger.error(f"S3 error ({code}) checking bucket '{bucket}': {e}")
        return False

    except BotoCoreError as e:
        logger.error(
            f"AWS connection failed — check AWS_ACCESS_KEY_ID, "
            f"AWS_SECRET_ACCESS_KEY, AWS_DEFAULT_REGION in .env: {e}"
        )
        return False