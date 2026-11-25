
# CNC MachineCare

## 1. Giới thiệu đề tài

**Ứng dụng Machine Learning trong dự đoán tình trạng hư hỏng máy phay CNC công nghiệp dựa trên dữ liệu vận hành.**

CNC MachineCare là hệ thống hỗ trợ dự đoán nguy cơ hư hỏng, đánh giá rủi ro, phân tích thông số vận hành và quản lý công việc bảo trì máy CNC.

Hệ thống tích hợp mô hình Random Forest đã huấn luyện với Backend FastAPI, Frontend và cơ sở dữ liệu SQLite.

Dự án được xây dựng phục vụ nghiên cứu, học tập và minh họa khả năng ứng dụng Machine Learning trong bảo trì dự đoán (Predictive Maintenance).

---

## 2. Chức năng hệ thống

| Chức năng | Mô tả |
|---|---|
| Dashboard | Tổng quan số lượng và trạng thái thiết bị |
| Device Management | Quản lý danh sách máy CNC |
| Single Prediction | Dự đoán từ một bản ghi vận hành |
| Batch Prediction | Dự đoán hàng loạt từ file dữ liệu |
| Risk Assessment | Phân loại Normal, Warning và Danger |
| Parameter Monitoring | Đối chiếu thông số với khoảng tham chiếu P5–P95 |
| SHAP Explainability | Giải thích đóng góp của đặc trưng vào dự đoán |
| Inspection Recommendation | Đề xuất nội dung kiểm tra thiết bị |
| Inspection History | Lưu trữ và tra cứu lịch sử kiểm tra |
| Maintenance Management | Lập lịch và quản lý công việc bảo trì |
| Reports and Statistics | Thống kê rủi ro và xu hướng vận hành |
| Data Export | Xuất dữ liệu phục vụ báo cáo |

---

## 3. Kiến trúc hệ thống

```mermaid
flowchart TD
    A[Người sử dụng] <--> B[Frontend]
    B <-->|HTTP REST API| C[FastAPI Backend]
    C <--> D[Prediction Engine]
    D <--> E[Random Forest Pipeline]
    D --> F[Risk Assessment]
    D --> G[Parameter Monitoring]
    D --> H[SHAP Explainability]
    D --> I[Inspection Recommendation]
    C <--> J[(SQLite Database)]
    F --> I
    G --> I
```

### 3.1. Frontend

Giao diện được xây dựng bằng HTML, CSS và JavaScript.

Frontend tiếp nhận dữ liệu đầu vào, gửi yêu cầu tới Backend và hiển thị kết quả dự đoán, biểu đồ, lịch sử kiểm tra và lịch bảo trì.

### 3.2. Backend

Backend sử dụng Python và FastAPI để:

- Kiểm tra tính hợp lệ của dữ liệu.
- Tiếp nhận yêu cầu dự đoán.
- Gọi Prediction Engine.
- Quản lý thiết bị và công việc bảo trì.
- Lưu trữ kết quả kiểm tra.
- Cung cấp dữ liệu thống kê và báo cáo.

### 3.3. Prediction Engine

Prediction Engine điều phối các thành phần Machine Learning và xử lý kết quả dự đoán.

Hệ thống sử dụng mô hình đã huấn luyện và các file cấu hình có sẵn, không huấn luyện lại mô hình khi khởi động website.

### 3.4. Database

SQLite lưu trữ thông tin thiết bị, lịch sử dự đoán và công việc bảo trì.

---

## 4. Machine Learning

### 4.1. Bài toán

- Phương pháp: Supervised Learning.
- Dạng bài toán: Binary Classification.
- Mô hình triển khai: Random Forest.
- Nhãn 0: Không dự đoán hư hỏng.
- Nhãn 1: Dự đoán có nguy cơ hư hỏng.

### 4.2. Dữ liệu đầu vào

