
# ============================================================
# BACKEND - MAIN.PY
# Du an: Du doan tinh trang hu hong may phay CNC
# Buoc 13: Khoi tao FastAPI va ket noi Prediction Engine
# ============================================================

# 1. Import cac thu vien can thiet
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from backend.database.init_db import create_tables

from fastapi import FastAPI, Query, Path as ApiPath
from pydantic import BaseModel, Field, ConfigDict
from backend.database.connection import get_connection, get_database_type
from models.src.prediction_engine import CNCPredictionEngine
from backend.auth import install_auth




def sql(query):
    """Translate the fixed SQL templates for the selected database."""
    if get_database_type() == "postgresql":
        query = query.replace("?", "%s")
        query = query.replace(" LIKE ", " ILIKE ")
        query = query.replace("date(created_at)", "substring(created_at from 1 for 10)")
        query = query.replace("CURRENT_TIMESTAMP", "to_char(CURRENT_TIMESTAMP AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS')")
        if query.lstrip().upper().startswith("INSERT INTO"):
            query = query.rstrip() + " RETURNING id"
    return query


def inserted_id(cursor):
    if get_database_type() == "postgresql":
        return cursor.fetchone()["id"]
    return cursor.lastrowid


def scalar(row):
    return next(iter(row.values())) if isinstance(row, dict) else row[0]


# 2. Xac dinh thu muc goc cua du an
PROJECT_ROOT = Path(__file__).resolve().parent.parent


# 3. Khoi tao Prediction Engine
# Tu dong tai Random Forest va cac file cau hinh JSON
create_tables()
engine = CNCPredictionEngine(PROJECT_ROOT)


# 4. Khoi tao ung dung FastAPI
app = FastAPI(
    title="CNC Machine Failure Prediction API",
    description="Backend du doan hu hong may phay CNC cong nghiep",
    version="1.0.0"
)
# Install authentication middleware
install_auth(app)

# ============================================================
# BUOC 15 - API QUAN LY MAY CNC
# ============================================================

# 1. Dinh nghia du lieu dau vao khi them may
class MachineCreate(BaseModel):
    machine_code: str = Field(min_length=1)
    machine_name: str = Field(min_length=1)
    is_active: bool = True

# Model du lieu khi cap nhat may CNC
# MachineUpdate la model dung de kiem tra du lieu Frontend gui len.
# Hai truong deu khong bat buoc vi nguoi dung co the chi muon
# cap nhat ten may hoac chi muon thay doi trang thai may.
class MachineUpdate(BaseModel):

    # Khong chap nhan cac truong khong duoc khai bao ben duoi
    # Vi du: machine_code se bi bao loi neu Frontend gui len
    model_config = ConfigDict(extra="forbid")

    # Cho phep cap nhat ten may
    machine_name: str | None = Field(default=None, min_length=1)

    # Cho phep cap nhat trang thai hoat dong
    is_active: bool | None = None


# 5. API kiem tra Backend
@app.get("/")
def home():
    return {
        "message": "CNC Machine Failure Prediction API",
        "status": "running",
        "model": "Random Forest",
        "prediction_engine": "loaded"
    }


# 6. API kiem tra trang thai he thong
@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "prediction_engine": "ready",
        "model_loaded": True
    }


# ============================================================
# NHOM 1 - SYSTEM
# API 3 - GET /model/info
# ============================================================

@app.get("/model/info")
def get_model_info():

    # Lay thong tin mo hinh tu Prediction Engine
    # Khong chay du doan va khong thay doi Database

    return {
        "model_name": "Random Forest",
        "model_version": "rf_v1.0.0",
        "model_loaded": True,
        "prediction_engine": "ready",
        "input_features": [
            "Type",
            "Air temperature [K]",
            "Process temperature [K]",
            "Rotational speed [rpm]",
            "Torque [Nm]",
            "Tool wear [min]"
        ]
    }

# ============================================================
# BUOC 14 - API DU DOAN HU HONG MAY CNC
# ============================================================

# 1. Import thu vien xu ly du lieu dau vao
from typing import Literal

from fastapi import HTTPException



# 2. Dinh nghia 6 thong so CNC ma Frontend can gui

# ============================================================
# NHOM 3 - LICH SU KIEM TRA CNC (INSPECTIONS)
# PHAN A - TICH HOP LUU LICH SU VAO POST /predict
# ============================================================

# 3A.1. Dinh nghia du lieu dau vao cho API du doan
class MachineInput(BaseModel):

    # 3A.1.1. ID may CNC, co the khong truyen
    machine_id: int | None = Field(default=None, gt=0)

    # 3A.1.2. Loai san pham CNC
    Type: Literal["L", "M", "H"]

    # 3A.1.3. Nhiet do khong khi
    air_temperature: float = Field(gt=0, allow_inf_nan=False)

    # 3A.1.4. Nhiet do qua trinh
    process_temperature: float = Field(gt=0, allow_inf_nan=False)

    # 3A.1.5. Toc do quay
    rotational_speed: float = Field(ge=0, allow_inf_nan=False)

    # 3A.1.6. Mo-men xoan
    torque: float = Field(ge=0, allow_inf_nan=False)

    # 3A.1.7. Do mon dung cu
    tool_wear: float = Field(ge=0, allow_inf_nan=False)



# 3. API POST /predict

# ============================================================
# NHOM 3 - LICH SU KIEM TRA CNC (INSPECTIONS)
# PHAN A - TICH HOP LUU LICH SU VAO POST /predict
# ============================================================

# API DU DOAN DA CO - POST /predict
# Mo rong: Tu dong luu ket qua du doan vao bang inspections

@app.post("/predict")
def predict_machine(data: MachineInput):

    # 3A.3.1. Kiem tra machine_id neu duoc cung cap
    # Khong cho phep gan lich su vao may khong ton tai
    if data.machine_id is not None:
        try:
            conn = get_connection()
        except Exception as exc:
            print(f"Loi ket noi Database: {exc}")
            raise HTTPException(
                status_code=503,
                detail="Khong the ket noi Database."
            ) from exc

        try:
            machine = conn.execute(
                sql("""
                SELECT id
                FROM machines
                WHERE id = ?
                """),
                (data.machine_id,)
            ).fetchone()

            if machine is None:
                raise HTTPException(
                    status_code=404,
                    detail=(
                        f"Khong tim thay may CNC co ID = "
                        f"{data.machine_id}."
                    )
                )

        except HTTPException:
            raise

        except Exception as exc:
            print(f"Loi kiem tra may CNC: {exc}")
            raise HTTPException(
                status_code=500,
                detail="Khong the kiem tra may CNC."
            ) from exc

        finally:
            conn.close()

    # 3A.3.2. Chuyen du lieu dau vao sang dinh dang mo hinh
    machine_data = {
        "Type": data.Type,
        "Air temperature [K]": data.air_temperature,
        "Process temperature [K]": data.process_temperature,
        "Rotational speed [rpm]": data.rotational_speed,
        "Torque [Nm]": data.torque,
        "Tool wear [min]": data.tool_wear
    }

    # 3A.3.3. Goi Prediction Engine
    try:
        result = engine.run_prediction_engine(machine_data)

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc)
        ) from exc

    # 3A.3.4. Chuyen ket qua giam sat thong so thanh JSON
    parameter_records = result[
        "parameter_monitoring"
    ].to_dict(orient="records")

    # 3A.3.5. Chuyen ket qua SHAP thanh JSON
    shap_result = result["shap_explanation"]

    shap_contributions = shap_result[
        "contributions"
    ].to_dict(orient="records")

    # 3A.3.6. Chuyen khuyen nghi kiem tra thanh JSON
    inspection_result = result["inspection_recommendation"]

    inspection_records = inspection_result[
        "recommendations"
    ].to_dict(orient="records")

    # 3A.3.7. Tao cau truc ket qua tra ve Frontend
    response_data = {
        "failure_prediction": result["failure_prediction"],

        "risk_assessment": result["risk_assessment"],

        "parameter_monitoring": parameter_records,

        "shap_explanation": {
            "failure_probability": shap_result[
                "failure_probability"
            ],
            "base_value": shap_result["base_value"],
            "reconstructed_probability": shap_result[
                "reconstructed_probability"
            ],
            "contributions": shap_contributions
        },

        "inspection_recommendation": {
            "risk_level": inspection_result["risk_level"],
            "general_action": inspection_result["general_action"],
            "abnormal_parameter_count": inspection_result[
                "abnormal_parameter_count"
            ],
            "recommendations": inspection_records
        }
    }

    # 3A.3.8. Chuan bi du lieu luu vao Database
    import json
    import math

    failure_prediction = result["failure_prediction"]
    risk_assessment = result["risk_assessment"]

    # Lay cac dac trung da duoc tinh boi Prediction Engine
    input_df = result["input_data"]

    temp_diff = float(input_df.iloc[0]["temp_diff"])
    power = float(input_df.iloc[0]["power"])

    # Ma phien ban noi bo cua mo hinh
    model_version = "rf_v1.0.0"

    # 3A.3.9. Ket noi SQLite
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        cursor = conn.cursor()

        # 3A.3.10. Kiem tra lai machine_id trong giao dich ghi
        # Tranh truong hop may bi xoa giua hai lan ket noi
        if data.machine_id is not None:
            machine = cursor.execute(
                sql("SELECT id FROM machines WHERE id = ?"),
                (data.machine_id,)
            ).fetchone()

            if machine is None:
                raise HTTPException(
                    status_code=404,
                    detail=(
                        f"Khong tim thay may CNC co ID = "
                        f"{data.machine_id}."
                    )
                )

        # 3A.3.11. Luu ket qua vao bang inspections
        cursor.execute(
            sql("""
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
                source
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """),
            (
                data.machine_id,
                data.Type,
                data.air_temperature,
                data.process_temperature,
                data.rotational_speed,
                data.torque,
                data.tool_wear,
                temp_diff,
                power,
                float(
                    failure_prediction["failure_probability"]
                ),
                int(failure_prediction["prediction"]),
                risk_assessment["risk_level"],
                float(failure_prediction["binary_threshold"]),
                json.dumps(
                    parameter_records,
                    ensure_ascii=False,
                    allow_nan=False
                ),
                json.dumps(
                    response_data["shap_explanation"],
                    ensure_ascii=False,
                    allow_nan=False
                ),
                json.dumps(
                    response_data["inspection_recommendation"],
                    ensure_ascii=False,
                    allow_nan=False
                ),
                model_version,
                "single"
            )
        )

        # 3A.3.12. Lay ID cua ban ghi vua tao
        inspection_id = inserted_id(cursor)

        # 3A.3.13. Luu thay doi
        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception as exc:
        conn.rollback()
        print(f"Loi luu lich su du doan: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the luu lich su du doan CNC."
        ) from exc

    finally:
        conn.close()

    # 3A.3.14. Tra ket qua du doan va ID lich su
    response_data["inspection_id"] = inspection_id

    return response_data

