
import sqlite3
import json
import random

from pathlib import Path
from datetime import datetime, date, timedelta
from collections import Counter
from contextlib import closing


# 1. Cau hinh
PROJECT_ROOT = Path(__file__).resolve().parents[1]

DB_DIR = PROJECT_ROOT / "backend" / "database"
DB_PATH = DB_DIR / "machinecare.db"

TODAY = date.today()

rng = random.Random(42)

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

BACKUP_PATH = (
    DB_DIR / f"machinecare_before_maintenance_{timestamp}.db"
)

ASSIGNEES = [
    "Kỹ thuật viên 01",
    "Kỹ thuật viên 02",
    "Kỹ thuật viên 03",
    "Kỹ thuật viên 04",
    "Kỹ thuật viên 05",
]

TARGET_STATUS = {
    "pending": 10,
    "in_progress": 5,
    "completed": 12,
    "cancelled": 3,
}


# 2. Kiem tra Database
if not DB_PATH.is_file():
    raise FileNotFoundError(DB_PATH)

if BACKUP_PATH.exists():
    raise FileExistsError(BACKUP_PATH)


# 3. Sao luu Database
with closing(sqlite3.connect(DB_PATH)) as source:
    with closing(sqlite3.connect(BACKUP_PATH)) as target:
        source.backup(target)

print("Database backup completed.", flush=True)
print(BACKUP_PATH)


# 4. Ket noi Database
conn = sqlite3.connect(DB_PATH, timeout=30)

conn.row_factory = sqlite3.Row

conn.execute("PRAGMA foreign_keys = ON")


# 5. Ham tao noi dung bao tri
def build_maintenance(row, status, scheduled_date):

    risk = row["risk_level"]

    recommendation = json.loads(
        row["inspection_recommendation"]
    )

    details = recommendation.get(
        "recommendations", []
    )

    general_action = recommendation.get(
        "general_action", ""
    )

    if risk == "Danger":
        title = "Kiểm tra nguy cơ hư hỏng"
        maintenance_type = "Kiểm tra khẩn cấp"
        priority = "high"

    elif risk == "Warning":
        title = "Kiểm tra thông số bất thường"
        maintenance_type = "Bảo trì phòng ngừa"
        priority = "medium"

    else:
        title = "Kiểm tra và bảo trì định kỳ"
        maintenance_type = "Bảo trì định kỳ"
        priority = "low"

    title += f" - {row['machine_code']}"

    description_lines = [
        f"Thiết bị: {row['machine_code']}",
        f"Mức rủi ro: {risk}",
        (
            "Điểm dự đoán hư hỏng: "
            f"{row['failure_probability']:.2%}"
        ),
        f"Khuyến nghị chung: {general_action}",
    ]

    for item in details:

        parameter = item.get("Thông số", "")
        action = item.get(
            "Khuyến nghị kiểm tra", ""
        )

        description_lines.append(
            f"- {parameter}: {action}"
        )

    description = "\n".join(description_lines)

    completed_date = None

    if status == "completed":

        completed_date = scheduled_date.isoformat()

        notes = (
            "[DEMO] Mô phỏng công việc đã hoàn thành. "
            "Không phải kết quả bảo trì thực tế."
        )

    elif status == "cancelled":

        notes = (
            "[DEMO] Mô phỏng công việc đã hủy "
            "do điều chỉnh kế hoạch bảo trì."
        )

    elif status == "in_progress":

        notes = (
            "[DEMO] Mô phỏng công việc đang được "
            "kỹ thuật viên kiểm tra."
        )

    else:

        notes = (
            "[DEMO] Chờ thực hiện theo lịch dự kiến."
        )

    return (
        row["machine_id"],
        row["inspection_id"],
        title,
        maintenance_type,
        description,
        scheduled_date.isoformat(),
        completed_date,
        status,
        notes,
        rng.choice(ASSIGNEES),
        priority,
        row["created_at"],
        row["created_at"],
    )