| Đặc trưng | Ý nghĩa | Đơn vị |
|---|---|---|
| Type | Loại sản phẩm L, M hoặc H | - |
| Air temperature | Nhiệt độ không khí | K |
| Process temperature | Nhiệt độ quá trình | K |
| Rotational speed | Tốc độ quay | rpm |
| Torque | Mô-men xoắn | Nm |
| Tool wear | Thời gian mòn dao | phút |

Type là loại sản phẩm trong dataset, không phải mã định danh máy CNC.

### 4.3. Feature Engineering

Hệ thống tạo thêm hai đặc trưng:

**Temperature Difference**

temp_diff = Process temperature - Air temperature

Đơn vị: K.

**Mechanical Power**

power = Torque × 2 × π × Rotational speed / 60

Đơn vị: W.

Tổng cộng có 8 đặc trưng trước bước mã hóa và tiền xử lý của Pipeline.

### 4.4. Prediction Pipeline

```mermaid
flowchart TD
    A[6 đặc trưng đầu vào]
    A --> B[Kiểm tra dữ liệu]
    B --> C[Feature Engineering]
    C --> D[8 đặc trưng]
    D --> E[Preprocessing]
    E --> F[Random Forest]
    F --> G[Điểm dự đoán]
    G --> H[Binary Classification]
    G --> I[Risk Assessment]
    G --> J[SHAP Explainability]
    D --> K[Parameter Monitoring]
    I --> L[Inspection Recommendation]
    K --> L
```

### 4.5. Failure Prediction

Random Forest sử dụng predict_proba để tạo điểm dự đoán cho lớp hư hỏng.

Kết quả phân loại nhị phân được xác định bằng ngưỡng binary_threshold đã lưu trong cấu hình mô hình.

Giá trị failure_probability là điểm dự đoán của mô hình, chưa được xác nhận là xác suất hư hỏng đã hiệu chuẩn.

### 4.6. Risk Assessment

| Mức rủi ro | Điều kiện |
|---|---|
| Normal | p < t1 |
| Warning | t1 ≤ p < t2 |
| Danger | p ≥ t2 |

Trong đó:

- p: Điểm dự đoán của mô hình.
- t1: Ngưỡng cảnh báo.
- t2: Ngưỡng nguy cơ cao.

Các ngưỡng đang sử dụng được đọc từ models/final/risk_config.json.

Phân loại nhị phân và phân loại mức rủi ro là hai cơ chế có mục đích khác nhau.

### 4.7. Parameter Monitoring

Hệ thống đối chiếu các thông số vận hành với khoảng tham chiếu P5–P95.

- P5: Phân vị thứ 5.
- P95: Phân vị thứ 95.

Các trạng thái gồm:

- Dưới P5.
- Trong khoảng tham chiếu.
- Trên P95.

Khoảng P5–P95 là khoảng tham chiếu thống kê, không phải giới hạn an toàn kỹ thuật của nhà sản xuất.

### 4.8. SHAP Explainability

SHAP (SHapley Additive exPlanations) được sử dụng để giải thích mức độ đóng góp của các đặc trưng vào kết quả dự đoán.

- SHAP dương: Đóng góp làm tăng điểm dự đoán hư hỏng.
- SHAP âm: Đóng góp làm giảm điểm dự đoán hư hỏng.

SHAP giải thích hành vi của mô hình, không chứng minh quan hệ nhân quả hoặc nguyên nhân hư hỏng thực tế.

### 4.9. Inspection Recommendation

Khuyến nghị kiểm tra được xây dựng dựa trên:

- Mức rủi ro của thiết bị.
- Các thông số nằm ngoài khoảng tham chiếu.
- Quy tắc trong inspection_rules.json.

Khuyến nghị có mục đích hỗ trợ người sử dụng xác định nội dung cần kiểm tra.

### 4.10. Cấu hình mô hình triển khai

