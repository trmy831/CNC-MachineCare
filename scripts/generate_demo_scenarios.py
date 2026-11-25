
import sys
from pathlib import Path

import numpy as np
import pandas as pd


# 1. Cau hinh duong dan
PROJECT_ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(PROJECT_ROOT))

from models.src.prediction_engine import (
    CNCPredictionEngine,
    RAW_FEATURES,
    MODEL_FEATURES,
)

DATA_DIR = PROJECT_ROOT / "data"
DEMO_DIR = DATA_DIR / "demo"

RANDOM_SEED = 42

TARGET_COUNTS = {
    "Normal": 35,
    "Warning": 10,
    "Danger": 5,
}


# 2. Doc dataset va danh sach may
df = pd.read_csv(
    DATA_DIR / "dataset_cnc_fe.csv",
    sep=None,
    engine="python",
)

df.columns = df.columns.str.strip()

machines = pd.read_csv(
    DEMO_DIR / "demo_machines.csv"
)

assert len(machines) == 50
assert machines["Machine_ID"].is_unique

df = df[RAW_FEATURES].dropna().copy()

df["Type"] = df["Type"].str.strip().str.upper()

df = df[df["Type"].isin(["L", "M", "H"])]

df = df.drop_duplicates().reset_index(drop=True)


# 3. Khoi tao Prediction Engine
print("Loading Prediction Engine...", flush=True)

engine = CNCPredictionEngine(PROJECT_ROOT)

print("Prediction Engine ready.", flush=True)

print(f"Risk threshold t1: {engine.risk_t1}")
print(f"Risk threshold t2: {engine.risk_t2}")


# 4. Feature Engineering
model_input = df.copy()

model_input["temp_diff"] = (
    model_input["Process temperature [K]"]
    - model_input["Air temperature [K]"]
)

model_input["power"] = (
    model_input["Torque [Nm]"]
    * 2
    * np.pi
    * model_input["Rotational speed [rpm]"]
    / 60
)

model_input = model_input[MODEL_FEATURES]


# 5. Du doan tren cac mau ung vien
print("Evaluating candidate records...", flush=True)

probabilities = engine.pipeline.predict_proba(
    model_input
)[:, engine.failure_class_index]

df["failure_probability"] = probabilities

df["risk_level"] = [
    engine.classify_risk(float(p))
    for p in probabilities
]

print("\nAvailable candidate records:")
print(df["risk_level"].value_counts())


# 6. Lua chon du lieu theo muc tieu
selected = []

for risk_level, count in TARGET_COUNTS.items():

    pool = df[df["risk_level"] == risk_level]

    if len(pool) < count:
        raise ValueError(
            f"Not enough records for {risk_level}"
        )

    sample = pool.sample(
        n=count,
        random_state=RANDOM_SEED,
        replace=False,
    )

    selected.append(sample)

selected_df = pd.concat(
    selected,
    ignore_index=True,
)


# 7. Gan du lieu cho 50 may hien co
machines = machines.sort_values(
    "Machine_ID"
).reset_index(drop=True)

selected_df.insert(
    0,
    "Machine_ID",
    machines["Machine_ID"].tolist(),
)


# 8. Kiem tra lai bang Prediction Engine
print("\nVerifying selected records...", flush=True)

for index, row in selected_df.iterrows():

    machine_data = {
        feature: row[feature]
        for feature in RAW_FEATURES
    }

    result = engine.run_prediction_engine(
        machine_data
    )

    actual_risk = result[
        "risk_assessment"
    ]["risk_level"]

    actual_probability = result[
        "failure_prediction"
    ]["failure_probability"]

    if actual_risk != row["risk_level"]:
        raise ValueError(
            f"Risk mismatch at row {index}"
        )

    if not np.isclose(
        actual_probability,
        row["failure_probability"],
        atol=1e-8,
        rtol=0,
    ):
        raise ValueError(
            f"Probability mismatch at row {index}"
        )


# 9. Tao file CSV de upload website
upload_columns = [
    "Machine_ID",
    *RAW_FEATURES,
]

upload_df = selected_df[upload_columns]

assert len(upload_df) == 50
assert upload_df["Machine_ID"].is_unique

assert (
    selected_df["risk_level"]
    .value_counts()
    .to_dict()
    == TARGET_COUNTS
)

upload_path = (
    DEMO_DIR / "demo_scenario_batch.csv"
)

upload_df.to_csv(
    upload_path,
    index=False,
    encoding="utf-8-sig",
)


# 10. Luu file doi chieu ket qua
preview_path = (
    DEMO_DIR / "demo_scenario_preview.csv"
)

selected_df.to_csv(
    preview_path,
    index=False,
    encoding="utf-8-sig",
)


# 11. Bao cao
print("\n" + "=" * 50)
print("DEMO SCENARIOS COMPLETED")
print("=" * 50)

print(f"Total records: {len(upload_df)}")

print("\nVerified risk distribution:")

for risk_level in TARGET_COUNTS:

    count = (
        selected_df["risk_level"] == risk_level
    ).sum()

    print(f"{risk_level}: {count}")

print("\nUpload file:")
print(upload_path)

print("\nPreview file:")
print(preview_path)

print("\nNo database changes were made.")

