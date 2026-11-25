
"""
CNC MachineCare
Train a new Random Forest model for Python 3.14.

IMPORTANT:
- Does not load the old sklearn 1.6.1 model.
- Recalculates evaluation metrics and P5-P95.
- Keeps a backup of original model and configurations.
- Verifies prediction and SHAP before replacing files.
"""

import sys
import json
import shutil

from pathlib import Path
from datetime import datetime

import numpy as np
import pandas as pd
import joblib
import shap
import sklearn

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    fbeta_score,
    average_precision_score
)


# ==================================================
# 1. PROJECT PATHS
# ==================================================

ROOT = Path(__file__).resolve().parent.parent

FINAL_DIR = ROOT / "models" / "final"

CANDIDATE_DIR = ROOT / "models" / "py314_candidate"


# ==================================================
# 2. FEATURE COLUMNS
# ==================================================

FEATURES = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
    "temp_diff",
    "power"
]

NUMERIC_FEATURES = FEATURES[1:]

ORIGINAL_FILES = [
    "random_forest_final.joblib",
    "model_metadata.json",
    "risk_config.json",
    "parameter_reference.json"
]


# ==================================================
# 3. LOAD DATASET
# ==================================================

def load_dataset():

    paths = [
        ROOT / "data" / "dataset_cnc_fe.csv",
        ROOT / "data" / "ai4i2020.csv",
        ROOT / "dataset_cnc_fe.csv",
        ROOT / "ai4i2020.csv"
    ]

    dataset_path = next(
        (path for path in paths if path.is_file()),
        None
    )

    if dataset_path is None:
        raise FileNotFoundError(
            "Khong tim thay dataset! "
            "Hay dat ai4i2020.csv trong thu muc data/."
        )

    df = pd.read_csv(
        dataset_path,
        sep=None,
        engine="python",
        encoding="utf-8-sig"
    )

    required = FEATURES[:6] + ["Machine failure"]

    missing = [
        column
        for column in required
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Dataset thieu cot: {missing}"
        )

    # Validate Type
    df["Type"] = (
        df["Type"]
        .astype(str)
        .str.strip()
        .str.upper()
    )

    if not df["Type"].isin(["L", "M", "H"]).all():
        raise ValueError(
            "Type chi duoc chua L, M, H."
        )

    # Convert numeric columns
    for column in FEATURES[1:6]:
        df[column] = pd.to_numeric(
            df[column],
            errors="raise"
        )

    # Feature Engineering
    df["temp_diff"] = (
        df["Process temperature [K]"]
        - df["Air temperature [K]"]
    )

    df["power"] = (
        df["Torque [Nm]"]
        * 2
        * np.pi
        * df["Rotational speed [rpm]"]
        / 60
    )

    # Validate numeric data
    values = df[NUMERIC_FEATURES].to_numpy(
        dtype=float
    )

    if not np.isfinite(values).all():
        raise ValueError(
            "Dataset co gia tri khong hop le."
        )

    X = df[FEATURES].copy()

    y = pd.to_numeric(
        df["Machine failure"],
        errors="raise"
    ).astype(int)

    if set(y.unique()) != {0, 1}:
        raise ValueError(
            "Machine failure phai co 2 lop 0 va 1."
        )

    print("Dataset:", dataset_path)
    print("Tong so dong:", len(df))
    print("So dac trung:", len(FEATURES))

    return X, y, dataset_path


# ==================================================
# 4. CREATE MODEL PIPELINE
# ==================================================

def create_pipeline():

    # OneHotEncoder for Type:
    # Type L/M/H -> 3 columns

    preprocessor = ColumnTransformer(
        transformers=[
            (
                "categorical",

                OneHotEncoder(
                    handle_unknown="ignore",
                    sparse_output=False
                ),

                ["Type"]
            ),

            (
                "numerical",
                "passthrough",
                NUMERIC_FEATURES
            )
        ],

        remainder="drop",
        sparse_threshold=0
    )

    # Random Forest
    # This is a NEW model, not the old saved estimator.

    classifier = RandomForestClassifier(
        n_estimators=300,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=-1
    )

    pipeline = Pipeline([
        ("preprocessing", preprocessor),
        ("model", classifier)
    ])

    return pipeline


# ==================================================
# 5. VERIFY MODEL AND SHAP
# ==================================================