# ============================================================
# 2. API POST /machines - THEM MAY CNC
# ============================================================

@app.post("/machines")
def create_machine(data: MachineCreate):
    if not data.machine_code.strip() or not data.machine_name.strip():
        raise HTTPException(status_code=422, detail="Ma va ten may khong duoc de trong.")

    # 1. Ket noi Database
    conn = get_connection()

    try:
        cursor = conn.cursor()

        # 2. Kiem tra ma may da ton tai chua
        existing_machine = cursor.execute(
            sql("""
            SELECT id
            FROM machines
            WHERE machine_code = ?
            """),
            (data.machine_code.strip(),)
        ).fetchone()

        # 3. Neu ma may da ton tai thi bao loi
        if existing_machine:
            raise HTTPException(
                status_code=409,
                detail="Ma may da ton tai trong he thong."
            )

        # 4. Them may moi vao Database
        cursor.execute(
            sql("""
            INSERT INTO machines (machine_code, machine_name, is_active)
            VALUES (?, ?, ?)
            """),
            (
                data.machine_code.strip(),
                data.machine_name.strip(), int(data.is_active)
            )
        )

        # 5. Lay ID truoc khi commit
        machine_id = inserted_id(cursor)
        conn.commit()

        # 7. Tra ket qua
        return {
            "message": "Them may CNC thanh cong!",
            "machine": {
                "id": machine_id,
                "machine_code": data.machine_code.strip(),
                "machine_name": data.machine_name.strip(),
                "is_active": data.is_active
            }
        }

    except HTTPException:
        raise

    except Exception as exc:
        conn.rollback()
        print(f"Loi khi them may: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the them may vao Database."
        ) from exc

    finally:
        conn.close()


   
# ============================================================
# 3. API GET /machines - LAY DANH SACH MAY CNC
# ============================================================

@app.get("/machines")
def get_machines(
    search: str | None = None,
    is_active: bool | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500)
):

    # 1. Ket noi Database
    conn = get_connection()

    try:
        cursor = conn.cursor()

        # 2. Xay dung dieu kien loc du lieu
        conditions = []
        params = []

        # 2.1. Tim kiem theo ma may hoac ten may
        if search and search.strip():
            keyword = f"%{search.strip()}%"
            conditions.append(
                "(machine_code LIKE ? OR machine_name LIKE ?)"
            )
            params.extend([keyword, keyword])

        # 2.2. Loc theo trang thai hoat dong
        if is_active is not None:
            conditions.append("is_active = ?")
            params.append(int(is_active))

        # 3. Tao menh de WHERE neu co dieu kien loc
        where_clause = ""

        if conditions:
            where_clause = "WHERE " + " AND ".join(conditions)

        # 4. Dem tong so may thoa man dieu kien loc
        total = scalar(cursor.execute(
            sql(f"""
            SELECT COUNT(*)
            FROM machines
            {where_clause}
            """),
            params
        ).fetchone())

        # 5. Lay danh sach may theo phan trang
        rows = cursor.execute(
            sql(f"""
            SELECT
                id,
                machine_code,
                machine_name,
                is_active
            FROM machines
            {where_clause}
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """),
            params + [limit, skip]
        ).fetchall()

        # 6. Chuyen du lieu Database thanh danh sach JSON
        machines = []

        for row in rows:
            machines.append({
                "id": row["id"],
                "machine_code": row["machine_code"],
                "machine_name": row["machine_name"],
                "is_active": bool(row["is_active"])
            })

        # 7. Tra ket qua cho Frontend
        return {
            "machines": machines,
            "total": total,
            "skip": skip,
            "limit": limit
        }

    except Exception as exc:
        print(f"Loi khi lay danh sach may: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the lay danh sach may CNC."
        ) from exc

    finally:
        conn.close()
     


# ============================================================
# 4. API GET /machines/{machine_id} - XEM CHI TIET MAY CNC
# Muc dich:
# - Lay thong tin cua mot may CNC dua tren ID
# - Kiem tra may co ton tai trong Database hay khong
# - Tra ve thong tin may cho Frontend
# ============================================================

@app.get("/machines/{machine_id}")
def get_machine_detail(machine_id: int):

    # 4.1. Ket noi den SQLite Database
    # Su dung ham get_connection() da dinh nghia
    # trong backend/database/connection.py
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 4.2. Tao cursor de thuc hien truy van SQL
        cursor = conn.cursor()

        # 4.3. Tim may CNC trong bang machines theo ID
        # Dau ? la tham so, gia tri duoc lay tu machine_id
        cursor.execute(
            sql("""
            SELECT
                id,
                machine_code,
                machine_name,
                is_active
            FROM machines
            WHERE id = ?
            """),
            (machine_id,)
        )

        # 4.4. Lay mot dong du lieu tu ket qua truy van
        # Neu khong co may phu hop, fetchone() tra ve None
        machine = cursor.fetchone()

        # 4.5. Kiem tra may CNC co ton tai hay khong
        # Neu khong tim thay, tra ve HTTP 404
        if machine is None:
            raise HTTPException(
                status_code=404,
                detail=f"Khong tim thay may CNC co ID = {machine_id}."
            )

        # 4.6. Chuyen thong tin may thanh JSON
        # is_active trong SQLite la 0 hoac 1
        # Chuyen thanh False hoac True cho Frontend
        return {
            "id": machine["id"],
            "machine_code": machine["machine_code"],
            "machine_name": machine["machine_name"],
            "is_active": bool(machine["is_active"])
        }

    # 4.7. Giu nguyen cac loi HTTP da duoc xac dinh
    # Vi du: loi 404 khi khong tim thay may
    except HTTPException:
        raise

    # 4.8. Xu ly loi khac trong qua trinh truy van
    # Tra HTTP 500 neu Database truy van bi loi
    except Exception as exc:
        print(f"Loi khi lay chi tiet may CNC: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the lay thong tin chi tiet may CNC."
        ) from exc

    # 4.9. Dong ket noi Database sau khi xu ly
    # finally luon duoc thuc hien du thanh cong hay loi
    finally:
        conn.close()


# ============================================================
# BUOC 16 - API PATCH /machines/{machine_id}
# CHUC NANG: CAP NHAT THONG TIN MAY CNC

# Muc dich:
# - Cap nhat ten may CNC.
# - Cap nhat trang thai hoat dong cua may.
# - Cho phep chi cap nhat mot truong, khong can gui lai toan bo du lieu.
# ============================================================
# 5. API PATCH /machines/{machine_id} - CAP NHAT MAY CNC

# 1. DINH NGHIA DU LIEU DAU VAO KHI CAP NHAT MAY CNC( ở đầu đã định nghĩa)

# 2. KHAI BAO API PATCH
# @app.patch: Khai bao API su dung phuong thuc PATCH.
# PATCH duoc dung khi muon cap nhat mot phan thong tin cua doi tuong.
#
# {machine_id}: ID cua may CNC can cap nhat, duoc truyen tren URL.
# machine_id: int: ID phai la so nguyen.
# data: MachineUpdate: Du lieu cap nhat duoc gui trong Request Body.

@app.patch("/machines/{machine_id}")
def update_machine(
    machine_id: int,
    data: MachineUpdate
):

    # 3. LAY CAC TRUONG THONG TIN DUOC YEU CAU CAP NHAT
    # model_dump(): Chuyen du lieu tu Pydantic Model thanh Dictionary.
    # exclude_unset=True: Loai bo cac truong khong duoc gui trong Request.
    # exclude_none=True: Loai bo cac truong co gia tri None.
    #
    # Vi du:
    # Frontend chi gui {"machine_name": "May CNC so 1 - Xuong A"}
    # Thi update_data chi chua machine_name, khong co is_active.

    
    # 3. LAY CAC TRUONG CAN CAP NHAT
    # Chi lay nhung truong Frontend thuc su gui len.
    # Giu lai gia tri None de kiem tra du lieu null.
    update_data = data.model_dump(exclude_unset=True)

    # 4. KIEM TRA REQUEST BODY RONG
    # Neu khong co truong nao thi tra HTTP 400.
    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="Vui long cung cap thong tin can cap nhat."
        )

    # 5. KIEM TRA GIA TRI NULL
    # Khong cho phep cap nhat truong thanh None.
    for field, value in update_data.items():
        if value is None:
            raise HTTPException(
                status_code=422,
                detail=f"Truong {field} khong duoc la null."
            )

    # 6. KIEM TRA VA LAM SACH TEN MAY
    # strip(): Loai bo khoang trang o dau va cuoi.
    if "machine_name" in update_data:
        update_data["machine_name"] = update_data["machine_name"].strip()

        if not update_data["machine_name"]:
            raise HTTPException(
                status_code=422,
                detail="Ten may khong duoc de trong."
            )



    # 6. KET NOI VOI DATABASE
    # get_connection(): Mo ket noi den SQLite Database.
    # cursor(): Tao doi tuong cursor de thuc hien cac cau lenh SQL.

    conn = get_connection()

    try:
        cursor = conn.cursor()


        # 7. KIEM TRA MAY CNC CO TON TAI HAY KHONG
        # SELECT id: Chi lay ID de kiem tra su ton tai cua may.
        # WHERE id = ?: Tim may co ID trung voi machine_id tren URL.
        # fetchone(): Lay mot ban ghi dau tien tim duoc.
        #
        # Neu khong tim thay ban ghi, machine se co gia tri None.
        # Khi do tra ve HTTP 404 - Not Found.

        machine = cursor.execute(
            sql("""
            SELECT id
            FROM machines
            WHERE id = ?
            """),
            (machine_id,)
        ).fetchone()

        if machine is None:
            raise HTTPException(
                status_code=404,
                detail="Khong tim thay may CNC."
            )


        # 8. XAC DINH CAC TRUONG DUOC PHEP CAP NHAT
        # Chi cho phep cap nhat machine_name va is_active.
        # Khong cho phep thay doi machine_code hoac id.
        # Dieu nay giup bao ve thong tin dinh danh cua may CNC.

        allowed_fields = {
            "machine_name",
            "is_active"
        }


        # 9. TAO CAC TRUONG CAN CAP NHAT TRONG CAU LENH SQL
        # Duyet qua cac truong trong update_data.
        # Moi truong hop le se tao mot bieu thuc "ten_truong = ?".
        #
        # Vi du:
        # update_data = {"machine_name": "May CNC A"}
        # set_clause = "machine_name = ?"
        #
        # Neu cap nhat ca ten va trang thai:
        # set_clause = "machine_name = ?, is_active = ?"

        set_clause = ", ".join(
            f"{field} = ?" for field in update_data
            if field in allowed_fields
        )


        # 10. CHUAN BI GIA TRI TRUYEN VAO CAU LENH SQL
        # Tao danh sach gia tri tuong ung voi cac dau ?.
        # SQLite luu trang thai BOOLEAN duoi dang so nguyen:
        # True -> 1; False -> 0.
        # Vi vay can chuyen is_active thanh int truoc khi luu.

        values = [
            int(value) if field == "is_active" else value
            for field, value in update_data.items()
        ]


        # 11. THUC HIEN CAP NHAT DU LIEU TRONG DATABASE
        # UPDATE machines: Cap nhat bang machines.
        # SET: Gan gia tri moi cho cac truong duoc yeu cau.
        # WHERE id = ?: Chi cap nhat dung may co ID tuong ung.
        #
        # values + [machine_id]:
        # Truyen cac gia tri can cap nhat va ID cua may.
        #
        # Cac dau ? giup truyen tham so an toan,
        # han che loi va nguy co SQL Injection.

        cursor.execute(
            sql(f"""
            UPDATE machines
            SET {set_clause}
            WHERE id = ?
            """),
            values + [machine_id]
        )


        # 12. LUU THAY DOI VAO DATABASE
        # commit(): Xac nhan va luu cac thay doi.
        # Neu khong commit, thay doi co the khong duoc luu lau dai.

        conn.commit()


        # 13. LAY LAI THONG TIN MAY SAU KHI CAP NHAT
        # Thuc hien SELECT de lay du lieu moi nhat trong Database.
        # Muc dich: Dam bao phan hoi tra ve Frontend la thong tin
        # sau khi cap nhat, khong phai du lieu cu.

        updated_machine = cursor.execute(
            sql("""
            SELECT
                id,
                machine_code,
                machine_name,
                is_active
            FROM machines
            WHERE id = ?
            """),
            (machine_id,)
        ).fetchone()


        # 14. TRA KET QUA VE CHO FRONTEND
        # Chuyen du lieu SQLite thanh Dictionary de FastAPI
        # co the tu dong chuyen thanh JSON.
        #
        # bool(): Chuyen is_active tu 0/1 trong SQLite
        # thanh False/True trong JSON.

        return {
            "message": "Cap nhat may CNC thanh cong!",
            "machine": {
                "id": updated_machine["id"],
                "machine_code": updated_machine["machine_code"],
                "machine_name": updated_machine["machine_name"],
                "is_active": bool(updated_machine["is_active"])
            }
        }


    # 15. XU LY CAC LOI CO THE XAY RA

    # Neu da chu dong phat sinh HTTPException (400, 404, 422...)
    # thi giu nguyen ma loi va noi dung loi ban dau.
    except HTTPException:
        raise

    # Neu xay ra loi khac trong qua trinh thao tac Database:
    # rollback(): Huy cac thay doi chua duoc commit.
    # print(): Ghi loi chi tiet ra Terminal de de kiem tra.
    # HTTP 500: Thong bao loi he thong cho Frontend.

    except Exception as exc:
        conn.rollback()

        print(f"Loi khi cap nhat may CNC: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the cap nhat may CNC."
        ) from exc


    # 16. DONG KET NOI DATABASE
    # finally: Luon duoc thuc hien du co loi hay khong.
    # close(): Dong ket noi sau khi hoan thanh thao tac,
    # tranh giu ket noi Database khong can thiet.

    finally:
        conn.close()