- Model: RandomForestClassifier.
- Training samples: 8000.
- Test samples: 2000.
- Random state: 42.
- Scikit-learn version: 1.9.1.
- Binary threshold: 0.42.
- Risk threshold t1: 0.20.
- Risk threshold t2: 0.70.
- Threshold selection: Inner Validation F2-score.

### 4.11. Kết quả đánh giá trên Test Set

| Metric | Value |
|---|---:|
| Accuracy | 0.9915 |
| Precision | 0.9180 |
| Recall | 0.8235 |
| F1-score | 0.8682 |
| F2-score | 0.8408 |
| Average Precision | 0.8567 |

Nguồn: models/final/model_metadata.json.

Các kết quả trên thuộc mô hình Random Forest mới
được huấn luyện cho môi trường Python 3.14.

Kết quả đánh giá của mô hình trước đó không áp dụng
cho phiên bản mô hình hiện tại.

### 4.12. Giới hạn của cấu hình rủi ro

Ngưỡng phân loại nhị phân 0.42 được lựa chọn
dựa trên F2-score của tập Inner Validation.

Hai ngưỡng rủi ro 0.20 và 0.70 được kế thừa
từ cấu hình ban đầu và chưa được tái kiểm định
trên mô hình mới.

Điểm dự đoán của mô hình chưa được hiệu chuẩn
thành xác suất hư hỏng thực tế.

Các mức rủi ro chỉ phục vụ hỗ trợ đánh giá
và minh họa trong phạm vi nghiên cứu.


---

## 5. Công nghệ sử dụng

| Thành phần | Công nghệ |
|---|---|
| Programming Language | Python 3.14.0 |
| Backend | FastAPI |
| ASGI Server | Uvicorn |
| Data Validation | Pydantic |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| Data Processing | Pandas, NumPy |
| Machine Learning | Scikit-learn |
| Explainable AI | SHAP |
| Model Serialization | Joblib |
| API Documentation | Swagger UI |

Môi trường Windows đã được kiểm thử với các phiên bản thư viện ghi trong requirements.txt.

---

## 6. Cấu trúc thư mục

```text
CNC_Backend/
|
|-- backend/
|   |-- main.py
|   |-- __init__.py
|   |-- database/
|       |-- connection.py
|       |-- init_db.py
|       |-- __init__.py
|       |-- machinecare.db
|
|-- frontend/
|   |-- index.html
|   |-- css/
|   |   |-- style.css
|   |-- js/
|       |-- main.js
|
|-- models/
|   |-- final/
|   |   |-- random_forest_final.joblib
|   |   |-- model_metadata.json
|   |   |-- risk_config.json
|   |   |-- parameter_reference.json
|   |   |-- inspection_rules.json
|   |
|   |-- src/
|       |-- feature_engineering.py
|       |-- prediction_engine.py
|
|-- data/
|   |-- dataset_cnc_fe.csv
|   |-- demo/
|       |-- demo_machines.csv
|       |-- demo_operating_data.csv
|       |-- demo_batch_test.csv
|       |-- demo_scenario_batch.csv
|       |-- demo_scenario_preview.csv
|
|-- scripts/
|   |-- retrain_py314.py
|   |-- generate_demo_data.py
|   |-- seed_demo_data.py
|   |-- generate_demo_scenarios.py
|   |-- seed_demo_maintenance.py
|
|-- backups/
|-- .gitignore
|-- README.md
|-- requirements.txt
|-- requirements-lock.txt
```

### 6.1. Tài nguyên mô hình

| File | Nhiệm vụ |
|---|---|
| random_forest_final.joblib | Pipeline mô hình đã huấn luyện |
| model_metadata.json | Thông tin và cấu hình mô hình |
| risk_config.json | Ngưỡng phân loại và đánh giá rủi ro |
| parameter_reference.json | Khoảng tham chiếu thông số |
| inspection_rules.json | Quy tắc khuyến nghị kiểm tra |
| prediction_engine.py | Điều phối quy trình dự đoán |

### 6.2. File không đưa lên GitHub

