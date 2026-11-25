"""
CNC Prediction Engine.

Tích hợp:
1. Failure Prediction
2. Risk Assessment
3. Parameter Monitoring
4. SHAP Explainability
5. Inspection Recommendation

Sử dụng mô hình và cấu hình đã huấn luyện/lưu sẵn.
Không huấn luyện lại mô hình.
"""

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap


RAW_FEATURES = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]

MODEL_FEATURES = RAW_FEATURES + [
    "temp_diff",
    "power",
]

VALID_MACHINE_TYPES = {"L", "M", "H"}


class CNCPredictionEngine:
    """Prediction Engine độc lập cho ứng dụng CNC."""

    def __init__(self, project_root):

        # 1. Xác định thư mục dự án
        self.project_root = Path(project_root)

        final_dir = (
            self.project_root / "models" / "final"
        )

        # 2. Khai báo các tài nguyên bắt buộc
        resource_paths = {
            "model": final_dir / "random_forest_final.joblib",
            "metadata": final_dir / "model_metadata.json",
            "risk": final_dir / "risk_config.json",
            "reference": final_dir / "parameter_reference.json",
            "inspection": final_dir / "inspection_rules.json",
        }

        # 3. Kiểm tra file trước khi tải
        for name, path in resource_paths.items():
            if not path.is_file():
                raise FileNotFoundError(
                    f"Thiếu tài nguyên {name}: {path}"
                )

        # 4. Tải mô hình đã huấn luyện
        # Chỉ tải file joblib từ nguồn đáng tin cậy
        self.pipeline = joblib.load(
            resource_paths["model"]
        )

        # 5. Tải các cấu hình JSON
        def load_json(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)

        self.metadata = load_json(
            resource_paths["metadata"]
        )

        self.risk_config = load_json(
            resource_paths["risk"]
        )

        self.reference_config = load_json(
            resource_paths["reference"]
        )

        self.inspection_config = load_json(
            resource_paths["inspection"]
        )

        # 6. Lấy các thành phần trong Pipeline
        self.preprocessor = self.pipeline.named_steps[
            "preprocessing"
        ]

        self.rf_model = self.pipeline.named_steps[
            "model"
        ]

        # 7. Đọc các ngưỡng đã lưu
        self.binary_threshold = float(
            self.risk_config["binary_threshold"]
        )

        self.risk_t1 = float(
            self.risk_config["risk_thresholds"]["t1"]
        )

        self.risk_t2 = float(
            self.risk_config["risk_thresholds"]["t2"]
        )

        # 8. Kiểm tra cấu hình
        if not (
            0 <= self.risk_t1
            < self.risk_t2
            <= 1
        ):
            raise ValueError(
                "Cấu hình ngưỡng Risk không hợp lệ."
            )

        if not 0 <= self.binary_threshold <= 1:
            raise ValueError(
                "Ngưỡng dự đoán nhị phân không hợp lệ."
            )

        if not np.isclose(
            float(self.metadata["threshold"]),
            self.binary_threshold,
            atol=1e-12,
            rtol=0
        ):
            raise ValueError(
                "Ngưỡng trong Metadata và Risk Config khác nhau."
            )

        if list(self.metadata["feature_columns"]) != MODEL_FEATURES:
            raise ValueError(
                "Thứ tự đặc trưng không khớp Metadata."
            )

        self.class_labels = list(
            self.pipeline.classes_
        )

        if set(self.class_labels) != {0, 1}:
            raise ValueError(
                "Mô hình không phải phân loại nhị phân 0/1."
            )

        self.failure_class_index = (
            self.class_labels.index(1)
        )

        # 9. Lấy tên đặc trưng sau tiền xử lý
        self.encoded_features = list(
            self.preprocessor.get_feature_names_out()
        )

        if len(self.encoded_features) != 10:
            raise ValueError(
                "Số đặc trưng sau tiền xử lý không đúng."
            )

        # 10. Tạo ánh xạ về tám đặc trưng gốc
        self.feature_mapping = {}

        for encoded_name in self.encoded_features:

            if encoded_name.startswith(
                "categorical__Type_"
            ):
                original_name = "Type"

            elif encoded_name.startswith(
                "numerical__"
            ):
                original_name = encoded_name.replace(
                    "numerical__", "", 1
                )

            else:
                raise ValueError(
                    f"Đặc trưng không hợp lệ: {encoded_name}"
                )

            self.feature_mapping[
                encoded_name
            ] = original_name

        if set(self.feature_mapping.values()) != set(
            MODEL_FEATURES
        ):
            raise ValueError(
                "Ánh xạ đặc trưng không đầy đủ."
            )

        # 11. Lấy các quy tắc đã lưu
        self.parameter_configs = (
            self.reference_config["parameters"]
        )

        self.parameter_rules = (
            self.inspection_config["parameter_rules"]
        )

        self.risk_actions = (
            self.inspection_config["risk_level_actions"]
        )

        if set(self.parameter_configs) != (
            set(MODEL_FEATURES) - {"Type"}
        ):
            raise ValueError(
                "Danh sách thông số tham chiếu không đúng."
            )

        if set(self.risk_actions) != {
            "Normal", "Warning", "Danger"
        }:
            raise ValueError(
                "Thiếu hướng dẫn cho mức cảnh báo."
            )

        for feature in self.parameter_configs:
            if feature not in self.parameter_rules:
                raise ValueError(
                    f"Thiếu quy tắc: {feature}"
                )

            for status in ("Dưới P5", "Trên P95"):
                if status not in self.parameter_rules[feature]:
                    raise ValueError(
                        f"Thiếu quy tắc {feature}: {status}"
                    )

        # 12. Khởi tạo Local SHAP Explainer
        self.shap_explainer = shap.TreeExplainer(
            self.rf_model,
            feature_perturbation="tree_path_dependent",
            model_output="raw"
        )

    def prepare_input(self, machine_data):
        """Kiểm tra sáu thông số và tạo tám đặc trưng."""

        if not isinstance(machine_data, dict):
            raise TypeError(
                "Đầu vào phải là dictionary."
            )

        missing = [
            feature
            for feature in RAW_FEATURES
            if feature not in machine_data
        ]

        if missing:
            raise ValueError(
                f"Thiếu thông số: {missing}"
            )

        machine_type = machine_data["Type"]

        if not isinstance(machine_type, str):
            raise ValueError(
                "Type phải là chuỗi L, M hoặc H."
            )

        machine_type = machine_type.strip().upper()

        if machine_type not in VALID_MACHINE_TYPES:
            raise ValueError(
                "Type chỉ được là L, M hoặc H."
            )

        prepared = {"Type": machine_type}

        for feature in RAW_FEATURES[1:]:

            value = machine_data[feature]

            if isinstance(value, (bool, np.bool_)):
                raise ValueError(
                    f"{feature} không được là Boolean."
                )

            try:
                value = float(value)
            except (TypeError, ValueError):
                raise ValueError(
                    f"{feature} phải là giá trị số."
                )

            if not np.isfinite(value):
                raise ValueError(
                    f"{feature} phải là số hữu hạn."
                )

            prepared[feature] = value

        for feature in (
            "Air temperature [K]",
            "Process temperature [K]"
        ):
            if prepared[feature] <= 0:
                raise ValueError(
                    f"{feature} phải lớn hơn 0 K."
                )

        for feature in (
            "Rotational speed [rpm]",
            "Torque [Nm]",
            "Tool wear [min]"
        ):
            if prepared[feature] < 0:
                raise ValueError(
                    f"{feature} không được âm."
                )

        prepared["temp_diff"] = (
            prepared["Process temperature [K]"]
            - prepared["Air temperature [K]"]
        )

        prepared["power"] = (
            prepared["Torque [Nm]"]
            * 2
            * np.pi
            * prepared["Rotational speed [rpm]"]
            / 60
        )

        if not np.isfinite(
            prepared["temp_diff"]
        ) or not np.isfinite(
            prepared["power"]
        ):
            raise ValueError(
                "Đặc trưng phát sinh không hợp lệ."
            )

        return pd.DataFrame(
            [prepared],
            columns=MODEL_FEATURES
        )

    def classify_risk(self, probability):
        """Phân loại Normal, Warning hoặc Danger."""

        if probability < self.risk_t1:
            return "Normal"

        if probability < self.risk_t2:
            return "Warning"

        return "Danger"

    @staticmethod
    def parameter_status(value, p5, p95):
        """So sánh giá trị với khoảng tham chiếu."""

        if value < p5:
            return "Dưới P5"

        if value > p95:
            return "Trên P95"

        return "Trong khoảng tham chiếu"

    def monitor_parameters(self, input_df):
        """Kiểm tra bảy thông số vận hành."""

        machine_row = input_df.iloc[0]
        rows = []

        for feature, reference in (
            self.parameter_configs.items()
        ):
            value = float(machine_row[feature])
            p5 = float(reference["p5"])
            p95 = float(reference["p95"])

            rows.append({
                "Thông số": feature,
                "Giá trị máy": value,
                "P5": p5,
                "P95": p95,
                "Trạng thái": self.parameter_status(
                    value, p5, p95
                )
            })

        return pd.DataFrame(rows)

    def explain_prediction(
        self,
        input_df,
        failure_probability
    ):
        """Tính Local SHAP cho lớp hỏng 1."""

        transformed = self.preprocessor.transform(
            input_df
        )

        if hasattr(transformed, "toarray"):
            transformed = transformed.toarray()

        transformed = np.asarray(
            transformed,
            dtype=float
        )

        explanation = self.shap_explainer(
            transformed,
            check_additivity=True
        )

        values = np.asarray(
            explanation.values
        )

        bases = np.asarray(
            explanation.base_values
        )

        if values.shape != (1, 10, 2):
            raise ValueError(
                "Kích thước SHAP không đúng."
            )

        if bases.shape != (1, 2):
            raise ValueError(
                "Kích thước SHAP Base Value không đúng."
            )

        class_values = values[
            0, :, self.failure_class_index
        ]

        base_value = float(
            bases[0, self.failure_class_index]
        )

        aggregated = {
            feature: 0.0
            for feature in MODEL_FEATURES
        }

        for encoded_name, shap_value in zip(
            self.encoded_features,
            class_values
        ):
            original_name = self.feature_mapping[
                encoded_name
            ]

            aggregated[original_name] += float(
                shap_value
            )

        shap_series = pd.Series(
            aggregated,
            dtype=float
        )

        reconstructed = float(
            base_value + shap_series.sum()
        )

        if not np.isclose(
            reconstructed,
            failure_probability,
            atol=1e-8,
            rtol=0
        ):
            raise ValueError(
                "SHAP không khôi phục đúng điểm dự đoán."
            )

        contributions = pd.DataFrame({
            "Feature": MODEL_FEATURES,
            "Feature_Value": [
                input_df.iloc[0][feature]
                for feature in MODEL_FEATURES
            ],
            "SHAP_Value": [
                shap_series[feature]
                for feature in MODEL_FEATURES
            ]
        })

        contributions["Abs_SHAP"] = (
            contributions["SHAP_Value"].abs()
        )

        contributions = contributions.sort_values(
            "Abs_SHAP",
            ascending=False
        ).reset_index(drop=True)

        waterfall = shap.Explanation(
            values=shap_series.values,
            base_values=base_value,
            data=input_df.iloc[0][
                MODEL_FEATURES
            ].values,
            feature_names=MODEL_FEATURES
        )

        return {
            "failure_probability": failure_probability,
            "base_value": base_value,
            "reconstructed_probability": reconstructed,
            "shap_values": shap_series,
            "contributions": contributions,
            "waterfall_explanation": waterfall
        }

    def recommend_inspection(
        self,
        parameter_results,
        risk_level
    ):
        """Tạo khuyến nghị từ các quy tắc đã lưu."""

        general_action = self.risk_actions[
            risk_level
        ]

        abnormal = parameter_results[
            parameter_results["Trạng thái"].isin(
                ["Dưới P5", "Trên P95"]
            )
        ]

        rows = []

        for _, row in abnormal.iterrows():
            feature = row["Thông số"]
            status = row["Trạng thái"]

            recommendation = self.parameter_rules[
                feature
            ][status]

            rows.append({
                "Thông số": feature,
                "Giá trị máy": row["Giá trị máy"],
                "Trạng thái": status,
                "Khuyến nghị kiểm tra": recommendation
            })

        recommendation_df = pd.DataFrame(
            rows,
            columns=[
                "Thông số",
                "Giá trị máy",
                "Trạng thái",
                "Khuyến nghị kiểm tra"
            ]
        )

        return {
            "risk_level": risk_level,
            "general_action": general_action,
            "abnormal_parameter_count": len(abnormal),
            "recommendations": recommendation_df
        }

    def run_prediction_engine(self, machine_data):
        """Chạy toàn bộ năm chức năng trong một lần."""

        # 1. Feature Engineering
        input_df = self.prepare_input(
            machine_data
        )

        # 2. Failure Prediction
        probability = float(
            self.pipeline.predict_proba(
                input_df
            )[0, self.failure_class_index]
        )

        prediction = int(
            probability >= self.binary_threshold
        )

        prediction_label = (
            "Dự đoán có nguy cơ hư hỏng"
            if prediction == 1
            else "Dự đoán chưa có nguy cơ hư hỏng"
        )

        # 3. Risk Assessment
        risk_level = self.classify_risk(
            probability
        )

        # 4. Parameter Monitoring
        parameters = self.monitor_parameters(
            input_df
        )

        # 5. SHAP Explainability
        shap_result = self.explain_prediction(
            input_df,
            probability
        )

        # 6. Inspection Recommendation
        inspection = self.recommend_inspection(
            parameters,
            risk_level
        )

        # 7. Trả về kết quả tổng hợp
        return {
            "input_data": input_df,
            "failure_prediction": {
                "failure_probability": probability,
                "binary_threshold": self.binary_threshold,
                "prediction": prediction,
                "prediction_label": prediction_label
            },
            "risk_assessment": {
                "risk_level": risk_level,
                "t1": self.risk_t1,
                "t2": self.risk_t2
            },
            "parameter_monitoring": parameters,
            "shap_explanation": shap_result,
            "inspection_recommendation": inspection
        }