# ============================================================
# 6. API DELETE /machines/{machine_id} - XOA MAY CNC
# ============================================================
# Muc dich:
# - Xoa may CNC chua co lich su kiem tra hoac bao tri.
# - Bao ve du lieu lich su neu may da duoc su dung.
# - Tra thong bao ro rang cho Frontend.
# ============================================================

@app.delete("/machines/{machine_id}")
def delete_machine(machine_id: int):

    # 6.1. KIEM TRA ID MAY CNC
    # ID phai la so nguyen duong.
    if machine_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="ID may CNC phai lon hon 0."
        )

    # 6.2. KET NOI DATABASE
    # Neu khong ket noi duoc, tra HTTP 503.
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 6.3. TAO CURSOR
        # Cursor dung de thuc hien cac cau lenh SQL.
        cursor = conn.cursor()

        # 6.4. KIEM TRA MAY CNC CO TON TAI HAY KHONG
        machine = cursor.execute(
            sql("""
            SELECT id, machine_code, machine_name
            FROM machines
            WHERE id = ?
            """),
            (machine_id,)
        ).fetchone()

        if machine is None:
            raise HTTPException(
                status_code=404,
                detail=f"Khong tim thay may CNC co ID = {machine_id}."
            )

        # 6.5. KIEM TRA LICH SU KIEM TRA
        # Neu may da co ban ghi trong inspections,
        # khong cho phep xoa de bao ve lich su.
        inspection_count = scalar(cursor.execute(
            sql("""
            SELECT COUNT(*)
            FROM inspections
            WHERE machine_id = ?
            """),
            (machine_id,)
        ).fetchone())

        if inspection_count > 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Khong the xoa may CNC vi da co "
                    "lich su kiem tra."
                )
            )

        # 6.6. KIEM TRA LICH SU BAO TRI
        # Neu may da co ban ghi trong maintenance,
        # khong cho phep xoa de bao ve lich su.
        maintenance_count = scalar(cursor.execute(
            sql("""
            SELECT COUNT(*)
            FROM maintenance
            WHERE machine_id = ?
            """),
            (machine_id,)
        ).fetchone())

        if maintenance_count > 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Khong the xoa may CNC vi da co "
                    "lich su bao tri."
                )
            )

        # 6.7. THUC HIEN XOA MAY CNC
        # Chi xoa khi khong co lich su lien quan.
        cursor.execute(
            sql("""
            DELETE FROM machines
            WHERE id = ?
            """),
            (machine_id,)
        )

        # 6.8. LUU THAY DOI
        # commit() xac nhan thao tac xoa trong SQLite.
        conn.commit()

        # 6.9. TRA KET QUA CHO FRONTEND
        # Tra ve thong tin may vua duoc xoa.
        return {
            "message": "Xoa may CNC thanh cong!",
            "deleted_machine": {
                "id": machine["id"],
                "machine_code": machine["machine_code"],
                "machine_name": machine["machine_name"]
            }
        }

    # 6.10. XU LY LOI VA DONG KET NOI
    # Giu nguyen cac loi HTTP 404, 409, 422.
    except HTTPException:
        conn.rollback()
        raise

    # Neu xay ra loi khac, huy giao dich va tra HTTP 500.
    except Exception as exc:
        conn.rollback()
        print(f"Loi khi xoa may CNC: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the xoa may CNC."
        ) from exc

    # Luon dong ket noi sau khi xu ly.
    finally:
        conn.close()


# ============================================================
# NHOM 3 - LICH SU KIEM TRA CNC (INSPECTIONS)
# API 1 - GET /inspections
# ============================================================

@app.get("/inspections")
def get_inspections(
    machine_id: int | None = Query(default=None, gt=0),
    risk_level: Literal["Normal", "Warning", "Danger"] | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    # 3.1.1. Tao dieu kien loc du lieu
    conditions = []
    params = []

    if machine_id is not None:
        conditions.append("i.machine_id = ?")
        params.append(machine_id)

    if risk_level is not None:
        conditions.append("i.risk_level = ?")
        params.append(risk_level)

    # 3.1.2. Ghép dieu kien WHERE
    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # 3.1.3. Ket noi Database
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 3.1.4. Dem tong so ban ghi phu hop
        total_row = conn.execute(
            sql(f"""
            SELECT COUNT(*) AS total
            FROM inspections AS i
            {where_clause}
            """),
            params
        ).fetchone()

        total = total_row["total"]

        # 3.1.5. Lay danh sach lich su
        rows = conn.execute(
            sql(f"""
            SELECT
                i.id,
                i.machine_id,
                m.machine_code,
                i.type,
                i.air_temperature,
                i.process_temperature,
                i.rotational_speed,
                i.torque,
                i.tool_wear,
                i.failure_probability,
                i.predicted_class,
                i.risk_level,
                i.binary_threshold,
                i.model_version,
                i.source,
                i.created_at
            FROM inspections AS i
            LEFT JOIN machines AS m
                ON i.machine_id = m.id
            {where_clause}
            ORDER BY i.created_at DESC, i.id DESC
            LIMIT ? OFFSET ?
            """),
            params + [limit, offset]
        ).fetchall()

        # 3.1.6. Chuyen du lieu thanh danh sach JSON
        items = [dict(row) for row in rows]

        # 3.1.7. Tra ket qua cho Frontend
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": items
        }

    except Exception as exc:
        print(f"Loi lay danh sach lich su: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the lay danh sach lich su kiem tra."
        ) from exc

    finally:
        conn.close()

# ============================================================
# NHOM 6 - XUAT DU LIEU (EXPORT)
# API 1 - GET /inspections/export
# ============================================================

# 6.1.1. Import cac cong cu tao file CSV
# csv.writer giup ghi du lieu theo dinh dang CSV.
# StringIO tao file tam trong bo nho, khong can luu ra o dia.
# StreamingResponse tra file ve trinh duyet de nguoi dung tai.
import csv
from io import StringIO
from fastapi.responses import StreamingResponse