- Môi trường ảo .venv và .venv_old.
- Bộ nhớ đệm __pycache__.
- Cấu hình IDE cá nhân.
- Database SQLite.
- Các bản sao lưu trong backups.
- File chứa biến môi trường và thông tin bí mật.

Database demo hoàn chỉnh được cung cấp riêng khi cần.

---

## 7. Dataset và dữ liệu demo

### 7.1. Dataset nghiên cứu

File data/dataset_cnc_fe.csv chứa 10.000 bản ghi vận hành, bao gồm dữ liệu đầu vào, nhãn hư hỏng và các đặc trưng đã được bổ sung.

Dataset được sử dụng phục vụ nghiên cứu và xây dựng các tình huống demo.

### 7.2. Dữ liệu mô phỏng

Bộ dữ liệu demo được xây dựng bằng cách lựa chọn và kết hợp các mẫu vận hành từ dataset để tạo lịch sử kiểm tra cho 50 máy CNC giả lập.

Kết quả dự đoán được tính bằng Prediction Engine thực tế.

Không gán thủ công điểm dự đoán, mức rủi ro hoặc giá trị SHAP.

### 7.3. Quy mô Database demo ban đầu

| Nội dung | Số lượng |
|---|---:|
| Máy CNC | 50 |
| Lượt kiểm tra lịch sử ban đầu | 1500 |
| Lượt kiểm tra bổ sung | 50 |
| Tổng lượt kiểm tra | 1550 |
| Công việc bảo trì | 30 |

### 7.4. Trạng thái thiết bị

Trạng thái được xác định từ lần kiểm tra gần nhất của từng máy tại thời điểm hoàn thiện bộ demo.

| Mức rủi ro | Số máy |
|---|---:|
| Normal | 35 |
| Warning | 10 |
| Danger | 5 |
| Tổng cộng | 50 |

### 7.5. Phân bố rủi ro trong lịch sử

| Mức rủi ro | Số lượt kiểm tra |
|---|---:|
| Normal | 1417 |
| Warning | 94 |
| Danger | 39 |
| Tổng cộng | 1550 |

### 7.6. Dữ liệu bảo trì

| Trạng thái | Số công việc |
|---|---:|
| Pending | 10 |
| In progress | 5 |
| Completed | 12 |
| Cancelled | 3 |
| Tổng cộng | 30 |

### 7.7. Ý nghĩa các file demo

| File | Nội dung |
|---|---|
| demo_machines.csv | Danh sách 50 máy CNC |
| demo_operating_data.csv | Lịch sử vận hành mô phỏng |
| demo_batch_test.csv | Dữ liệu thử nghiệm hàng loạt |
| demo_scenario_batch.csv | Kịch bản cập nhật mức rủi ro |
| demo_scenario_preview.csv | Kết quả đối chiếu trước upload |

Dữ liệu demo không phải dữ liệu cảm biến thu thập trực tiếp từ 50 máy CNC thực tế.

Các mẫu bổ sung được lựa chọn có chủ đích theo kết quả dự đoán để trình diễn đủ ba mức rủi ro.

Dữ liệu demo không được sử dụng như một tập kiểm thử độc lập để đánh giá độ chính xác của mô hình.

Các số liệu trên sẽ thay đổi khi người sử dụng thực hiện thêm dự đoán hoặc chỉnh sửa dữ liệu.

---

## 8. Cài đặt môi trường

### 8.1. Yêu cầu

- Python 3.14.
- pip.
- Trình duyệt web.
- Các tài nguyên mô hình trong models/final.

Môi trường phát triển đã kiểm thử: Windows, Python 3.14.0.

### 8.2. Tạo môi trường ảo

Mở PowerShell tại thư mục gốc dự án:

```powershell
py -3.14 -m venv .venv
```