def verify_model(pipeline, X_test):

    preprocessor = pipeline.named_steps[
        "preprocessing"
    ]

    rf_model = pipeline.named_steps["model"]

    feature_names = list(
        preprocessor.get_feature_names_out()
    )

    # 3 encoded Type + 7 numeric features
    if len(feature_names) != 10:
        raise RuntimeError(
            "Model phai co 10 dac trung sau encoding."
        )

    for name in feature_names:

        valid = (
            name.startswith("categorical__Type_")
            or name.startswith("numerical__")
        )

        if not valid:
            raise RuntimeError(
                f"Ten dac trung khong hop le: {name}"
            )

    sample = X_test.iloc[:2]

    transformed = preprocessor.transform(
        sample
    )

    transformed = np.asarray(
        transformed,
        dtype=float
    )

    if transformed.shape != (2, 10):
        raise RuntimeError(
            "Kich thuoc du lieu sau xu ly khong dung."
        )

    probabilities = pipeline.predict_proba(
        sample
    )[:, 1]

    # SHAP verification
    explainer = shap.TreeExplainer(
        rf_model,
        feature_perturbation="tree_path_dependent",
        model_output="raw"
    )

    explanation = explainer(
        transformed,
        check_additivity=True
    )

    values = np.asarray(
        explanation.values
    )

    base_values = np.asarray(
        explanation.base_values
    )

    if values.shape != (2, 10, 2):
        raise RuntimeError(
            f"SHAP values shape khong dung: {values.shape}"
        )

    if base_values.shape != (2, 2):
        raise RuntimeError(
            "SHAP base values shape khong dung."
        )

    reconstructed = (
        base_values[:, 1]
        + values[:, :, 1].sum(axis=1)
    )

    if not np.allclose(
        probabilities,
        reconstructed,
        atol=1e-8,
        rtol=0
    ):
        raise RuntimeError(
            "SHAP khong khoi phuc dung diem du doan."
        )

    print("OK - Model predicts successfully.")
    print("OK - Encoded feature count: 10.")
    print("OK - SHAP additivity verified.")


# ==================================================
# 6. TRAIN RANDOM FOREST
# ==================================================