# 6.1.2. Tao API xuat lich su du doan thanh file CSV
# Ho tro loc theo machine_id va risk_level.
# Neu khong truyen bo loc, xuat toan bo lich su.
@app.get("/inspections/export")
def export_inspections(
    machine_id: int | None = Query(default=None, gt=0),
    risk_level: Literal["Normal", "Warning", "Danger"] | None = None
):

    # 6.1.3. Tao danh sach dieu kien loc
    # Chi them dieu kien neu nguoi dung cung cap gia tri.
    # Dau ? giup truyen tham so an toan vao SQLite.
    conditions = []
    params = []

    # 6.1.4. Loc theo ID may CNC neu duoc cung cap
    if machine_id is not None:
        conditions.append("i.machine_id = ?")
        params.append(machine_id)

    # 6.1.5. Loc theo muc do rui ro neu duoc cung cap
    if risk_level is not None:
        conditions.append("i.risk_level = ?")
        params.append(risk_level)

    # 6.1.6. Ghep cac dieu kien thanh menh de WHERE
    # Neu khong co bo loc, lay toan bo du lieu.
    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # 6.1.7. Ket noi den SQLite Database
    # Neu khong ket noi duoc, tra HTTP 503.
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 6.1.8. Lay du lieu lich su can xuat
        # LEFT JOIN giup lay them ma may CNC.
        # Neu machine_id la NULL, ban ghi van duoc xuat.
        # ORDER BY sap xep lich su moi nhat len truoc.
        rows = conn.execute(
            sql(f"""
            SELECT
                i.id,
                i.machine_id,
                m.machine_code,
                i.type,
                i.air_temperature,
                i.process_temperature,
                i.rotational_speed,
                i.torque,
                i.tool_wear,
                i.temp_diff,
                i.power,
                i.failure_probability,
                i.predicted_class,
                i.risk_level,
                i.binary_threshold,
                i.model_version,
                i.source,
                i.created_at
            FROM inspections AS i
            LEFT JOIN machines AS m
                ON i.machine_id = m.id
            {where_clause}
            ORDER BY i.created_at DESC, i.id DESC
            """),
            params
        ).fetchall()

        # 6.1.9. Khai bao ten cot cho file CSV
        # Thu tu cot duoc giu co dinh de de mo bang Excel.
        columns = [
            "id",
            "machine_id",
            "machine_code",
            "type",
            "air_temperature",
            "process_temperature",
            "rotational_speed",
            "torque",
            "tool_wear",
            "temp_diff",
            "power",
            "failure_probability",
            "predicted_class",
            "risk_level",
            "binary_threshold",
            "model_version",
            "source",
            "created_at"
        ]

        # 6.1.10. Tao file CSV trong bo nho
        # newline="" tranh tao dong trong khong mong muon.
        # csv.writer tu xu ly dau phay va dau ngoac kep.
        output = StringIO(newline="")
        writer = csv.writer(output)

        # 6.1.11. Ghi dong tieu de cot
        # Day la dong dau tien trong file CSV.
        writer.writerow(columns)

        # 6.1.12. Ghi tung ban ghi lich su vao CSV
        # Moi ban ghi SQLite tuong ung mot dong trong file.
        # Gia tri NULL duoc ghi thanh o trong.
        for row in rows:
            writer.writerow([
                row[column] for column in columns
            ])

        # 6.1.13. Dua con tro ve dau file
        # getvalue() lay toan bo noi dung CSV vua tao.
        # BOM giup Excel nhan dien tieng Viet UTF-8.
        csv_content = "\ufeff" + output.getvalue()

        # 6.1.14. Tra file CSV ve cho Frontend
        # Content-Disposition yeu cau trinh duyet tai file.
        # File duoc dat ten cnc_inspections.csv.
        return StreamingResponse(
            iter([csv_content]),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": (
                    'attachment; filename="cnc_inspections.csv"'
                )
            }
        )

    except Exception as exc:
        # 6.1.15. Xu ly loi khi truy van hoac tao CSV
        # Tra HTTP 500 neu co loi khong mong muon.
        print(f"Loi xuat du lieu CSV: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the xuat du lieu lich su."
        ) from exc

    finally:
        # 6.1.16. Dong ket noi Database
        # Du lieu da duoc dua vao bo nho truoc khi tra file.
        # Vi vay co the dong ket noi an toan.
        conn.close()

# ============================================================
# NHOM 3 - LICH SU KIEM TRA CNC (INSPECTIONS)
# API 2 - GET /inspections/{inspection_id}
# ============================================================

@app.get("/inspections/{inspection_id}")
def get_inspection_detail(inspection_id: int):

    # 3.2.1. Kiem tra ID lich su
    if inspection_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="ID lich su phai lon hon 0."
        )

    # 3.2.2. Ket noi Database
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 3.2.3. Tim ban ghi lich su theo ID
        row = conn.execute(
            sql("""
            SELECT
                i.*,
                m.machine_code,
                m.machine_name
            FROM inspections AS i
            LEFT JOIN machines AS m
                ON i.machine_id = m.id
            WHERE i.id = ?
            """),
            (inspection_id,)
        ).fetchone()

        # 3.2.4. Tra loi 404 neu khong tim thay
        if row is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Khong tim thay lich su kiem tra "
                    f"co ID = {inspection_id}."
                )
            )

        # 3.2.5. Chuyen SQLite Row thanh Dictionary
        inspection = dict(row)

        # 3.2.6. Chuyen cac cot JSON TEXT thanh du lieu JSON
        import json

        json_fields = [
            "parameter_monitoring",
            "shap_explanation",
            "inspection_recommendation"
        ]

        for field in json_fields:
            if inspection[field] is not None:
                inspection[field] = json.loads(
                    inspection[field]
                )

        # 3.2.7. Tra ve chi tiet lich su
        return inspection

    except HTTPException:
        raise

    except Exception as exc:
        print(f"Loi lay chi tiet lich su: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the lay chi tiet lich su kiem tra."
        ) from exc

    finally:
        conn.close()


# ============================================================
# NHOM 3 - LICH SU KIEM TRA CNC (INSPECTIONS)
# API 3 - DELETE /inspections/{inspection_id}
# ============================================================

@app.delete("/inspections/{inspection_id}")
def delete_inspection(inspection_id: int):

    # 3.3.1. Kiem tra ID lich su
    if inspection_id <= 0:
        raise HTTPException(
            status_code=422,
            detail="ID lich su phai lon hon 0."
        )

    # 3.3.2. Ket noi Database
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        cursor = conn.cursor()

        # 3.3.3. Kiem tra lich su co ton tai
        inspection = cursor.execute(
            sql("""
            SELECT id, machine_id, risk_level
            FROM inspections
            WHERE id = ?
            """),
            (inspection_id,)
        ).fetchone()

        if inspection is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Khong tim thay lich su kiem tra "
                    f"co ID = {inspection_id}."
                )
            )

        # 3.3.4. Kiem tra cong viec bao tri lien quan
        maintenance_count = scalar(cursor.execute(
            sql("""
            SELECT COUNT(*)
            FROM maintenance
            WHERE inspection_id = ?
            """),
            (inspection_id,)
        ).fetchone())

        if maintenance_count > 0:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Khong the xoa lich su vi da co "
                    "cong viec bao tri lien quan."
                )
            )

        # 3.3.5. Xoa ban ghi lich su
        cursor.execute(
            sql("""
            DELETE FROM inspections
            WHERE id = ?
            """),
            (inspection_id,)
        )

        # 3.3.6. Luu thay doi
        conn.commit()

        # 3.3.7. Tra ket qua
        return {
            "message": "Xoa lich su kiem tra thanh cong!",
            "deleted_inspection": {
                "id": inspection["id"],
                "machine_id": inspection["machine_id"],
                "risk_level": inspection["risk_level"]
            }
        }

    except HTTPException:
        conn.rollback()
        raise

    except Exception as exc:
        conn.rollback()
        print(f"Loi xoa lich su kiem tra: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the xoa lich su kiem tra."
        ) from exc

    finally:
        conn.close()


# ============================================================
# NHOM 4 - QUAN LY BAO TRI CNC (MAINTENANCE)
# API 1 - POST /maintenance
# ============================================================

from datetime import date


# 4.1.1. Dinh nghia du lieu tao cong viec bao tri
class MaintenanceCreate(BaseModel):

    # ID may CNC bat buoc phai ton tai
    machine_id: int = Field(gt=0)

    # ID lich su du doan co the bo trong
    inspection_id: int | None = Field(default=None, gt=0)

    # Tieu de cong viec bao tri
    maintenance_title: str = Field(min_length=1)

    # Loai bao tri
    maintenance_type: str | None = None

    # Mo ta cong viec
    description: str | None = None

    # Ngay du kien bao tri
    scheduled_date: date

    # Ghi chu
    notes: str | None = None
    assignee: str | None = None
    priority: Literal["low", "medium", "high"] = "medium"


# 4.1.2. API tao cong viec bao tri
@app.post("/maintenance", status_code=201)
def create_maintenance(data: MaintenanceCreate):

    # Kiem tra tieu de khong chi chua khoang trang
    title = data.maintenance_title.strip()

    if not title:
        raise HTTPException(
            status_code=422,
            detail="Tieu de bao tri khong duoc de trong."
        )

    # Ket noi Database
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        cursor = conn.cursor()

        # Kiem tra may CNC ton tai
        machine = cursor.execute(
            sql("""
            SELECT id, machine_code
            FROM machines
            WHERE id = ?
            """),
            (data.machine_id,)
        ).fetchone()

        if machine is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Khong tim thay may CNC co ID = "
                    f"{data.machine_id}."
                )
            )

        # Kiem tra lich su neu duoc cung cap
        if data.inspection_id is not None:

            inspection = cursor.execute(
                sql("""
                SELECT id, machine_id
                FROM inspections
                WHERE id = ?
                """),
                (data.inspection_id,)
            ).fetchone()

            if inspection is None:
                raise HTTPException(
                    status_code=404,
                    detail=(
                        f"Khong tim thay lich su kiem tra "
                        f"co ID = {data.inspection_id}."
                    )
                )

            # Khong cho gan lich su cua may khac
            if inspection["machine_id"] != data.machine_id:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Lich su kiem tra khong thuoc "
                        "may CNC duoc chon."
                    )
                )

        # Them cong viec bao tri
        cursor.execute(
            sql("""
            INSERT INTO maintenance (
                machine_id,
                inspection_id,
                maintenance_title,
                maintenance_type,
                description,
                scheduled_date,
                status,
                notes, assignee, priority
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """),
            (
                data.machine_id,
                data.inspection_id,
                title,
                data.maintenance_type,
                data.description,
                data.scheduled_date.isoformat(),
                "pending",
                data.notes, data.assignee, data.priority
            )
        )

        maintenance_id = inserted_id(cursor)

        conn.commit()

        return {
            "message": "Tao cong viec bao tri thanh cong!",
            "maintenance": {
                "id": maintenance_id,
                "machine_id": data.machine_id,
                "machine_code": machine["machine_code"],
                "inspection_id": data.inspection_id,
                "maintenance_title": title,
                "maintenance_type": data.maintenance_type,
                "description": data.description,
                "scheduled_date": data.scheduled_date.isoformat(),
                "status": "pending",
                "assignee": data.assignee,
                "priority": data.priority,
                "notes": data.notes
            }
        }

    except HTTPException:
        conn.rollback()
        raise

    except Exception as exc:
        conn.rollback()
        print(f"Loi tao cong viec bao tri: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the tao cong viec bao tri."
        ) from exc

    finally:
        conn.close()


# ============================================================
# NHOM 4 - QUAN LY BAO TRI CNC (MAINTENANCE)
# API 2 - GET /maintenance
# ============================================================

