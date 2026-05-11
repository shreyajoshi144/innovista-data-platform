"""
main.py
InnoVista Data Platform — Pipeline Entry Point
Validates environment and connectivity, then starts the scheduler.
Usage:
    python main.py
Startup sequence:
    1. MySQL connection + all 5 tables verified
    2. S3 bucket access verified (only if credentials are configured)
    3. Scheduler started — pipeline runs every POLL_INTERVAL_SECONDS
"""
import sys
from app.logger import get_logger

logger = get_logger(__name__)

def main() -> None:
    logger.info("═══════════════════════════════════════════════")
    logger.info("  InnoVista Data Platform                      ")
    logger.info("  Real-Time Data Reliability Pipeline          ")
    logger.info("═══════════════════════════════════════════════")
    logger.info("Running startup checks...")

    # ── Check 1: MySQL connectivity + schema ──────────────────────────────
    from warehouse.db import test_connection

    if not test_connection():
        logger.error(
            "MySQL startup check failed.\n"
            "  → Ensure MySQL is running\n"
            "  → Apply the schema: mysql -u root -p < warehouse/schema.sql\n"
            "  → Check MYSQL_HOST, MYSQL_USER, MYSQL_PASSWORD, MYSQL_DATABASE in .env"
        )
        sys.exit(1)

    # ── Check 2: S3 mode / bucket access ──────────────────────────────────
    from app.config import get_settings
    from ingestion.s3_writer import verify_bucket_access

    settings = get_settings()

    if settings.s3.is_configured():
        if not verify_bucket_access():
            logger.error(
                "S3 bucket access check failed.\n"
                "  → Check AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY in .env\n"
                "  → Check S3_BUCKET_NAME matches an existing bucket\n"
                "  → Check IAM permissions: s3:PutObject, s3:GetObject, s3:HeadBucket"
            )
            sys.exit(1)
    elif settings.s3.is_partially_configured():
        logger.warning(
            "S3 configuration is incomplete — running in local mode. "
            "Set AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and S3_BUCKET_NAME "
            "to enable cloud archival."
        )
    else:
        logger.info("S3 archival disabled — running in local mode")

    logger.info("All startup checks passed ✅")

    # ── Start scheduler ───────────────────────────────────────────────────
    from ingestion.scheduler import start_scheduler
    start_scheduler()

if __name__ == "__main__":
    main()