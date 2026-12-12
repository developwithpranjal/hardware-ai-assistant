
import os
import time
import sqlite3

from pathlib import Path
from datetime import datetime, timezone


def get_database_path():

    custom_path = os.getenv("HARDWARE_AI_DB")

    if custom_path:
        return Path(custom_path).expanduser()

    if os.name == "nt":

        base = Path(
            os.getenv("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))
        )

    else:

        base = Path(
            os.getenv(
                "XDG_DATA_HOME",
                str(Path.home() / ".local" / "share")
            )
        )

    return base / "hardware-ai-assistant" / "performance_history.sqlite3"


def initialize_database():

    database_path = get_database_path()

    database_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = sqlite3.connect(
        str(database_path),
        timeout=10
    )

    try:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS performance_samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                captured_at REAL NOT NULL,
                recorded_at TEXT NOT NULL,
                cpu_load_percent REAL,
                memory_used_percent REAL,
                available_memory_gib REAL,
                source TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_performance_captured_at
            ON performance_samples(captured_at)
        """)

        connection.commit()

    finally:
        connection.close()

    return str(database_path)


def valid_number(value):

    try:

        if value is None:
            return None

        number = float(value)

        if not (float("-inf") < number < float("inf")):
            return None

        return number

    except (TypeError, ValueError):
        return None


def save_samples(samples):

    if not isinstance(samples, list):
        return {
            "status": "invalid_input",
            "saved_count": 0
        }

    try:

        database_path = initialize_database()

        connection = sqlite3.connect(
            database_path,
            timeout=10
        )

        saved_count = 0
        skipped_count = 0

        try:

            for sample in samples:

                if not isinstance(sample, dict) or "error" in sample:
                    skipped_count += 1
                    continue

                cpu = valid_number(
                    sample.get("cpu_load_percent")
                )

                memory = valid_number(
                    sample.get("memory_used_percent")
                )

                available = valid_number(
                    sample.get("available_memory_gib")
                )

                if cpu is not None and not 0 <= cpu <= 100:
                    cpu = None

                if memory is not None and not 0 <= memory <= 100:
                    memory = None

                if available is not None and available < 0:
                    available = None

                if cpu is None and memory is None and available is None:
                    skipped_count += 1
                    continue

                captured_at = valid_number(
                    sample.get("captured_at_epoch")
                )

                if captured_at is None:
                    captured_at = time.time()

                recorded_at = datetime.fromtimestamp(
                    captured_at,
                    timezone.utc
                ).isoformat()

                source = str(
                    sample.get("source", "Unknown")
                )[:100]

                connection.execute(
                    """
                    INSERT INTO performance_samples (
                        captured_at,
                        recorded_at,
                        cpu_load_percent,
                        memory_used_percent,
                        available_memory_gib,
                        source
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        captured_at,
                        recorded_at,
                        cpu,
                        memory,
                        available,
                        source
                    )
                )

                saved_count += 1

            retention_cutoff = time.time() - (30 * 24 * 60 * 60)

            connection.execute(
                """
                DELETE FROM performance_samples
                WHERE captured_at < ?
                """,
                (retention_cutoff,)
            )

            connection.commit()

        finally:
            connection.close()

        return {
            "status": "saved" if saved_count else "no_valid_samples",
            "saved_count": saved_count,
            "skipped_count": skipped_count,
            "storage": "Local SQLite database",
            "database_file_created": True
        }

    except (OSError, sqlite3.Error) as error:

        return {
            "status": "storage_failed",
            "saved_count": 0,
            "details": str(error)
        }


def get_recent_samples(minutes=30):

    if (
        isinstance(minutes, bool)
        or not isinstance(minutes, int)
        or not 1 <= minutes <= 1440
    ):
        raise ValueError(
            "Minutes must be an integer between 1 and 1440."
        )

    try:

        database_path = initialize_database()

        cutoff = time.time() - (minutes * 60)

        connection = sqlite3.connect(
            database_path,
            timeout=10
        )

        connection.row_factory = sqlite3.Row

        try:

            rows = connection.execute(
                """
                SELECT
                    recorded_at,
                    cpu_load_percent,
                    memory_used_percent,
                    available_memory_gib,
                    source

                FROM performance_samples

                WHERE captured_at >= ?

                ORDER BY captured_at ASC

                LIMIT 2000
                """,
                (cutoff,)
            ).fetchall()

            return [
                {
                    "timestamp": row["recorded_at"],
                    "cpu_load_percent": row["cpu_load_percent"],
                    "memory_used_percent": row["memory_used_percent"],
                    "available_memory_gib": row["available_memory_gib"],
                    "source": row["source"]
                }
                for row in rows
            ]

        finally:
            connection.close()

    except (OSError, sqlite3.Error):
        return []