@app.get("/maintenance")
def get_maintenance_list(
    machine_id: int | None = Query(default=None, gt=0),
    status: Literal["pending", "in_progress", "completed", "cancelled"] | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0)
):

    # 4.2.1. Tao danh sach dieu kien loc
    conditions = []
    params = []

    if machine_id is not None:
        conditions.append("mt.machine_id = ?")
        params.append(machine_id)

    if status is not None:
        conditions.append("mt.status = ?")
        params.append(status)

    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # 4.2.2. Ket noi Database
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 4.2.3. Dem tong so cong viec phu hop
        total = scalar(conn.execute(
            sql(f"""
            SELECT COUNT(*)
            FROM maintenance AS mt
            {where_clause}
            """),
            params
        ).fetchone())

        # 4.2.4. Lay danh sach cong viec bao tri
        rows = conn.execute(
            sql(f"""
            SELECT
                mt.id,
                mt.machine_id,
                m.machine_code,
                m.machine_name,
                mt.inspection_id,
                mt.maintenance_title,
                mt.maintenance_type,
                mt.description,
                mt.scheduled_date,
                mt.completed_date,
                mt.status,
                mt.notes,
                mt.assignee,
                mt.priority,
                mt.created_at,
                mt.updated_at
            FROM maintenance AS mt
            INNER JOIN machines AS m
                ON mt.machine_id = m.id
            {where_clause}
            ORDER BY mt.scheduled_date ASC, mt.id DESC
            LIMIT ? OFFSET ?
            """),
            params + [limit, offset]
        ).fetchall()

        # 4.2.5. Chuyen ket qua thanh JSON
        items = [dict(row) for row in rows]

        # 4.2.6. Tra du lieu cho Frontend
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": items
        }

    except Exception as exc:
        print(f"Loi lay danh sach bao tri: {exc}")
        raise HTTPException(
            status_code=500,
            detail="Khong the lay danh sach bao tri."
        ) from exc

    finally:
        conn.close()


# ============================================================
# NHOM 4 - QUAN LY BAO TRI CNC (MAINTENANCE)
# API 3 - GET /maintenance/{maintenance_id}
# ============================================================

@app.get("/maintenance/{maintenance_id}")
def get_maintenance_detail(
    maintenance_id: int = ApiPath(gt=0)
):
    # --------------------------------------------------------
    # 4.3.1. Nhan va kiem tra ID cong viec bao tri
    # --------------------------------------------------------
    #
    # maintenance_id duoc lay tu duong dan URL.
    #
    # Vi du:
    # GET /maintenance/2
    # -> maintenance_id = 2
    #
    # Path(gt=0) yeu cau ID phai la so nguyen lon hon 0.
    #
    # Neu ID khong hop le, FastAPI tu dong tra HTTP 422.
    # Vi vay khong can viet them cau lenh if de kiem tra ID.

    # --------------------------------------------------------
    # 4.3.2. Ket noi den SQLite Database
    # --------------------------------------------------------
    #
    # get_connection() mo ket noi den Database cua du an.
    #
    # Neu khong ket noi duoc, tra HTTP 503 de Frontend
    # biet rang he thong dang gap loi Database.

    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # ----------------------------------------------------
        # 4.3.3. Truy van chi tiet cong viec bao tri
        # ----------------------------------------------------
        #
        # SELECT:
        # Lay day du thong tin cua mot cong viec bao tri.
        #
        # INNER JOIN:
        # Ket hop bang maintenance va machines thong qua
        # mt.machine_id = m.id.
        #
        # Muc dich:
        # Lay them machine_code va machine_name de Frontend
        # hien thi thong tin may CNC de hieu hon.
        #
        # LEFT JOIN inspections:
        # Lay them risk_level cua lan du doan lien quan.
        #
        # Dung LEFT JOIN vi inspection_id co the la NULL.
        # Neu cong viec khong gan voi lich su du doan,
        # cong viec van duoc tra ve binh thuong.
        #
        # WHERE mt.id = ?:
        # Chi tim cong viec co ID duoc yeu cau.
        #
        # Dau ?:
        # Truyen gia tri tham so an toan vao SQL.
        #
        # fetchone():
        # Lay mot ban ghi duy nhat, hoac None neu khong co.

        row = conn.execute(
            sql("""
            SELECT
                mt.id,
                mt.machine_id,
                m.machine_code,
                m.machine_name,
                mt.inspection_id,
                i.risk_level AS inspection_risk_level,
                mt.maintenance_title,
                mt.maintenance_type,
                mt.description,
                mt.scheduled_date,
                mt.completed_date,
                mt.status,
                mt.notes,
                mt.assignee,
                mt.priority,
                mt.created_at,
                mt.updated_at

            FROM maintenance AS mt

            INNER JOIN machines AS m
                ON mt.machine_id = m.id

            LEFT JOIN inspections AS i
                ON mt.inspection_id = i.id

            WHERE mt.id = ?
            """),
            (maintenance_id,)
        ).fetchone()

        # ----------------------------------------------------
        # 4.3.4. Xu ly truong hop khong tim thay cong viec
        # --------------------------------------------------------
        #
        # Neu fetchone() tra ve None, ID khong ton tai.
        #
        # HTTP 404 giup Frontend phan biet:
        # - Khong tim thay cong viec
        # - Loi ket noi Database
        # - Loi he thong

        if row is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Khong tim thay cong viec bao tri "
                    f"co ID = {maintenance_id}."
                )
            )

        # ----------------------------------------------------
        # 4.3.5. Chuyen du lieu SQLite thanh Dictionary
        # ----------------------------------------------------
        #
        # SQLite tra ve du lieu duoi dang sqlite3.Row.
        #
        # dict(row) chuyen thanh Dictionary cua Python.
        # FastAPI se tu dong chuyen Dictionary thanh JSON.
        #
        # Khong can json.loads() vi bang maintenance
        # khong co cac cot JSON TEXT nhu bang inspections.

        maintenance = dict(row)

        # ----------------------------------------------------
        # 4.3.6. Tra ket qua chi tiet cho Frontend
        # ----------------------------------------------------
        #
        # API tra ve truc tiep thong tin cong viec.
        #
        # Frontend co the su dung du lieu nay de hien thi:
        # - Thong tin may CNC
        # - Lich su du doan lien quan
        # - Noi dung va loai bao tri
        # - Ngay du kien, ngay hoan thanh
        # - Trang thai va ghi chu
        #
        # API chi doc du lieu, khong thay doi Database.
        # Vi vay khong can goi conn.commit().

        return maintenance

    except HTTPException:
        # ----------------------------------------------------
        # 4.3.7. Giu nguyen cac loi HTTP da duoc xac dinh
        # ----------------------------------------------------
        #
        # Vi du: HTTP 404 khi khong tim thay cong viec.
        #
        # Khong chuyen cac loi nay thanh HTTP 500.

        raise

    except Exception as exc:
        # ----------------------------------------------------
        # 4.3.8. Xu ly cac loi Database khong mong muon
        # ----------------------------------------------------
        #
        # Ghi loi ra Terminal de phuc vu viec debug.
        #
        # Frontend nhan HTTP 500 va thong bao chung,
        # khong bi lo thong tin noi bo cua Database.

        print(f"Loi lay chi tiet bao tri: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the lay chi tiet cong viec bao tri."
        ) from exc

    finally:
        # ----------------------------------------------------
        # 4.3.9. Dong ket noi Database
        # ----------------------------------------------------
        #
        # finally luon duoc thuc hien sau khi truy van,
        # ke ca khi API tra ve thanh cong hoac gap loi.
        #
        # Dong ket noi de giai phong tai nguyen.

        conn.close()


# ============================================================
# NHOM 4 - QUAN LY BAO TRI CNC (MAINTENANCE)
# API 4 - PATCH /maintenance/{maintenance_id}
# ============================================================


# 4.4.1. Dinh nghia du lieu duoc phep cap nhat
# Tat ca cac truong deu khong bat buoc vi day la PATCH.
# Frontend chi can gui nhung truong muon thay doi.
class MaintenanceUpdate(BaseModel):

    maintenance_title: str | None = Field(
        default=None,
        min_length=1
    )

    maintenance_type: str | None = None

    description: str | None = None

    scheduled_date: date | None = None

    completed_date: date | None = None

    status: Literal[
        "pending",
        "in_progress",
        "completed",
        "cancelled"
    ] | None = None

    notes: str | None = None
    assignee: str | None = None
    priority: Literal["low", "medium", "high"] | None = None