try:

    conn.execute("BEGIN IMMEDIATE")

    # 6. Kiem tra du lieu hien tai
    total_machines = conn.execute(
        "SELECT COUNT(*) FROM machines"
    ).fetchone()[0]

    total_inspections = conn.execute(
        "SELECT COUNT(*) FROM inspections"
    ).fetchone()[0]

    existing_maintenance = conn.execute(
        "SELECT COUNT(*) FROM maintenance"
    ).fetchone()[0]

    if total_machines != 50:
        raise ValueError("Expected 50 machines.")

    if total_inspections != 1550:
        raise ValueError("Expected 1550 inspections.")

    if existing_maintenance != 0:
        raise ValueError(
            "Maintenance table is not empty. "
            "Stopped to avoid duplicate records."
        )

    # 7. Lay lan kiem tra gan nhat cua moi may
    latest_rows = conn.execute("""
        WITH ranked AS (
            SELECT
                i.id AS inspection_id,
                i.machine_id,
                m.machine_code,
                i.risk_level,
                i.failure_probability,
                i.inspection_recommendation,
                i.created_at,
                ROW_NUMBER() OVER (
                    PARTITION BY i.machine_id
                    ORDER BY i.created_at DESC, i.id DESC
                ) AS rn
            FROM inspections i
            JOIN machines m
                ON m.id = i.machine_id
        )
        SELECT *
        FROM ranked
        WHERE rn = 1
        ORDER BY machine_code
    """).fetchall()

    latest_counts = Counter(
        row["risk_level"] for row in latest_rows
    )

    print("\nLatest machine risk distribution:")

    for level, count in latest_counts.items():
        print(f"{level}: {count}")

    if latest_counts != {
        "Normal": 35,
        "Warning": 10,
        "Danger": 5,
    }:
        raise ValueError(
            "Unexpected latest risk distribution."
        )

    records = []

    # 8. Tao cong viec bao tri hien tai
    for row in latest_rows:

        risk = row["risk_level"]

        if risk == "Danger":

            records.append(
                build_maintenance(
                    row,
                    "in_progress",
                    TODAY,
                )
            )

        elif risk == "Warning":

            scheduled = TODAY + timedelta(
                days=rng.randint(1, 5)
            )

            records.append(
                build_maintenance(
                    row,
                    "pending",
                    scheduled,
                )
            )

    # 9. Lay cac lan kiem tra trong qua khu
    historical_rows = conn.execute("""
        SELECT
            i.id AS inspection_id,
            i.machine_id,
            m.machine_code,
            i.risk_level,
            i.failure_probability,
            i.inspection_recommendation,
            i.created_at
        FROM inspections i
        JOIN machines m
            ON m.id = i.machine_id
        WHERE date(i.created_at) <= ?
        ORDER BY i.id
    """, (
        (TODAY - timedelta(days=3)).isoformat(),
    )).fetchall()

    historical_risky = [
        row for row in historical_rows
        if row["risk_level"] in ("Warning", "Danger")
    ]

    historical_normal = [
        row for row in historical_rows
        if row["risk_level"] == "Normal"
    ]

    # 8 cong viec tu cac lan kiem tra bat thuong
    # 4 cong viec bao tri dinh ky
    completed_rows = (
        rng.sample(historical_risky, 8)
        + rng.sample(historical_normal, 4)
    )

    for row in completed_rows:

        inspection_date = date.fromisoformat(
            row["created_at"][:10]
        )

        scheduled = inspection_date + timedelta(
            days=rng.randint(1, 3)
        )

        records.append(
            build_maintenance(
                row,
                "completed",
                scheduled,
            )
        )

    # 10. Tao 3 cong viec da huy
    used_ids = {
        row["inspection_id"]
        for row in completed_rows
    }

    cancelled_pool = [
        row for row in historical_normal
        if row["inspection_id"] not in used_ids
    ]

    cancelled_rows = rng.sample(
        cancelled_pool, 3
    )

    for row in cancelled_rows:

        inspection_date = date.fromisoformat(
            row["created_at"][:10]
        )

        scheduled = inspection_date + timedelta(
            days=2
        )

        records.append(
            build_maintenance(
                row,
                "cancelled",
                scheduled,
            )
        )

    # 11. Kiem tra truoc khi ghi
    assert len(records) == 30

    status_counts = Counter(
        record[7] for record in records
    )

    assert status_counts == TARGET_STATUS

    # 12. Luu vao Database
    conn.executemany("""
        INSERT INTO maintenance (
            machine_id,
            inspection_id,
            maintenance_title,
            maintenance_type,
            description,
            scheduled_date,
            completed_date,
            status,
            notes,
            assignee,
            priority,
            created_at,
            updated_at
        )
        VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
    """, records)

    # Cap nhat moc thoi gian cua cong viec lich su
    conn.execute("""
        UPDATE maintenance
        SET updated_at = completed_date || ' 23:59:59'
        WHERE status = 'completed'
    """)

    # 13. Kiem tra tinh toan ven
    total_maintenance = conn.execute(
        "SELECT COUNT(*) FROM maintenance"
    ).fetchone()[0]

    assert total_maintenance == 30

    assert conn.execute(
        "SELECT COUNT(*) FROM machines"
    ).fetchone()[0] == 50

    assert conn.execute(
        "SELECT COUNT(*) FROM inspections"
    ).fetchone()[0] == 1550

    invalid_links = conn.execute("""
        SELECT COUNT(*)
        FROM maintenance mt
        JOIN inspections i
            ON i.id = mt.inspection_id
        WHERE mt.machine_id != i.machine_id
    """).fetchone()[0]

    if invalid_links != 0:
        raise ValueError("Invalid inspection links.")

    if conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall():
        raise ValueError("Foreign key check failed.")

    integrity = conn.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    if integrity != "ok":
        raise ValueError(integrity)

    conn.commit()

except BaseException:

    conn.rollback()

    print("\nChanges rolled back.")

    raise

finally:

    conn.close()


# 14. Bao cao ket qua
print("\n" + "=" * 50)
print("DEMO MAINTENANCE COMPLETED")
print("=" * 50)

print("Machines: 50")
print("Inspections: 1550")
print(f"Maintenance records: {total_maintenance}")

print("\nMaintenance status distribution:")

for status in TARGET_STATUS:
    print(f"{status}: {status_counts[status]}")

print("\nDatabase integrity: OK")

print("\nBackup file:")
print(BACKUP_PATH)

print("\nDemo maintenance data inserted successfully.")

