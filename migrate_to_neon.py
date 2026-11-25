
import sqlite3
import os

import psycopg
from psycopg import sql

from backend.database.connection import DB_PATH


TABLES = ["machines", "inspections", "maintenance"]


def migrate():
    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)

    source = sqlite3.connect(DB_PATH)
    source.row_factory = sqlite3.Row

    try:
        with psycopg.connect(
            os.environ["DATABASE_URL"],
            connect_timeout=15
        ) as target:
            with target.cursor() as cursor:

                # Prevent duplicate data
                for table in TABLES:
                    cursor.execute(
                        sql.SQL("SELECT COUNT(*) FROM {}").format(
                            sql.Identifier(table)
                        )
                    )

                    if cursor.fetchone()[0] != 0:
                        raise RuntimeError(
                            f"Target table {table} is not empty."
                        )

                # Transfer data in foreign-key order
                for table in TABLES:
                    rows = source.execute(
                        f"SELECT * FROM {table}"
                    ).fetchall()

                    if rows:
                        columns = rows[0].keys()

                        query = sql.SQL(
                            "INSERT INTO {} ({}) VALUES ({})"
                        ).format(
                            sql.Identifier(table),
                            sql.SQL(", ").join(
                                map(sql.Identifier, columns)
                            ),
                            sql.SQL(", ").join(
                                sql.Placeholder()
                                for _ in columns
                            )
                        )

                        cursor.executemany(
                            query,
                            [tuple(row) for row in rows]
                        )

                    # Reset automatic ID sequence
                    cursor.execute(
                        sql.SQL("""
                            SELECT setval(
                                pg_get_serial_sequence(%s, 'id'),
                                COALESCE(MAX(id), 1),
                                MAX(id) IS NOT NULL
                            )
                            FROM {}
                        """).format(sql.Identifier(table)),
                        (table,)
                    )

                    print(f"{table}: {len(rows)} rows transferred")

        print("Migration completed successfully!")

    finally:
        source.close()


if __name__ == "__main__":
    migrate()