# 4.4.2. Tao API cap nhat cong viec bao tri theo ID
# Path(gt=0) dam bao ID phai la so nguyen duong.
@app.patch("/maintenance/{maintenance_id}")
def update_maintenance(
    data: MaintenanceUpdate,
    maintenance_id: int = ApiPath(gt=0)
):

    # 4.4.3. Chi lay cac truong thuc su duoc gui len
    # exclude_unset=True giup phan biet:
    # - Truong khong duoc gui: giu nguyen gia tri cu.
    # - Truong duoc gui: cap nhat gia tri moi.
    update_data = data.model_dump(exclude_unset=True)

    # 4.4.4. Khong chap nhan yeu cau khong co truong cap nhat
    # Dieu nay tranh goi Database khi khong co thay doi nao.
    if not update_data:
        raise HTTPException(
            status_code=422,
            detail="Can cung cap it nhat mot truong de cap nhat."
        )

    # 4.4.5. Kiem tra va chuan hoa tieu de bao tri
    # strip() loai bo khoang trang thua o dau va cuoi.
    # Khong cho phep tieu de chi chua khoang trang.
    if "maintenance_title" in update_data:
        title = update_data["maintenance_title"]

        if title is None or not title.strip():
            raise HTTPException(
                status_code=422,
                detail="Tieu de bao tri khong duoc de trong."
            )

        update_data["maintenance_title"] = title.strip()

    # 4.4.6. Kiem tra ngay bao tri du kien
    # scheduled_date la truong bat buoc trong Database.
    # Vi vay khong cho phep cap nhat thanh NULL.
    if (
        "scheduled_date" in update_data
        and update_data["scheduled_date"] is None
    ):
        raise HTTPException(
            status_code=422,
            detail="Ngay bao tri du kien khong duoc de trong."
        )

    # 4.4.7. Kiem tra trang thai neu duoc gui len
    # status khong duoc NULL vi Database can trang thai.
    if (
        "status" in update_data
        and update_data["status"] is None
    ):
        raise HTTPException(
            status_code=422,
            detail="Trang thai bao tri khong duoc de trong."
        )

    if "priority" in update_data and update_data["priority"] is None:
        raise HTTPException(status_code=422, detail="Priority cannot be null.")

    # 4.4.8. Chuyen ngay thang thanh chuoi ISO
    # SQLite luu ngay duoi dang TEXT: YYYY-MM-DD.
    # Chi chuyen doi neu gia tri ngay khong phai NULL.
    for field in ["scheduled_date", "completed_date"]:
        if field in update_data and update_data[field] is not None:
            update_data[field] = update_data[field].isoformat()

    # 4.4.9. Ket noi den SQLite Database
    # Neu ket noi that bai, tra HTTP 503 cho Frontend.
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        cursor = conn.cursor()

        # 4.4.10. Kiem tra cong viec bao tri co ton tai
        # Neu ID khong co trong Database, tra HTTP 404.
        existing = cursor.execute(
            sql("""
            SELECT *
            FROM maintenance
            WHERE id = ?
            """),
            (maintenance_id,)
        ).fetchone()

        if existing is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Khong tim thay cong viec bao tri "
                    f"co ID = {maintenance_id}."
                )
            )

        # 4.4.11. Xac dinh trang thai sau khi cap nhat
        # Neu Frontend khong gui status, su dung status cu.
        new_status = update_data.get(
            "status",
            existing["status"]
        )

        # 4.4.12. Xu ly ngay hoan thanh theo trang thai
        # Khi chuyen sang completed:
        # - Neu chua co completed_date, tu dong lay ngay hien tai.
        #
        # Khi chuyen tu completed sang trang thai khac:
        # - Xoa completed_date cu neu khong gui ngay moi.
        #
        # Neu Frontend gui completed_date, uu tien gia tri do.
        if new_status == "completed":

            completed_date = update_data.get(
                "completed_date",
                existing["completed_date"]
            )

            if completed_date is None:
                update_data["completed_date"] = date.today().isoformat()

        elif "status" in update_data:

            # Khong giu ngay hoan thanh khi cong viec
            # da duoc chuyen ve trang thai chua hoan thanh.
            if "completed_date" not in update_data:
                update_data["completed_date"] = None

        # 4.4.13. Kiem tra tinh nhat quan cua du lieu
        # Chi cong viec completed moi duoc co ngay hoan thanh.
        if (
            new_status != "completed"
            and update_data.get("completed_date") is not None
        ):
            raise HTTPException(
                status_code=422,
                detail=(
                    "Chi cong viec da hoan thanh moi "
                    "duoc co ngay hoan thanh."
                )
            )

        # 4.4.14. Tao cau lenh UPDATE linh hoat
        # Chi cac cot nam trong update_data moi duoc cap nhat.
        #
        # Ten cot duoc lay tu cac truong co dinh cua Model,
        # khong lay truc tiep tu SQL do nguoi dung nhap.
        #
        # Dau ? giup truyen gia tri an toan vao SQLite.
        set_clauses = []
        params = []

        for field, value in update_data.items():
            set_clauses.append(f"{field} = ?")
            params.append(value)

        # 4.4.15. Cap nhat thoi gian sua doi
        # CURRENT_TIMESTAMP su dung thoi gian UTC cua SQLite.
        set_clauses.append(
            "updated_at = CURRENT_TIMESTAMP"
        )

        # 4.4.16. Ghep cac cot can cap nhat thanh cau lenh SQL
        # Vi du:
        # UPDATE maintenance
        # SET status = ?, completed_date = ?,
        #     updated_at = CURRENT_TIMESTAMP
        # WHERE id = ?
        set_clause = ", ".join(set_clauses)
        params.append(maintenance_id)

        cursor.execute(
            sql(f"""
            UPDATE maintenance
            SET {set_clause}
            WHERE id = ?
            """),
            params
        )

        # 4.4.17. Luu thay doi vao Database
        # commit() xac nhan cac thay doi duoc ghi xuong SQLite.
        conn.commit()

        # 4.4.18. Lay lai cong viec sau khi cap nhat
        # INNER JOIN giup lay them thong tin ma va ten may.
        # Tra du lieu moi de Frontend cap nhat giao dien ngay.
        updated = cursor.execute(
            sql("""
            SELECT
                mt.*,
                m.machine_code,
                m.machine_name
            FROM maintenance AS mt
            INNER JOIN machines AS m
                ON mt.machine_id = m.id
            WHERE mt.id = ?
            """),
            (maintenance_id,)
        ).fetchone()

        # 4.4.19. Tra ket qua cap nhat thanh cong
        # dict(updated) chuyen SQLite Row thanh Dictionary.
        return {
            "message": "Cap nhat cong viec bao tri thanh cong!",
            "maintenance": dict(updated)
        }

    except HTTPException:
        # 4.4.20. Giu nguyen cac loi HTTP co chu dich
        # Vi du HTTP 404, 422; khong chuyen thanh HTTP 500.
        conn.rollback()
        raise

    except Exception as exc:
        # 4.4.21. Hoan tac giao dich neu co loi bat ngo
        # rollback() tranh luu thay doi dang do.
        conn.rollback()

        print(f"Loi cap nhat bao tri: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the cap nhat cong viec bao tri."
        ) from exc

    finally:
        # 4.4.22. Dong ket noi sau khi xu ly
        # finally luon chay du thanh cong hay that bai.
        conn.close()


# ============================================================
# NHOM 4 - QUAN LY BAO TRI CNC (MAINTENANCE)
# API 5 - DELETE /maintenance/{maintenance_id}
# ============================================================


# 4.5.1. Tao API xoa cong viec bao tri theo ID
# Phuong thuc DELETE duoc su dung khi can xoa vinh vien.
# Path(gt=0) yeu cau maintenance_id phai lon hon 0.
@app.delete("/maintenance/{maintenance_id}")
def delete_maintenance(
    maintenance_id: int = ApiPath(gt=0)
):

    # 4.5.2. Ket noi den SQLite Database
    # Neu khong the ket noi, tra HTTP 503 cho Frontend.
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        cursor = conn.cursor()

        # 4.5.3. Kiem tra cong viec bao tri co ton tai
        # SELECT lay thong tin can thiet truoc khi xoa.
        # Dau ? giup truyen ID an toan, tranh SQL Injection.
        # fetchone() tra ve None neu khong tim thay ban ghi.
        maintenance = cursor.execute(
            sql("""
            SELECT
                id,
                machine_id,
                inspection_id,
                maintenance_title,
                status
            FROM maintenance
            WHERE id = ?
            """),
            (maintenance_id,)
        ).fetchone()

        # 4.5.4. Tra HTTP 404 neu ID khong ton tai
        # Khong thuc hien DELETE khi khong co ban ghi.
        if maintenance is None:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Khong tim thay cong viec bao tri "
                    f"co ID = {maintenance_id}."
                )
            )

        # 4.5.5. Luu thong tin cong viec truoc khi xoa
        # Sau khi DELETE, ban ghi se khong con trong Database.
        # Vi vay can giu thong tin de tra ve cho Frontend.
        deleted_data = dict(maintenance)

        # 4.5.6. Xoa cong viec bao tri theo ID
        # Cau lenh nay chi tac dong den bang maintenance.
        # Khong xoa ban ghi trong machines hay inspections.
        cursor.execute(
            sql("""
            DELETE FROM maintenance
            WHERE id = ?
            """),
            (maintenance_id,)
        )

        # 4.5.7. Luu thay doi vao SQLite
        # commit() xac nhan thao tac xoa vinh vien.
        # Neu co loi truoc commit(), rollback() se hoan tac.
        conn.commit()

        # 4.5.8. Tra ket qua xoa thanh cong cho Frontend
        # Frontend co the dua vao ID de xoa dong tu giao dien.
        return {
            "message": "Xoa cong viec bao tri thanh cong!",
            "deleted_maintenance": deleted_data
        }

    except HTTPException:
        # 4.5.9. Giu nguyen cac loi HTTP co chu dich
        # Vi du HTTP 404 khi khong tim thay cong viec.
        conn.rollback()
        raise

    except Exception as exc:
        # 4.5.10. Xu ly loi Database khong mong muon
        # rollback() hoan tac cac thay doi chua commit.
        # HTTP 500 thong bao loi he thong cho Frontend.
        conn.rollback()

        print(f"Loi xoa cong viec bao tri: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the xoa cong viec bao tri."
        ) from exc

    finally:
        # 4.5.11. Dong ket noi Database
        # finally luon chay ke ca khi thanh cong hoac gap loi.
        # Giai phong tai nguyen va tranh giu ket noi khong can.
        conn.close()


# ============================================================
# NHOM 5 - BAO CAO VA THONG KE (REPORTS)
# API 1 - GET /reports/summary
# ============================================================


# 5.1.1. Tao API lay thong ke tong quan he thong
# API nay cung cap so lieu cho Dashboard tren Frontend.
# Chi doc du lieu tu SQLite, khong thay doi Database.
@app.get("/reports/summary")
def get_reports_summary():

    # 5.1.2. Ket noi den SQLite Database
    # Neu khong ket noi duoc, tra HTTP 503.
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 5.1.3. Dem tong so may CNC trong he thong
        # COUNT(*) dem tat ca ban ghi trong bang machines.
        # fetchone()[0] lay gia tri dem tu ket qua SQL.
        total_machines = scalar(conn.execute(
            sql("""
            SELECT COUNT(*)
            FROM machines
            """)
        ).fetchone())

        # 5.1.4. Dem tong so luot kiem tra va du doan
        # Moi ban ghi inspections tuong ung mot luot du doan.
        # Bao gom ca du doan co va khong gan voi may CNC.
        total_inspections = scalar(conn.execute(
            sql("""
            SELECT COUNT(*)
            FROM inspections
            """)
        ).fetchone())

        # 5.1.5. Thong ke so luot du doan theo muc rui ro
        # SUM(CASE WHEN ...) dem tung nhom Normal/Warning/Danger.
        # COALESCE(..., 0) tra ve 0 neu bang chua co du lieu.
        risk_row = conn.execute(
            sql("""
            SELECT
                COALESCE(
                    SUM(CASE WHEN risk_level = 'Normal'
                        THEN 1 ELSE 0 END), 0
                ) AS normal_count,

                COALESCE(
                    SUM(CASE WHEN risk_level = 'Warning'
                        THEN 1 ELSE 0 END), 0
                ) AS warning_count,

                COALESCE(
                    SUM(CASE WHEN risk_level = 'Danger'
                        THEN 1 ELSE 0 END), 0
                ) AS danger_count

            FROM inspections
            """)
        ).fetchone()

        # 5.1.6. Tinh so luot du doan co nguy co hong
        # predicted_class = 1 nghia la mo hinh du doan hong.
        # Gia tri nay khac voi nhom muc do rui ro risk_level.
        predicted_failure_count = scalar(conn.execute(
            sql("""
            SELECT COUNT(*)
            FROM inspections
            WHERE predicted_class = 1
            """)
        ).fetchone())

        # 5.1.7. Tinh xac suat hong trung binh
        # AVG() tinh trung binh failure_probability.
        # COALESCE dam bao tra ve 0 khi chua co lich su.
        average_failure_probability = scalar(conn.execute(
            sql("""
            SELECT COALESCE(
                AVG(failure_probability), 0
            )
            FROM inspections
            """)
        ).fetchone())

        # 5.1.8. Dem tong so cong viec bao tri
        # Bao gom tat ca trang thai cua cong viec.
        total_maintenance = scalar(conn.execute(
            sql("""
            SELECT COUNT(*)
            FROM maintenance
            """)
        ).fetchone())

        # 5.1.9. Thong ke cong viec bao tri theo trang thai
        # pending: Cho thuc hien.
        # in_progress: Dang thuc hien.
        # completed: Da hoan thanh.
        # cancelled: Da huy.
        maintenance_row = conn.execute(
            sql("""
            SELECT
                COALESCE(
                    SUM(CASE WHEN status = 'pending'
                        THEN 1 ELSE 0 END), 0
                ) AS pending_count,

                COALESCE(
                    SUM(CASE WHEN status = 'in_progress'
                        THEN 1 ELSE 0 END), 0
                ) AS in_progress_count,

                COALESCE(
                    SUM(CASE WHEN status = 'completed'
                        THEN 1 ELSE 0 END), 0
                ) AS completed_count,

                COALESCE(
                    SUM(CASE WHEN status = 'cancelled'
                        THEN 1 ELSE 0 END), 0
                ) AS cancelled_count

            FROM maintenance
            """)
        ).fetchone()

        # 5.1.10. Lay thoi gian du doan gan nhat
        # MAX(created_at) tim thoi diem tao ban ghi moi nhat.
        # Neu chua co du doan, gia tri tra ve la NULL.
        last_inspection_at = scalar(conn.execute(
            sql("""
            SELECT MAX(created_at)
            FROM inspections
            """)
        ).fetchone())

        # 5.1.11. Tong hop thong ke thanh cau truc JSON
        # Tach thanh cac nhom de Frontend de xu ly:
        # - machines: Thong tin tong quan may CNC.
        # - inspections: Thong ke cac lan du doan.
        # - risk_distribution: Phan bo muc do rui ro.
        # - maintenance: Thong ke cong viec bao tri.
        return {
            "machines": {
                "total": total_machines
            },

            "inspections": {
                "total": total_inspections,
                "predicted_failure_count": predicted_failure_count,
                "average_failure_probability": round(
                    average_failure_probability, 4
                ),
                "last_inspection_at": last_inspection_at
            },

            "risk_distribution": {
                "Normal": risk_row["normal_count"],
                "Warning": risk_row["warning_count"],
                "Danger": risk_row["danger_count"]
            },

            "maintenance": {
                "total": total_maintenance,
                "pending": maintenance_row["pending_count"],
                "in_progress": maintenance_row["in_progress_count"],
                "completed": maintenance_row["completed_count"],
                "cancelled": maintenance_row["cancelled_count"]
            }
        }

    except Exception as exc:
        # 5.1.12. Xu ly loi truy van hoac xu ly du lieu
        # Ghi loi trong Terminal de ho tro debug.
        # Tra HTTP 500 ma khong lo chi tiet noi bo.
        print(f"Loi thong ke tong quan: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the lay bao cao tong quan."
        ) from exc

    finally:
        # 5.1.13. Dong ket noi SQLite sau khi truy van
        # finally luon chay du API thanh cong hay that bai.
        conn.close()


