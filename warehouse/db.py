"""
warehouse/db.py
───────────────
MySQL connection layer for InnoVista Data Platform.

All database access in the pipeline goes through this module.
No other file creates raw MySQL connections directly.

Connection design:
    One connection is created per get_cursor() call and closed on exit.
    This is acceptable for a pipeline running every 5 minutes.
    For higher frequency pipelines, replace with a connection pool
    (e.g. mysql.connector.pooling.MySQLConnectionPool).

"""
import contextlib
from typing import Generator
import mysql.connector
from mysql.connector import Error as MySQLError
from mysql.connector.connection import MySQLConnection
from mysql.connector.cursor import MySQLCursor

from app.config import get_settings
from app.logger import get_logger

logger = get_logger(__name__)

def get_connection() -> MySQLConnection:
    """
    Opens a new MySQL connection using settings from .env.
    Caller is responsible for closing the connection.
    Prefer get_cursor() for all normal operations.
    """
    settings = get_settings()
    cfg      = settings.mysql

    try:
        conn = mysql.connector.connect(
            host               = cfg.host,
            port               = cfg.port,
            database           = cfg.database,
            user               = cfg.user,
            password           = cfg.password,
            charset            = "utf8mb4",
            collation          = "utf8mb4_unicode_ci",
            autocommit         = False,    # explicit commits — we control transactions
            connection_timeout = 10,       # fail fast if DB is unreachable
        )
        logger.debug(f"MySQL connection opened — {cfg.host}:{cfg.port}/{cfg.database}")
        return conn

    except MySQLError as e:
        logger.error(
            f"Failed to connect to MySQL at {cfg.host}:{cfg.port}/{cfg.database} "
            f"as user '{cfg.user}' — {e}"
        )
        raise

@contextlib.contextmanager
def get_cursor(dictionary: bool = True) -> Generator[MySQLCursor, None, None]:
    """
    Context manager that provides a MySQL cursor with auto-commit/rollback.

    Usage:
        with get_cursor() as cursor:
            cursor.execute("INSERT INTO ...")
            # commits automatically on clean exit
            # rolls back automatically on exception

    buffered=True is required to allow multiple sequential execute() calls
    on the same cursor without fetching all results first.
    """
    conn   = get_connection()
    cursor = conn.cursor(dictionary=dictionary, buffered=True)

    try:
        yield cursor
        conn.commit()
        logger.debug("Transaction committed")

    except Exception as e:
        conn.rollback()
        logger.error(f"Transaction rolled back due to error: {e}")
        raise

    finally:
        cursor.close()
        conn.close()
        logger.debug("MySQL connection closed")


def test_connection() -> bool:
    """
    Verifies MySQL connectivity and that all 5 required tables exist.
    Called at startup by main.py. Returns False (does not raise) on failure.
    """
    from app.constants import (
        TABLE_CLEAN_EVENTS,
        TABLE_PIPELINE_RUNS,
        TABLE_QUALITY_LOG,
        TABLE_QUARANTINE_LOG,
        TABLE_DRIFT_ALERTS,
    )

    required_tables = [
        TABLE_CLEAN_EVENTS,
        TABLE_PIPELINE_RUNS,
        TABLE_QUALITY_LOG,
        TABLE_QUARANTINE_LOG,
        TABLE_DRIFT_ALERTS,
    ]

    try:
        db_name = get_settings().mysql.database

        with get_cursor() as cursor:
            cursor.execute("SELECT DATABASE() AS db_name")
            current_db_row = cursor.fetchone()

            cursor.execute("SHOW TABLES")
            rows = cursor.fetchall()

        table_key = f"Tables_in_{db_name}"
        existing  = {row[table_key] for row in rows if table_key in row}
        missing   = [t for t in required_tables if t not in existing]

        if missing:
            logger.error(
                f"Connected to '{current_db_row['db_name']}' but "
                f"missing tables: {missing}. "
                f"Run: mysql -u root -p < warehouse/schema.sql"
            )
            return False

        logger.info(
            f"Database connection OK — '{current_db_row['db_name']}' | "
            f"all {len(required_tables)} tables verified"
        )
        return True

    except MySQLError as e:
        logger.error(f"Database connection test failed: {e}")
        return False
    except Exception as e:
        logger.error(f"Database connection test failed (unexpected): {e}")
        return False

def execute_many(sql: str, params: list[tuple]) -> int:
    """
    Executes a batch INSERT/UPDATE using executemany().
    Returns the number of rows affected, or 0 if params is empty.
    Raises on database errors — caller must handle.
    """
    if not params:
        return 0

    try:
        with get_cursor() as cursor:
            cursor.executemany(sql, params)
            count = cursor.rowcount

        logger.debug(f"execute_many: {count} rows affected")
        return count

    except Exception as e:
        logger.error(f"execute_many failed: {e}")
        raise