### 8.3. Cài đặt thư viện

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
```

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 8.4. Kiểm tra thư viện

```powershell
.\.venv\Scripts\python.exe -m pip check
```

Kết quả mong muốn:

```text
No broken requirements found.
```

requirements-lock.txt lưu lại danh sách phiên bản thư viện trong môi trường Windows đã kiểm thử để phục vụ đối chiếu.

---

## 9. Khởi chạy ứng dụng

### 9.1. Khởi động Backend

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

### 9.2. Truy cập hệ thống

| Chức năng | Địa chỉ |
|---|---|
| Website | http://127.0.0.1:8000/ui/ |
| Swagger UI | http://127.0.0.1:8000/docs |
| Health Check | http://127.0.0.1:8000/health |

Frontend được phục vụ trực tiếp thông qua FastAPI.

Không cần khởi chạy máy chủ Frontend riêng.

### 9.3. Dừng ứng dụng

Nhấn Ctrl + C tại Terminal đang chạy Uvicorn.

### 9.4. Lưu ý về Database

Nếu không có file machinecare.db, Backend sẽ khởi tạo cấu trúc Database theo chương trình init_db.py.

Để sử dụng bộ dữ liệu demo hoàn chỉnh, cần nhận bản Database đã được chuẩn bị và đặt đúng vị trí trước khi khởi động ứng dụng.

Không ghi đè Database đang sử dụng nếu chưa sao lưu.

---

## 10. API Documentation

### 10.1. Các endpoint chính

| Method | Endpoint | Chức năng |
|---|---|---|
| GET | /health | Kiểm tra trạng thái Backend |
| POST | /predict | Dự đoán đơn lẻ |
| POST | /predict/batch | Dự đoán hàng loạt |
| GET | /machines | Danh sách thiết bị |
| POST | /machines | Đăng ký thiết bị |
| GET | /inspections | Lịch sử kiểm tra |
| GET | /inspections/{id} | Chi tiết kết quả |
| GET | /maintenance | Danh sách bảo trì |
| POST | /maintenance | Tạo công việc bảo trì |
| GET | /reports/summary | Báo cáo tổng quan |
| GET | /reports/trends | Báo cáo xu hướng |
| GET | /reports/parameters | Thống kê thông số |
| GET | /inspections/export | Xuất lịch sử kiểm tra |

Xem Swagger UI để biết đầy đủ các endpoint, tham số và cấu trúc request/response.

### 10.2. Ví dụ dự đoán đơn lẻ

Endpoint: POST /predict

Content-Type: application/json

```json
{
  "Type": "M",
  "air_temperature": 300.0,
  "process_temperature": 310.0,
  "rotational_speed": 1500,
  "torque": 40.0,
  "tool_wear": 120
}
```

Có thể bổ sung machine_id tương ứng với thiết bị đã đăng ký.

### 10.3. Các nhóm kết quả dự đoán

| Trường | Nội dung |
|---|---|
| failure_prediction | Điểm dự đoán và kết quả phân loại |
| risk_assessment | Mức rủi ro |
| parameter_monitoring | Trạng thái thông số vận hành |
| shap_explanation | Giải thích đóng góp đặc trưng |
| inspection_recommendation | Khuyến nghị kiểm tra |

### 10.4. Dự đoán hàng loạt

Người sử dụng có thể tải file mẫu từ giao diện website hoặc sử dụng dữ liệu trong data/demo.

Backend xử lý CSV với tối đa 100 bản ghi trong mỗi yêu cầu.

Cần sử dụng đúng định dạng dữ liệu mà giao diện hoặc API yêu cầu.

Mỗi lần dự đoán thành công có thể tạo thêm bản ghi lịch sử.

---

## 11. Database và quản lý bảo trì

### 11.1. Các bảng chính

| Bảng | Nội dung |
|---|---|
| machines | Thông tin thiết bị CNC |
| inspections | Lịch sử kiểm tra và kết quả dự đoán |
| maintenance | Công việc bảo trì |

### 11.2. Quan hệ dữ liệu

```mermaid
erDiagram
    MACHINES ||--o{ INSPECTIONS : has
    MACHINES ||--o{ MAINTENANCE : requires
    INSPECTIONS o|--o{ MAINTENANCE : references
```

### 11.3. Trạng thái bảo trì

- pending: Chờ thực hiện.
- in_progress: Đang thực hiện.
- completed: Đã hoàn thành.
- cancelled: Đã hủy.

### 11.4. Sao lưu dữ liệu

Database đang sử dụng:

backend/database/machinecare.db

Các bản sao lưu được lưu trong backups/database.

Nên sử dụng cơ chế SQLite Backup API để tạo bản sao nhất quán.

Không xóa hoặc ghi đè Database chính khi chưa có bản sao lưu đã kiểm tra.

---

## 12. Các script hỗ trợ

| Script | Nhiệm vụ |
|---|---|
| retrain_py314.py | Hỗ trợ huấn luyện mô hình cho môi trường Python 3.14 |
| generate_demo_data.py | Tạo danh sách máy và dữ liệu vận hành mô phỏng |
| seed_demo_data.py | Tạo Database demo và lịch sử dự đoán |
| generate_demo_scenarios.py | Tạo kịch bản theo ba mức rủi ro |
| seed_demo_maintenance.py | Tạo công việc bảo trì mô phỏng |

Các script trên không cần chạy lại khi khởi động website thông thường.

Một số script có thể tạo hoặc thay đổi Database. Cần đọc mã nguồn, kiểm tra đường dẫn và sao lưu dữ liệu trước khi chạy.

Không chạy lại script huấn luyện nếu chưa thống nhất với nhóm.

---

## 13. Triển khai hệ thống

### 13.1. Môi trường local

Website đã được chạy và kiểm tra trên máy tính Windows.

### 13.2. Triển khai Internet

Trạng thái: Đang chuẩn bị.

Các yêu cầu trước khi triển khai:

- Máy chủ hỗ trợ môi trường Python phù hợp.
- Cài đặt đúng phiên bản thư viện.
- Kiểm tra khả năng tải mô hình.
- Cấu hình lưu trữ Database lâu dài.
- Thiết lập xác thực và quyền truy cập.
- Kiểm tra toàn bộ chức năng trên môi trường triển khai.
- Thiết lập sao lưu dữ liệu.

Địa chỉ 127.0.0.1 chỉ truy cập được từ chính máy đang chạy ứng dụng.

Không công khai API có chức năng chỉnh sửa hoặc xóa dữ liệu khi chưa có cơ chế kiểm soát truy cập.

---

## 14. Phạm vi và giới hạn

- Hệ thống phục vụ nghiên cứu và học tập.
- Chưa kết nối trực tiếp với cảm biến máy CNC.
- Không phải hệ thống giám sát thời gian thực.
- Không dự đoán chính xác thời điểm máy sẽ hư hỏng.
- Không dự đoán Remaining Useful Life (RUL).
- Điểm mô hình chưa được xác nhận là xác suất đã hiệu chuẩn.
- P5–P95 không phải giới hạn an toàn công nghiệp.
- SHAP không chứng minh nguyên nhân hư hỏng.
- Khuyến nghị không thay thế chuyên gia kỹ thuật.
- Dữ liệu bảo trì demo không phải kết quả bảo trì thực tế.
- Cần đánh giá thêm trước khi áp dụng trong môi trường công nghiệp.

---

## 15. Kết luận

CNC MachineCare minh họa quy trình tích hợp Machine Learning vào hệ thống hỗ trợ đánh giá tình trạng máy CNC.

Dự án kết hợp dự đoán hư hỏng, đánh giá rủi ro, giải thích mô hình, giám sát thông số, quản lý dữ liệu và lập kế hoạch bảo trì trong một ứng dụng thống nhất.

Hệ thống được phát triển phục vụ đồ án học tập và nghiên cứu Machine Learning.