# ============================================================
# NHOM 5 - BAO CAO VA THONG KE (REPORTS)
# API 2 - GET /reports/trends
# ============================================================


# 5.2.1. Tao API thong ke xu huong du doan theo ngay
# API cung cap du lieu cho bieu do duong va bieu do cot.
# Co the loc theo may CNC va khoang ngay duoc chon.
@app.get("/reports/trends")
def get_reports_trends(
    machine_id: int | None = Query(default=None, gt=0),
    start_date: date | None = None,
    end_date: date | None = None
):

    # 5.2.2. Kiem tra khoang thoi gian thong ke
    # Ngay bat dau khong duoc lon hon ngay ket thuc.
    # Neu khong hop le, tra HTTP 422 de Frontend thong bao.
    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise HTTPException(
            status_code=422,
            detail="Ngay bat dau khong duoc lon hon ngay ket thuc."
        )

    # 5.2.3. Tao danh sach dieu kien loc SQL
    # Moi dieu kien chi duoc them neu nguoi dung cung cap.
    # Dau ? giup truyen gia tri an toan vao SQLite.
    conditions = []
    params = []

    # 5.2.4. Loc theo ID may CNC neu duoc cung cap
    # Neu khong co machine_id, thong ke tat ca cac may.
    if machine_id is not None:
        conditions.append("machine_id = ?")
        params.append(machine_id)

    # 5.2.5. Loc tu ngay bat dau
    # date(created_at) lay phan ngay tu chuoi thoi gian.
    # Du lieu created_at dang duoc luu theo gio UTC.
    if start_date is not None:
        conditions.append("date(created_at) >= ?")
        params.append(start_date.isoformat())

    # 5.2.6. Loc den ngay ket thuc
    # Dau >= va <= giup bao gom ca hai ngay bien.
    if end_date is not None:
        conditions.append("date(created_at) <= ?")
        params.append(end_date.isoformat())

    # 5.2.7. Ghep cac dieu kien thanh menh de WHERE
    # AND yeu cau ban ghi thoa man tat ca dieu kien loc.
    # Neu khong co dieu kien, lay toan bo lich su.
    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # 5.2.8. Ket noi den SQLite Database
    # Neu ket noi that bai, tra HTTP 503.
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 5.2.9. Thong ke cac lan du doan theo tung ngay
        # date(created_at) chuyen thoi gian thanh ngay.
        #
        # GROUP BY:
        # Gom cac lan du doan co cung ngay thanh mot nhom.
        #
        # COUNT(*):
        # Dem so lan du doan trong ngay.
        #
        # SUM(CASE WHEN ...):
        # Dem so lan thuoc tung muc rui ro.
        #
        # AVG():
        # Tinh xac suat hong trung binh trong ngay.
        #
        # ORDER BY:
        # Sap xep ngay tang dan de ve bieu do thoi gian.
        rows = conn.execute(
            sql(f"""
            SELECT
                date(created_at) AS report_date,

                COUNT(*) AS total_inspections,

                SUM(
                    CASE WHEN risk_level = 'Normal'
                    THEN 1 ELSE 0 END
                ) AS normal_count,

                SUM(
                    CASE WHEN risk_level = 'Warning'
                    THEN 1 ELSE 0 END
                ) AS warning_count,

                SUM(
                    CASE WHEN risk_level = 'Danger'
                    THEN 1 ELSE 0 END
                ) AS danger_count,

                SUM(
                    CASE WHEN predicted_class = 1
                    THEN 1 ELSE 0 END
                ) AS predicted_failure_count,

                AVG(
                    failure_probability
                ) AS average_failure_probability

            FROM inspections

            {where_clause}

            GROUP BY date(created_at)

            ORDER BY report_date ASC
            """),
            params
        ).fetchall()

        # 5.2.10. Chuyen ket qua SQLite thanh danh sach JSON
        # Moi phan tu dai dien cho thong ke cua mot ngay.
        # round(..., 4) lam tron xac suat de de hien thi.
        items = []

        for row in rows:
            items.append({
                "date": row["report_date"],
                "total_inspections": row["total_inspections"],
                "Normal": row["normal_count"],
                "Warning": row["warning_count"],
                "Danger": row["danger_count"],
                "predicted_failure_count": row[
                    "predicted_failure_count"
                ],
                "average_failure_probability": round(
                    row["average_failure_probability"], 4
                )
            })

        # 5.2.11. Tinh tong so ngay co du lieu du doan
        # Moi phan tu trong items tuong ung mot ngay.
        total_days = len(items)

        # 5.2.12. Tra ket qua thong ke cho Frontend
        # filters cho biet bo loc da su dung.
        # items cung cap du lieu de ve bieu do.
        return {
            "filters": {
                "machine_id": machine_id,
                "start_date": (
                    start_date.isoformat()
                    if start_date is not None
                    else None
                ),
                "end_date": (
                    end_date.isoformat()
                    if end_date is not None
                    else None
                )
            },
            "total_days": total_days,
            "items": items
        }

    except Exception as exc:
        # 5.2.13. Xu ly loi truy van Database
        # Tra HTTP 500 neu co loi khong mong muon.
        print(f"Loi thong ke xu huong: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the lay bao cao xu huong."
        ) from exc

    finally:
        # 5.2.14. Dong ket noi SQLite
        # Dam bao giai phong ket noi sau moi yeu cau.
        conn.close()


# ============================================================
# NHOM 5 - BAO CAO VA THONG KE (REPORTS)
# API 3 - GET /reports/parameters
# ============================================================


