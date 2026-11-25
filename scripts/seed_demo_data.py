
import sys
import json
import sqlite3

from pathlib import Path
from collections import Counter
from contextlib import closing

import pandas as pd


# 1. Cau hinh duong dan
PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from models.src.prediction_engine import CNCPredictionEngine


DEMO_DIR = PROJECT_ROOT / "data" / "demo"

DB_DIR = PROJECT_ROOT / "backend" / "database"

SOURCE_DB = DB_DIR / "machinecare.db"
DEMO_DB = DB_DIR / "machinecare_demo.db"


# 2. Doc du lieu mo phong
machines = pd.read_csv(
    DEMO_DIR / "demo_machines.csv"
)

history = pd.read_csv(
    DEMO_DIR / "demo_operating_data.csv"
)

assert len(machines) == 50
assert len(history) == 1500

assert machines["Machine_ID"].is_unique

assert history.groupby(
    "Machine_ID"
).size().eq(30).all()

assert set(history["Machine_ID"]) == set(
    machines["Machine_ID"]
)

if not SOURCE_DB.is_file():
    raise FileNotFoundError(SOURCE_DB)

if DEMO_DB.exists():
    raise FileExistsError(
        "machinecare_demo.db already exists."
    )


# 3. Khoi tao Prediction Engine
print("Loading Prediction Engine...", flush=True)

engine = CNCPredictionEngine(PROJECT_ROOT)

print("Prediction Engine ready.", flush=True)


# 4. Sao chep Database goc
with closing(sqlite3.connect(
    SOURCE_DB.as_uri() + "?mode=ro",
    uri=True
)) as source:

    with closing(sqlite3.connect(DEMO_DB)) as target:
        source.backup(target)

print("Demo database created.", flush=True)


# 5. Ket noi Database demo
conn = sqlite3.connect(DEMO_DB)

conn.execute("PRAGMA foreign_keys = ON")

risk_counts = Counter()
latest_risks = {}

machine_ids = {}


def to_json(data):
    return json.dumps(
        data,
        ensure_ascii=False,
        allow_nan=False,
    )


