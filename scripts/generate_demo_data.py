
from pathlib import Path
from datetime import datetime, timedelta

import numpy as np
import pandas as pd


# 1. Cau hinh
PROJECT_ROOT = Path(__file__).resolve().parents[1]

DATASET_PATH = PROJECT_ROOT / "data" / "dataset_cnc_fe.csv"
OUTPUT_DIR = PROJECT_ROOT / "data" / "demo"

N_MACHINES = 50
N_DAYS = 30
RANDOM_SEED = 42

rng = np.random.default_rng(RANDOM_SEED)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# 2. Doc dataset goc
df = pd.read_csv(DATASET_PATH, sep=None, engine="python")

df.columns = df.columns.str.strip()

RAW_FEATURES = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]

missing = set(RAW_FEATURES) - set(df.columns)

if missing:
    raise ValueError(f"Missing columns: {missing}")

df = df[RAW_FEATURES].dropna().copy()

df["Type"] = df["Type"].str.strip().str.upper()

df = df[df["Type"].isin(["L", "M", "H"])]

print(f"Dataset rows: {len(df)}")


# 3. Chia nhom dieu kien van hanh
# Day la cac kich ban dau vao, khong phai nhan du doan.

numeric_features = RAW_FEATURES[1:-1]

p5 = df[numeric_features].quantile(0.05)
p95 = df[numeric_features].quantile(0.95)

abnormal_count = (
    (df[numeric_features] < p5)
    | (df[numeric_features] > p95)
).sum(axis=1)

stable_pool = df[abnormal_count == 0]
stress_pool = df[abnormal_count >= 1]
extreme_pool = df[abnormal_count >= 2]

pools = {
    "stable": stable_pool,
    "stress": stress_pool,
    "extreme": extreme_pool,
}

for name, pool in pools.items():
    if pool.empty:
        raise ValueError(f"Empty sampling pool: {name}")


# 4. Tao danh sach 50 may CNC
machines = []

for i in range(1, N_MACHINES + 1):

    if i <= 35:
        scenario = "stable"
    elif i <= 45:
        scenario = "stress"
    else:
        scenario = "extreme"

    machines.append({
        "Machine_ID": f"CNC-{i:03d}",
        "Machine_Name": f"May phay CNC {i:03d}",
        "Scenario": scenario,
    })

machines_df = pd.DataFrame(machines)


# 5. Tao lich su van hanh
today = datetime.now().replace(
    hour=8,
    minute=0,
    second=0,
    microsecond=0,
)

start_date = today - timedelta(days=N_DAYS)

records = []
batch_records = []

for machine in machines:

    wear = int(rng.integers(0, 100))

    # Tao 30 ngay lich su va 1 ngay kiem tra moi
    for day in range(N_DAYS + 1):

        scenario = machine["Scenario"]

        # Phan lon thoi gian may van hanh on dinh.
        # Cac kich ban bat loi xuat hien theo xac suat.
        if scenario == "stress" and rng.random() < 0.35:
            pool = stress_pool

        elif scenario == "extreme" and rng.random() < 0.50:
            pool = extreme_pool

        else:
            pool = stable_pool

        # Lay mau ca nhom thong so de giu tuong quan
        sample = pool.iloc[
            int(rng.integers(0, len(pool)))
        ]

        product_type = str(sample["Type"])

        # Mo phong thoi gian gia cong giua hai lan kiem tra
        wear += int(rng.integers(15, 46))

        # Mo phong thay dao
        if wear > 250:
            wear = int(rng.integers(0, 21))

        record = {
            "Machine_ID": machine["Machine_ID"],
            "Type": product_type,
            "Air temperature [K]": float(
                sample["Air temperature [K]"]
            ),
            "Process temperature [K]": float(
                sample["Process temperature [K]"]
            ),
            "Rotational speed [rpm]": int(
                sample["Rotational speed [rpm]"]
            ),
            "Torque [Nm]": float(
                sample["Torque [Nm]"]
            ),
            "Tool wear [min]": wear,
        }

        if day < N_DAYS:

            timestamp = (
                start_date
                + timedelta(days=day)
                + timedelta(minutes=int(rng.integers(0, 480)))
            )

            records.append({
                **record,
                "created_at": timestamp.strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
            })

        else:
            batch_records.append(record)


# 6. Chuyen thanh DataFrame
history_df = pd.DataFrame(records)
batch_df = pd.DataFrame(batch_records)

history_df = history_df.sort_values(
    ["created_at", "Machine_ID"]
).reset_index(drop=True)


# 7. Kiem tra du lieu
assert len(machines_df) == N_MACHINES
assert machines_df["Machine_ID"].is_unique

assert len(history_df) == N_MACHINES * N_DAYS
assert len(batch_df) == N_MACHINES

assert history_df.isna().sum().sum() == 0
assert batch_df.isna().sum().sum() == 0

assert history_df.groupby(
    "Machine_ID"
).size().eq(N_DAYS).all()

assert batch_df["Machine_ID"].is_unique


# 8. Luu cac file CSV
machines_df.to_csv(
    OUTPUT_DIR / "demo_machines.csv",
    index=False,
    encoding="utf-8-sig",
)

history_df.to_csv(
    OUTPUT_DIR / "demo_operating_data.csv",
    index=False,
    encoding="utf-8-sig",
)

batch_df.to_csv(
    OUTPUT_DIR / "demo_batch_test.csv",
    index=False,
    encoding="utf-8-sig",
)


# 9. In ket qua
print("\n" + "=" * 50)
print("DEMO DATA GENERATION COMPLETED")
print("=" * 50)

print(f"Machines: {len(machines_df)}")
print(f"Historical inspections: {len(history_df)}")
print(f"Batch test records: {len(batch_df)}")

print("\nProduct type distribution:")
print(history_df["Type"].value_counts())

print("\nScenario distribution:")
print(machines_df["Scenario"].value_counts())

print("\nOutput directory:")
print(OUTPUT_DIR)

print("\nNo database changes were made.")