def main():

    # Check Python
    if sys.version_info[:2] != (3, 14):
        raise RuntimeError(
            "Hay chay script bang Python 3.14."
        )

    if sklearn.__version__ != "1.9.1":
        raise RuntimeError(
            "Hay cai scikit-learn==1.9.1."
        )

    print("Python:", sys.version.split()[0])
    print("scikit-learn:", sklearn.__version__)

    X, y, dataset_path = load_dataset()

    # Split Train / Test: 80/20
    X_train, X_test, y_train, y_test = train_test_split(
        X,
        y,
        test_size=0.2,
        stratify=y,
        random_state=42
    )

    # Inner validation for binary threshold
    X_sub, X_val, y_sub, y_val = train_test_split(
        X_train,
        y_train,
        test_size=0.25,
        stratify=y_train,
        random_state=42
    )

    print("\nTraining preliminary Random Forest...")

    preliminary = create_pipeline()

    preliminary.fit(
        X_sub,
        y_sub
    )

    val_scores = preliminary.predict_proba(
        X_val
    )[:, 1]

    # Select binary threshold using validation F2
    thresholds = np.linspace(
        0.05,
        0.95,
        181
    )

    threshold = max(
        thresholds,

        key=lambda t: fbeta_score(
            y_val,
            val_scores >= t,
            beta=2,
            zero_division=0
        )
    )

    threshold = round(
        float(threshold),
        3
    )

    print("New binary threshold:", threshold)

    # Train final model on entire training set
    print("\nTraining final Random Forest...")

    pipeline = create_pipeline()

    pipeline.fit(
        X_train,
        y_train
    )

    # Validate SHAP and pipeline structure
    verify_model(
        pipeline,
        X_test
    )

    # Evaluate on held-out Test
    probabilities = pipeline.predict_proba(
        X_test
    )[:, 1]

    predictions = (
        probabilities >= threshold
    ).astype(int)

    metrics = {
        "accuracy": float(
            accuracy_score(y_test, predictions)
        ),

        "precision": float(
            precision_score(
                y_test,
                predictions,
                zero_division=0
            )
        ),

        "recall": float(
            recall_score(
                y_test,
                predictions,
                zero_division=0
            )
        ),

        "f1": float(
            f1_score(
                y_test,
                predictions,
                zero_division=0
            )
        ),

        "f2": float(
            fbeta_score(
                y_test,
                predictions,
                beta=2,
                zero_division=0
            )
        ),

        "average_precision": float(
            average_precision_score(
                y_test,
                probabilities
            )
        )
    }

    print("\nNEW TEST METRICS:")

    print(
        json.dumps(
            metrics,
            indent=2
        )
    )

    # ==========================================
    # 7. CREATE NEW METADATA
    # ==========================================

    metadata = {
        "model_name": "Random Forest",

        "model_type": "RandomForestClassifier",

        "threshold": threshold,

        "target_column": "Machine failure",

        "positive_class": 1,

        "negative_class": 0,

        "feature_columns": FEATURES,

        "feature_engineering": {
            "temp_diff":
                "Process temperature [K] - Air temperature [K]",

            "power":
                "Torque [Nm] * 2 * pi * Rotational speed [rpm] / 60"
        },

        "training": {
            "train_samples": len(X_train),

            "test_samples": len(X_test),

            "random_state": 42,

            "dataset": dataset_path.name,

            "method":
                "RF retrained on Python 3.14; "
                "threshold selected on inner validation"
        },

        "test_metrics": metrics,

        "sklearn_version": sklearn.__version__,

        "notes":
            "New model trained on Python 3.14. "
            "Previous model metrics do not apply."
    }

    # ==========================================
    # 8. UPDATE RISK CONFIG
    # ==========================================

    with open(
        FINAL_DIR / "risk_config.json",
        "r",
        encoding="utf-8"
    ) as f:

        risk_config = json.load(f)

    risk_config["binary_threshold"] = threshold

    risk_config["threshold_source"] = (
        "Inner validation F2 for new model"
    )

    risk_config["threshold_status"] = (
        "retrained_not_calibrated"
    )

    risk_config["notes"] = (
        "Normal/Warning/Danger thresholds are "
        "carried over from the original configuration. "
        "These risk bands have not been revalidated "
        "for the new model. Model scores are not "
        "calibrated real-world failure probabilities."
    )

    # Old evaluation must not be reused
    risk_config.pop(
        "test_evaluation",
        None
    )

    # ==========================================
    # 9. RECALCULATE P5-P95 FROM TRAIN
    # ==========================================

    parameter_reference = {
        "description":
            "Statistical P5-P95 reference for new model",

        "source": "X_train",

        "method": "P5-P95",

        "sample_count": len(X_train),

        "parameters": {}
    }

    for feature in NUMERIC_FEATURES:

        series = X_train[feature]

        parameter_reference["parameters"][feature] = {
            "min": float(series.min()),

            "p5": float(series.quantile(0.05)),

            "median": float(series.median()),

            "p95": float(series.quantile(0.95)),

            "max": float(series.max())
        }

    # ==========================================
    # 10. SAVE CANDIDATE FILES
    # ==========================================

    CANDIDATE_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    candidate_model = (
        CANDIDATE_DIR /
        "random_forest_final.joblib"
    )

    joblib.dump(
        pipeline,
        candidate_model
    )

    new_configs = {
        "model_metadata.json": metadata,
        "risk_config.json": risk_config,
        "parameter_reference.json": parameter_reference
    }

    for filename, content in new_configs.items():

        path = CANDIDATE_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as f:

            json.dump(
                content,
                f,
                ensure_ascii=False,
                indent=2
            )

    # ==========================================
    # 11. RELOAD AND VERIFY NEW MODEL
    # ==========================================

    reloaded = joblib.load(
        candidate_model
    )

    verify_model(
        reloaded,
        X_test
    )

    old_scores = pipeline.predict_proba(
        X_test.iloc[:10]
    )

    new_scores = reloaded.predict_proba(
        X_test.iloc[:10]
    )

    if not np.allclose(
        old_scores,
        new_scores
    ):
        raise RuntimeError(
            "Saved model differs from trained model."
        )

    print("\nCandidate model verified successfully.")

    # ==========================================
    # 12. BACKUP ORIGINAL FILES
    # ==========================================

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    backup_dir = (
        ROOT / "models" /
        f"backup_sklearn_1_6_1_{timestamp}"
    )

    backup_dir.mkdir(
        parents=True,
        exist_ok=False
    )

    for filename in ORIGINAL_FILES:

        original = FINAL_DIR / filename

        if not original.is_file():
            raise FileNotFoundError(
                f"Original file missing: {original}"
            )

        shutil.copy2(
            original,
            backup_dir / filename
        )

    print("\nBACKUP CREATED:")
    print(backup_dir)

    # ==========================================
    # 13. REPLACE WITH NEW FILES
    # ==========================================

    for filename in ORIGINAL_FILES:

        shutil.copy2(
            CANDIDATE_DIR / filename,
            FINAL_DIR / filename
        )

    print("\nSUCCESS!")
    print("Model updated for Python 3.14.")
    print("Metadata updated.")
    print("Risk configuration updated.")
    print("P5-P95 references updated.")

    print("\nOld model backup:")
    print(backup_dir)

    print("\nNext step:")
    print(
        "Run FastAPI using the current "
        "Python 3.14 environment."
    )


# ==================================================
# MAIN
# ==================================================

if __name__ == "__main__":
    main()
