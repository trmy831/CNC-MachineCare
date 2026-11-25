from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent / "machinecare.db"


def get_connection():

    conn = sqlite3.connect(
        DB_PATH,
        timeout=30
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")

    return conn