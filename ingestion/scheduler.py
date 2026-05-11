"""
ingestion/scheduler.py
Runs the InnoVista pipeline on a fixed schedule.
Behavior:
    1. Executes one pipeline run immediately at startup
    2. Then runs every POLL_INTERVAL_SECONDS
    3. Keeps the process alive as the scheduler service
"""

import time
import schedule
from app.config import get_settings
from app.logger import get_logger
from pipeline.run_pipeline import run_once

logger = get_logger(__name__)

def _run_job() -> None:
    """
    Executes one scheduled pipeline run.
    Exceptions are caught so one bad run does not kill the scheduler.
    """
    logger.info("Scheduled pipeline run started")

    try:
        result = run_once()

        logger.info(
            f"Scheduled run complete — "
            f"status={result.get('status')} | "
            f"passed={result.get('total_passed')}/{result.get('total_fetched')} | "
            f"drift_alerts={result.get('drift_alerts')}"
        )

    except Exception as e:
        logger.exception(f"Unhandled exception during scheduled run: {e}")

def start_scheduler() -> None:
    """
    Starts the recurring scheduler loop.
    Runs once immediately, then every configured interval.
    """
    settings = get_settings()
    interval = settings.app.poll_interval_seconds

    logger.info(f"Scheduler starting — interval={interval}s")

    _run_job()
    schedule.every(interval).seconds.do(_run_job)
    logger.info("Scheduler active")

    try:
        while True:
            schedule.run_pending()
            time.sleep(1)
    except KeyboardInterrupt:
        logger.info("Scheduler stopped by user")