try:

    conn.execute("BEGIN")

    # 6. Xoa du lieu cu TREN BAN SAO
    conn.execute("DELETE FROM maintenance")
    conn.execute("DELETE FROM inspections")
    conn.execute("DELETE FROM machines")


    # 7. Them 50 may CNC
    for _, row in machines.iterrows():

        machine_code = str(row["Machine_ID"])

        created_at = history.loc[
            history["Machine_ID"] == machine_code,
            "created_at"
        ].min()

        cursor = conn.execute(
            """
            INSERT INTO machines (
                machine_code,
                machine_name,
                is_active,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                machine_code,
                str(row["Machine_Name"]),
                1,
                created_at,
                created_at,
            ),
        )

        machine_ids[machine_code] = cursor.lastrowid

    print("Inserted 50 machines.", flush=True)


    # 8. Chay du doan cho 1500 ban ghi
    history = history.sort_values(
        ["created_at", "Machine_ID"]
    )

    for index, (_, row) in enumerate(
        history.iterrows(), start=1
    ):

        machine_code = str(row["Machine_ID"])

        machine_data = {
            "Type": str(row["Type"]),

            "Air temperature [K]": float(
                row["Air temperature [K]"]
            ),

            "Process temperature [K]": float(
                row["Process temperature [K]"]
            ),

            "Rotational speed [rpm]": float(
                row["Rotational speed [rpm]"]
            ),

            "Torque [Nm]": float(
                row["Torque [Nm]"]
            ),

            "Tool wear [min]": float(
                row["Tool wear [min]"]
            ),
        }

        # Goi mo hinh THAT
        result = engine.run_prediction_engine(
            machine_data
        )

        failure = result["failure_prediction"]
        risk = result["risk_assessment"]

        input_row = result["input_data"].iloc[0]


        # 9. Chuyen ket qua giam sat sang JSON
        parameters = result[
            "parameter_monitoring"
        ].to_dict(orient="records")


        # 10. Chuyen ket qua SHAP sang JSON
        shap_result = result["shap_explanation"]

        shap_data = {
            "failure_probability": float(
                shap_result["failure_probability"]
            ),

            "base_value": float(
                shap_result["base_value"]
            ),

            "reconstructed_probability": float(
                shap_result["reconstructed_probability"]
            ),

            "contributions": shap_result[
                "contributions"
            ].to_dict(orient="records"),
        }


        # 11. Chuyen khuyen nghi sang JSON
        recommendation = result[
            "inspection_recommendation"
        ]

        recommendation_data = {
            "risk_level": recommendation["risk_level"],

            "general_action": recommendation[
                "general_action"
            ],

            "abnormal_parameter_count": int(
                recommendation[
                    "abnormal_parameter_count"
                ]
            ),

            "recommendations": recommendation[
                "recommendations"
            ].to_dict(orient="records"),
        }


        # 12. Luu lich su kiem tra
        conn.execute(
            """
            INSERT INTO inspections (
                machine_id,
                type,
                air_temperature,
                process_temperature,
                rotational_speed,
                torque,
                tool_wear,
                temp_diff,
                power,
                failure_probability,
                predicted_class,
                risk_level,
                binary_threshold,
                parameter_monitoring,
                shap_explanation,
                inspection_recommendation,
                model_version,
                source,
                created_at
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            (
                machine_ids[machine_code],

                machine_data["Type"],

                machine_data["Air temperature [K]"],

                machine_data["Process temperature [K]"],

                machine_data["Rotational speed [rpm]"],

                machine_data["Torque [Nm]"],

                machine_data["Tool wear [min]"],

                float(input_row["temp_diff"]),

                float(input_row["power"]),

                float(failure["failure_probability"]),

                int(failure["prediction"]),

                risk["risk_level"],

                float(failure["binary_threshold"]),

                to_json(parameters),

                to_json(shap_data),

                to_json(recommendation_data),

                "rf_v1.0.0",

                "batch",

                str(row["created_at"]),
            ),
        )

        risk_counts[risk["risk_level"]] += 1

        latest_risks[machine_code] = risk["risk_level"]

        if index % 50 == 0:
            print(
                f"Processed: {index}/{len(history)}",
                flush=True,
            )


    # 13. Kiem tra Database
    total_machines = conn.execute(
        "SELECT COUNT(*) FROM machines"
    ).fetchone()[0]

    total_inspections = conn.execute(
        "SELECT COUNT(*) FROM inspections"
    ).fetchone()[0]

    assert total_machines == 50
    assert total_inspections == 1500

    invalid_links = conn.execute(
        "PRAGMA foreign_key_check"
    ).fetchall()

    if invalid_links:
        raise ValueError(invalid_links)

    integrity = conn.execute(
        "PRAGMA integrity_check"
    ).fetchone()[0]

    if integrity != "ok":
        raise ValueError(integrity)


    # 14. Luu thay doi
    conn.commit()

except BaseException:

    conn.rollback()
    raise

finally:

    conn.close()


# 15. Bao cao ket qua
print("\n" + "=" * 50)
print("DEMO DATABASE COMPLETED")
print("=" * 50)

print(f"Machines: {total_machines}")
print(f"Inspections: {total_inspections}")

print("\nHistorical risk distribution:")

for level in ["Normal", "Warning", "Danger"]:
    print(f"{level}: {risk_counts[level]}")

print("\nLatest machine risk distribution:")

latest_counts = Counter(latest_risks.values())

for level in ["Normal", "Warning", "Danger"]:
    print(f"{level}: {latest_counts[level]}")

print("\nDatabase integrity: OK")

print("\nDemo database:")
print(DEMO_DB)

print("\nOriginal database unchanged.")

