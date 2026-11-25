
import os
import sqlite3
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


# SQLite database path
DB_PATH = Path(__file__).resolve().parent / "machinecare.db"


def get_database_type():
    """Return the configured database type."""

    if os.getenv("DATABASE_URL", "").strip():
        return "postgresql"

    if os.getenv("RENDER", "").lower() == "true":
        raise RuntimeError(
            "DATABASE_URL is required on Render."
        )

    return "sqlite"


def get_connection():
    """Create a SQLite or PostgreSQL connection."""

    database_type = get_database_type()

    # PostgreSQL - Neon
    if database_type == "postgresql":
        return psycopg.connect(
            os.environ["DATABASE_URL"].strip(),
            connect_timeout=15,
            row_factory=dict_row
        )

    # SQLite - Local
    conn = sqlite3.connect(
        DB_PATH,
        timeout=30
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    return conn
