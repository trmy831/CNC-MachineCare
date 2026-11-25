
from backend.database.connection import get_connection


def create_tables():
    """Tạo các bảng cần thiết cho hệ thống CNC."""

    conn = get_connection()

    try:
        cursor = conn.cursor()

        # 1. Bảng quản lý máy
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS machines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_code TEXT NOT NULL UNIQUE,
                machine_name TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1
                    CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # 2. Bảng lịch sử kiểm tra
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS inspections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_id INTEGER,

                type TEXT NOT NULL,
                air_temperature REAL NOT NULL,
                process_temperature REAL NOT NULL,
                rotational_speed REAL NOT NULL,
                torque REAL NOT NULL,
                tool_wear REAL NOT NULL,

                temp_diff REAL,
                power REAL,

                failure_probability REAL NOT NULL,
                predicted_class INTEGER NOT NULL,
                risk_level TEXT NOT NULL,
                binary_threshold REAL NOT NULL,

                parameter_monitoring TEXT,
                shap_explanation TEXT,
                inspection_recommendation TEXT,

                model_version TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'single',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (machine_id)
                    REFERENCES machines(id)
                    ON DELETE SET NULL
            )
        """)

        # 3. Bảng lịch bảo trì
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS maintenance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                machine_id INTEGER NOT NULL,
                inspection_id INTEGER,

                maintenance_title TEXT NOT NULL,
                maintenance_type TEXT,
                description TEXT,

                scheduled_date TEXT NOT NULL,
                completed_date TEXT,

                status TEXT NOT NULL DEFAULT 'pending',
                notes TEXT,
                assignee TEXT,
                priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('low','medium','high')),

                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (machine_id)
                    REFERENCES machines(id)
                    ON DELETE RESTRICT,

                FOREIGN KEY (inspection_id)
                    REFERENCES inspections(id)
                    ON DELETE SET NULL
            )
        """)

        # Nâng cấp database cũ nếu đã tồn tại, không xóa dữ liệu.
        columns = {row[1] for row in cursor.execute("PRAGMA table_info(maintenance)")}
        if "assignee" not in columns:
            cursor.execute("ALTER TABLE maintenance ADD COLUMN assignee TEXT")
        if "priority" not in columns:
            cursor.execute("ALTER TABLE maintenance ADD COLUMN priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('low','medium','high'))")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_inspections_machine_time ON inspections(machine_id, created_at DESC, id DESC)")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_maintenance_machine ON maintenance(machine_id)")
        conn.commit()
        print("Da tao thanh cong 3 bang Database!")

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    create_tables()