# 5.3.1. Tao API thong ke cac thong so van hanh CNC
# API doc du lieu da luu trong bang inspections.
# Khong chay lai mo hinh AI va khong thay doi Database.
@app.get("/reports/parameters")
def get_reports_parameters(
    machine_id: int | None = Query(default=None, gt=0),
    start_date: date | None = None,
    end_date: date | None = None
):

    # 5.3.2. Kiem tra khoang ngay thong ke
    # Neu ca hai ngay duoc cung cap, ngay bat dau
    # khong duoc lon hon ngay ket thuc.
    if (
        start_date is not None
        and end_date is not None
        and start_date > end_date
    ):
        raise HTTPException(
            status_code=422,
            detail="Ngay bat dau khong duoc lon hon ngay ket thuc."
        )

    # 5.3.3. Khai bao cac thong so can thong ke
    # Moi thong so gom ten cot trong Database va don vi.
    # Danh sach co dinh giup tranh dua ten cot tuy y vao SQL.
    parameter_config = {
        "air_temperature": {
            "label": "Air temperature",
            "unit": "K"
        },
        "process_temperature": {
            "label": "Process temperature",
            "unit": "K"
        },
        "rotational_speed": {
            "label": "Rotational speed",
            "unit": "rpm"
        },
        "torque": {
            "label": "Torque",
            "unit": "Nm"
        },
        "tool_wear": {
            "label": "Tool wear",
            "unit": "min"
        },
        "temp_diff": {
            "label": "Temperature difference",
            "unit": "K"
        },
        "power": {
            "label": "Power",
            "unit": "W"
        }
    }

    # 5.3.4. Tao cac dieu kien loc du lieu
    # Neu khong truyen tham so, thong ke toan bo lich su.
    # Cac gia tri do nguoi dung nhap duoc truyen qua dau ?.
    conditions = []
    params = []

    # 5.3.5. Loc theo may CNC neu co machine_id
    # Chi thong ke cac lan du doan thuoc may duoc chon.
    if machine_id is not None:
        conditions.append("machine_id = ?")
        params.append(machine_id)

    # 5.3.6. Loc cac ban ghi tu ngay bat dau
    # date(created_at) lay phan ngay theo UTC trong SQLite.
    if start_date is not None:
        conditions.append("date(created_at) >= ?")
        params.append(start_date.isoformat())

    # 5.3.7. Loc cac ban ghi den ngay ket thuc
    # Dau <= giup bao gom ca ngay ket thuc.
    if end_date is not None:
        conditions.append("date(created_at) <= ?")
        params.append(end_date.isoformat())

    # 5.3.8. Ghep cac dieu kien loc thanh menh de WHERE
    # AND yeu cau ban ghi thoa man tat ca dieu kien.
    where_clause = ""

    if conditions:
        where_clause = "WHERE " + " AND ".join(conditions)

    # 5.3.9. Ket noi den SQLite Database
    # Neu khong the ket noi, tra HTTP 503.
    try:
        conn = get_connection()

    except Exception as exc:
        print(f"Loi ket noi Database: {exc}")

        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        # 5.3.10. Dem tong so luot du doan phu hop bo loc
        # COUNT(*) dem so ban ghi inspections thoa dieu kien.
        total_inspections = scalar(conn.execute(
            sql(f"""
            SELECT COUNT(*)
            FROM inspections
            {where_clause}
            """),
            params
        ).fetchone())

        # 5.3.11. Tao danh sach chua ket qua thong ke
        # Moi phan tu se dai dien cho mot thong so van hanh.
        parameters = []

        # 5.3.12. Lan luot thong ke tung thong so
        # MIN: Gia tri nho nhat.
        # MAX: Gia tri lon nhat.
        # AVG: Gia tri trung binh.
        # COUNT(column): So ban ghi co gia tri khac NULL.
        #
        # temp_diff va power co the NULL o du lieu cu.
        # COUNT(column) giup khong tinh cac gia tri NULL.
        for column, config in parameter_config.items():

            # 5.3.13. Truy van thong ke cho thong so hien tai
            # Ten cot lay tu parameter_config co dinh.
            # Gia tri loc van duoc truyen an toan qua params.
            row = conn.execute(
                sql(f"""
                SELECT
                    MIN({column}) AS min_value,
                    MAX({column}) AS max_value,
                    AVG({column}) AS avg_value,
                    COUNT({column}) AS valid_count
                FROM inspections
                {where_clause}
                """),
                params
            ).fetchone()

            # 5.3.14. Xu ly truong hop khong co du lieu
            # MIN, MAX, AVG tra NULL neu khong co gia tri.
            # Giu NULL de Frontend phan biet voi gia tri 0.
            min_value = row["min_value"]
            max_value = row["max_value"]
            avg_value = row["avg_value"]

            # 5.3.15. Lam tron cac gia tri de de hien thi
            # Khong lam tron NULL vi se gay loi Python.
            if min_value is not None:
                min_value = round(min_value, 4)

            if max_value is not None:
                max_value = round(max_value, 4)

            if avg_value is not None:
                avg_value = round(avg_value, 4)

            # 5.3.16. Them ket qua thong so vao danh sach
            # Frontend co the su dung de ve bieu do
            # hoac hien thi bang thong ke.
            parameters.append({
                "parameter": column,
                "label": config["label"],
                "unit": config["unit"],
                "count": row["valid_count"],
                "min": min_value,
                "max": max_value,
                "avg": avg_value
            })

        # 5.3.17. Tra ket qua thong ke cho Frontend
        # filters: Bo loc dang duoc ap dung.
        # total_inspections: So luot du doan phu hop.
        # parameters: Thong ke chi tiet cua 7 thong so.
        return {
            "filters": {
                "machine_id": machine_id,
                "start_date": (
                    start_date.isoformat()
                    if start_date is not None
                    else None
                ),
                "end_date": (
                    end_date.isoformat()
                    if end_date is not None
                    else None
                )
            },
            "total_inspections": total_inspections,
            "parameters": parameters
        }

    except Exception as exc:
        # 5.3.18. Xu ly loi truy van khong mong muon
        # Ghi chi tiet loi trong Terminal de debug.
        # Tra HTTP 500 cho Frontend.
        print(f"Loi thong ke thong so: {exc}")

        raise HTTPException(
            status_code=500,
            detail="Khong the lay bao cao thong so."
        ) from exc

    finally:
        # 5.3.19. Dong ket noi Database sau khi xu ly
        # finally luon duoc thuc hien de giai phong tai nguyen.
        conn.close()


# ============================================================
# NHOM 2 - PREDICTION
# API 2 - POST /predict/batch
# ============================================================

import io
import csv
import json
import math

from fastapi import UploadFile, File
from pydantic import ValidationError


@app.post("/predict/batch")
async def predict_batch(file: UploadFile = File(...)):

    # 1. Kiem tra dinh dang file
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=422,
            detail="Chi chap nhan file CSV."
        )

    # 2. Doc file, gioi han 5 MB
    max_size = 5 * 1024 * 1024
    content = await file.read(max_size + 1)
    await file.close()

    if len(content) > max_size:
        raise HTTPException(
            status_code=413,
            detail="File CSV khong duoc vuot qua 5 MB."
        )

    try:
        csv_text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=422,
            detail="File CSV phai su dung ma hoa UTF-8."
        )

    # 3. Doc cac dong CSV
    reader = csv.DictReader(io.StringIO(csv_text))

    required_columns = [
        "Type",
        "air_temperature",
        "process_temperature",
        "rotational_speed",
        "torque",
        "tool_wear"
    ]

    if reader.fieldnames is None:
        raise HTTPException(
            status_code=422,
            detail="File CSV khong co dong tieu de."
        )

    reader.fieldnames = [
        name.strip() if name is not None else ""
        for name in reader.fieldnames
    ]

    if len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise HTTPException(
            status_code=422,
            detail="File CSV co ten cot bi trung."
        )

    missing = [
        name for name in required_columns
        if name not in reader.fieldnames
    ]

    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Thieu cot bat buoc: {', '.join(missing)}"
        )

    # 4. Chuan bi ket qua
    total_rows = 0
    success_count = 0
    errors = []
    results = []

    # 5. Ket noi Database
    try:
        conn = get_connection()
    except Exception as exc:
        print(f"Loi ket noi Database batch: {exc}")
        raise HTTPException(
            status_code=503,
            detail="Khong the ket noi Database."
        ) from exc

    try:
        cursor = conn.cursor()

        # 6. Xu ly tung dong CSV
        for row_number, row in enumerate(reader, start=2):

            # Bo qua dong rong
            if not any(
                str(value).strip()
                for value in row.values()
                if value is not None
            ):
                continue

            total_rows += 1

            # Gioi han so dong trong mot lan du doan
            if total_rows > 100:
                raise HTTPException(
                    status_code=413,
                    detail="Moi lan chi duoc du doan toi da 100 dong."
                )

            try:
                # 6.1. Chuan hoa du lieu
                cleaned = {
                    key: value.strip()
                    if isinstance(value, str) else value
                    for key, value in row.items()
                    if key is not None
                }

                machine_id_raw = cleaned.get("machine_id")

                if machine_id_raw in (None, ""):
                    machine_id = None
                else:
                    machine_id = int(machine_id_raw)

                # 6.2. Su dung cung quy tac voi POST /predict
                data = MachineInput(
                    machine_id=machine_id,
                    Type=cleaned["Type"],
                    air_temperature=cleaned["air_temperature"],
                    process_temperature=cleaned["process_temperature"],
                    rotational_speed=cleaned["rotational_speed"],
                    torque=cleaned["torque"],
                    tool_wear=cleaned["tool_wear"]
                )

                # 6.3. Kiem tra may CNC neu co machine_id
                if data.machine_id is not None:
                    machine = cursor.execute(
                        sql("SELECT id FROM machines WHERE id = ?"),
                        (data.machine_id,)
                    ).fetchone()

                    if machine is None:
                        raise ValueError(
                            f"Khong tim thay may ID {data.machine_id}."
                        )

                # 6.4. Chuyen ve ten dac trung cua mo hinh
                machine_data = {
                    "Type": data.Type,
                    "Air temperature [K]": data.air_temperature,
                    "Process temperature [K]": data.process_temperature,
                    "Rotational speed [rpm]": data.rotational_speed,
                    "Torque [Nm]": data.torque,
                    "Tool wear [min]": data.tool_wear
                }

                # 6.5. Goi Prediction Engine hien tai
                prediction = engine.run_prediction_engine(
                    machine_data
                )

                failure = prediction["failure_prediction"]
                risk = prediction["risk_assessment"]

                parameter_records = prediction[
                    "parameter_monitoring"
                ].to_dict(orient="records")

                shap = prediction["shap_explanation"]

                shap_data = {
                    "failure_probability": shap[
                        "failure_probability"
                    ],
                    "base_value": shap["base_value"],
                    "reconstructed_probability": shap[
                        "reconstructed_probability"
                    ],
                    "contributions": shap[
                        "contributions"
                    ].to_dict(orient="records")
                }

                recommendation = prediction[
                    "inspection_recommendation"
                ]

                recommendation_data = {
                    "risk_level": recommendation["risk_level"],
                    "general_action": recommendation[
                        "general_action"
                    ],
                    "abnormal_parameter_count": recommendation[
                        "abnormal_parameter_count"
                    ],
                    "recommendations": recommendation[
                        "recommendations"
                    ].to_dict(orient="records")
                }

                input_df = prediction["input_data"]
                temp_diff = float(
                    input_df.iloc[0]["temp_diff"]
                )
                power = float(
                    input_df.iloc[0]["power"]
                )

                # 6.6. Luu lich su voi source = batch
                cursor.execute(
                    sql("""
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
                        source
                    )
                    VALUES (
                        ?, ?, ?, ?, ?, ?, ?, ?, ?,
                        ?, ?, ?, ?, ?, ?, ?, ?, ?
                    )
                    """),
                    (
                        data.machine_id,
                        data.Type,
                        data.air_temperature,
                        data.process_temperature,
                        data.rotational_speed,
                        data.torque,
                        data.tool_wear,
                        temp_diff,
                        power,
                        float(failure["failure_probability"]),
                        int(failure["prediction"]),
                        risk["risk_level"],
                        float(failure["binary_threshold"]),
                        json.dumps(
                            parameter_records,
                            ensure_ascii=False,
                            allow_nan=False
                        ),
                        json.dumps(
                            shap_data,
                            ensure_ascii=False,
                            allow_nan=False
                        ),
                        json.dumps(
                            recommendation_data,
                            ensure_ascii=False,
                            allow_nan=False
                        ),
                        "rf_v1.0.0",
                        "batch"
                    )
                )

                inspection_id = inserted_id(cursor)

                results.append({
                    "row": row_number,
                    "inspection_id": inspection_id,
                    "machine_id": data.machine_id,
                    "failure_probability": failure[
                        "failure_probability"
                    ],
                    "prediction": failure["prediction"],
                    "risk_level": risk["risk_level"]
                })

                success_count += 1

            except (ValueError, TypeError, ValidationError,
                    KeyError, IndexError) as exc:

                # Dong loi khong lam dung toan bo batch
                errors.append({
                    "row": row_number,
                    "error": str(exc)
                })

        # 7. Chi commit sau khi xu ly het file
        conn.commit()

    except HTTPException:
        conn.rollback()
        raise

    except Exception as exc:
        conn.rollback()
        print(f"Loi xu ly batch: {exc}")
        raise HTTPException(
            status_code=500,
            detail="Khong the xu ly du doan hang loat."
        ) from exc

    finally:
        conn.close()

    # 8. Tra ket qua tong hop
    return {
        "message": "Da xu ly file CSV.",
        "total_rows": total_rows,
        "success_count": success_count,
        "error_count": len(errors),
        "results": results,
        "errors": errors
    }






# Serve frontend from the same origin as FastAPI.
app.mount("/ui", StaticFiles(directory=PROJECT_ROOT / "frontend", html=True), name="ui")
