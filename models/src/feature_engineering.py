import numpy as np


def add_features(df):
    """
    Tạo hai đặc trưng vận hành cho máy CNC.

    Đầu vào:
        df: DataFrame chứa các thông số vận hành gốc.

    Đầu ra:
        DataFrame có thêm temp_diff và power.
    """

    # Tạo bản sao để không thay đổi dữ liệu đầu vào
    result = df.copy()

    # Tính chênh lệch nhiệt độ (K)
    result["temp_diff"] = (
        result["Process temperature [K]"]
        - result["Air temperature [K]"]
    )

    # Tính công suất cơ học (W)
    # omega = 2*pi*rpm/60
    result["power"] = (
        result["Torque [Nm]"]
        * 2 * np.pi
        * result["Rotational speed [rpm]"]
        / 60
    )

    # Trả về dữ liệu sau Feature Engineering
    return result
