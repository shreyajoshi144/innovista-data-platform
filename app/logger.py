import logging
import os
from datetime import datetime, timezone
# Resolve logs directory relative to project root, not CWD.
# This ensures logs always land in the same place regardless of
# where `streamlit run` or `python main.py` is invoked from.
_PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_LOG_DIR      = os.path.join(_PROJECT_ROOT, "logs")

def get_logger(name: str) -> logging.Logger:
    """
    Returns a named logger with file + stream handlers.
    Safe to call multiple times for the same name — handlers are only
    registered once. Logs to logs/YYYY-MM-DD.log relative to project root.
    """
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger

    # Only read settings and configure handlers on first call for this name.
    from app.config import get_settings
    settings = get_settings()

    logger.setLevel(settings.app.log_level.upper())
    logger.propagate = False

    os.makedirs(_LOG_DIR, exist_ok=True)
    log_file = os.path.join(
        _LOG_DIR,
        f"{datetime.now(timezone.utc).strftime('%Y-%m-%d')}.log",
    )

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = logging.FileHandler(log_file)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    return logger