from __future__ import annotations

import io
import secrets
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from ..auth import get_current_user, require_roles
from ..database import get_db, hash_password
from ..schemas import (
    EmployeeCreatePayload,
    EmployeeUpdatePayload,
    AnnouncementPayload,
    HolidayPayload,
    LocationPayload,
    MonthLockPayload,
    ResetPasswordPayload,
    RulesUpdatePayload,
    ShiftPayload,
    ShiftStaffingPayload,
    TeamPayload,
)
from ..utils import vietnam_now, vietnam_today, write_audit

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/announcements")
def list_announcements(current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT announcement_date, title, message, updated_at FROM announcements ORDER BY announcement_date DESC LIMIT 60"
        ).fetchall()
    return [dict(row) for row in rows]


@router.put("/announcements")
def save_announcement(
    payload: AnnouncementPayload,
    current_user: dict = Depends(require_roles("admin")),
):
    try:
        announcement_date = date.fromisoformat(payload.announcement_date).isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Ngày thông báo không hợp lệ") from exc
    title = payload.title.strip()
    message = payload.message.strip()
    if len(title) < 2 or len(message) < 2:
        raise HTTPException(status_code=422, detail="Tiêu đề và nội dung không được để trống")
    with get_db() as conn:
        conn.execute(
            """INSERT INTO announcements (announcement_date, title, message, created_by, updated_at)
               VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(announcement_date) DO UPDATE SET title = excluded.title, message = excluded.message,
                   created_by = excluded.created_by, updated_at = CURRENT_TIMESTAMP""",
            (announcement_date, title, message, current_user["id"]),
        )
        write_audit(conn, current_user["id"], "SAVE_ANNOUNCEMENT", "announcement", announcement_date, title)
    return {"message": f"Đã lưu thông báo cho ngày {announcement_date}"}


@router.delete("/announcements/{announcement_date}")
def delete_announcement(
    announcement_date: str,
    current_user: dict = Depends(require_roles("admin")),
):
    try:
        announcement_date = date.fromisoformat(announcement_date).isoformat()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Ngày thông báo không hợp lệ") from exc
    with get_db() as conn:
        cursor = conn.execute("DELETE FROM announcements WHERE announcement_date = ?", (announcement_date,))
        if not cursor.rowcount:
            raise HTTPException(status_code=404, detail="Không tìm thấy thông báo")
        write_audit(conn, current_user["id"], "DELETE_ANNOUNCEMENT", "announcement", announcement_date, "")
    return {"message": "Đã xóa thông báo"}


@router.get("/employees")
def list_employees(
    q: str | None = Query(default=None),
    current_user: dict = Depends(require_roles("admin", "leader")),
):
    conditions: list[str] = ["u.is_active = 1"]
    params: list = []
    if current_user["role"] == "leader" and current_user.get("team_id"):
        conditions.append("u.team_id = ?")
        params.append(current_user["team_id"])
    if q and q.strip():
        like = f"%{q.strip()}%"
        conditions.append("(u.full_name LIKE ? OR u.employee_code LIKE ? OR u.phone LIKE ? OR u.username LIKE ?)")
        params.extend([like, like, like, like])
    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT u.id, u.username, u.full_name, u.employee_code, u.phone, u.role,
                   u.team_id, t.name AS team_name, u.shift_id, s.name AS shift_name,
                   u.annual_leave_balance, u.device_id, u.consent_accepted, u.is_active
            FROM users u
            LEFT JOIN teams t ON u.team_id = t.id
            LEFT JOIN shifts s ON u.shift_id = s.id
            {where_sql}
            ORDER BY u.role, u.employee_code
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/employees/{user_id}/reset-password")
def reset_employee_password(
    user_id: int,
    payload: ResetPasswordPayload,
    current_user: dict = Depends(require_roles("admin")),
):
    with get_db() as conn:
        existing = conn.execute("SELECT id, full_name, employee_code FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên")
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(payload.new_password), user_id),
        )
        write_audit(
            conn,
            current_user["id"],
            "ADMIN_RESET_PASSWORD",
            "user",
            user_id,
            f"Admin đặt lại mật khẩu cho {existing['employee_code']} ({existing['full_name']})",
        )
    return {"message": f"Đã đặt lại mật khẩu cho {existing['full_name']}"}


@router.post("/employees")
def create_employee(
    payload: EmployeeCreatePayload,
    current_user: dict = Depends(require_roles("admin")),
):
    username = payload.username.strip()
    full_name = payload.full_name.strip()
    employee_code = payload.employee_code.strip().upper()
    phone = "".join(ch for ch in payload.phone.strip() if ch.isdigit() or ch == "+")
    if len(username) < 2 or len(full_name) < 2 or len(employee_code) < 2:
        raise HTTPException(status_code=422, detail="Vui lòng nhập đầy đủ Tên đăng nhập, Họ tên và Mã nhân viên")
    if len(phone) < 9:
        raise HTTPException(status_code=422, detail="Số điện thoại không hợp lệ (tối thiểu 9 chữ số)")
    if len(payload.password.strip()) < 4:
        raise HTTPException(status_code=422, detail="Mật khẩu phải có ít nhất 4 ký tự")

    with get_db() as conn:
        if not conn.execute("SELECT 1 FROM teams WHERE id = ?", (payload.team_id,)).fetchone():
            raise HTTPException(status_code=400, detail="Tổ / Nhóm không tồn tại")
        if not conn.execute("SELECT 1 FROM shifts WHERE id = ?", (payload.shift_id,)).fetchone():
            raise HTTPException(status_code=400, detail="Ca làm việc không tồn tại")
        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, password_hash, full_name, employee_code, phone,
                    role, team_id, shift_id, annual_leave_balance, consent_accepted
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    username,
                    hash_password(payload.password),
                    full_name,
                    employee_code,
                    phone,
                    payload.role,
                    payload.team_id,
                    payload.shift_id,
                    payload.annual_leave_balance,
                ),
            )
            uid = cur.lastrowid
            write_audit(conn, current_user["id"], "CREATE_EMPLOYEE", "user", uid, f"Mã={employee_code}")
            row = conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Không thể tạo nhân viên: {exc}") from exc
    d = dict(row)
    d.pop("password_hash", None)
    return d


@router.put("/employees/{user_id}")
def update_employee(
    user_id: int,
    payload: EmployeeUpdatePayload,
    current_user: dict = Depends(require_roles("admin")),
):
    with get_db() as conn:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên")
        fields = {
            "full_name": payload.full_name if payload.full_name is not None else existing["full_name"],
            "phone": payload.phone if payload.phone is not None else existing["phone"],
            "role": payload.role if payload.role is not None else existing["role"],
            "team_id": payload.team_id if payload.team_id is not None else existing["team_id"],
            "shift_id": payload.shift_id if payload.shift_id is not None else existing["shift_id"],
            "annual_leave_balance": (
                payload.annual_leave_balance
                if payload.annual_leave_balance is not None
                else existing["annual_leave_balance"]
            ),
            "is_active": payload.is_active if payload.is_active is not None else existing["is_active"],
            "device_id": None if payload.reset_device else existing["device_id"],
        }
        conn.execute(
            """
            UPDATE users
            SET full_name = ?, phone = ?, role = ?, team_id = ?, shift_id = ?,
                annual_leave_balance = ?, is_active = ?, device_id = ?
            WHERE id = ?
            """,
            (
                fields["full_name"], fields["phone"], fields["role"], fields["team_id"],
                fields["shift_id"], fields["annual_leave_balance"], fields["is_active"],
                fields["device_id"], user_id,
            ),
        )
        write_audit(conn, current_user["id"], "UPDATE_EMPLOYEE", "user", user_id, f"ResetDevice={payload.reset_device}")
    return {"message": "Đã cập nhật thông tin nhân viên"}


@router.delete("/employees/{user_id}")
def delete_employee(
    user_id: int,
    current_user: dict = Depends(require_roles("admin")),
):
    if user_id == current_user["id"]:
        raise HTTPException(status_code=400, detail="Bạn không thể xóa tài khoản đang đăng nhập")
    with get_db() as conn:
        employee = conn.execute(
            "SELECT id, full_name, employee_code, role FROM users WHERE id = ? AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not employee:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên đang hoạt động")
        if employee["role"] == "admin":
            raise HTTPException(status_code=403, detail="Không thể xóa tài khoản admin")
        conn.execute(
            "UPDATE users SET is_active = 0, device_id = NULL, pending_device_id = NULL WHERE id = ?",
            (user_id,),
        )
        write_audit(
            conn,
            current_user["id"],
            "DEACTIVATE_EMPLOYEE",
            "user",
            user_id,
            f"Ngừng hoạt động {employee['employee_code']} ({employee['full_name']}); dữ liệu lịch sử được giữ lại",
        )
    return {"message": f"Đã xóa nhân viên {employee['full_name']} khỏi danh sách hoạt động"}


@router.get("/teams")
def list_teams(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT t.*, u.full_name AS leader_name
            FROM teams t
            LEFT JOIN users u ON t.leader_id = u.id
            ORDER BY t.id
            """
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/teams")
def create_team(payload: TeamPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO teams (name, description, leader_id) VALUES (?, ?, ?)",
            (payload.name, payload.description, payload.leader_id),
        )
        write_audit(conn, current_user["id"], "CREATE_TEAM", "team", cur.lastrowid, payload.name)
    return {"id": cur.lastrowid, "name": payload.name}


@router.put("/teams/{team_id}")
def update_team(team_id: int, payload: TeamPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        cur = conn.execute(
            "UPDATE teams SET name = ?, description = ?, leader_id = ? WHERE id = ?",
            (payload.name, payload.description, payload.leader_id, team_id),
        )
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Không tìm thấy tổ/nhóm")
        write_audit(conn, current_user["id"], "UPDATE_TEAM", "team", team_id, payload.name)
    return {"message": "Đã cập nhật tổ/nhóm"}


@router.get("/shifts")
def list_shifts(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM shifts ORDER BY id").fetchall()
    return [dict(r) for r in rows]


@router.post("/shifts")
def create_shift(payload: ShiftPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO shifts (name, start_time, end_time, break_minutes, is_overnight, min_staff, description)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name, payload.start_time, payload.end_time,
                payload.break_minutes, payload.is_overnight, payload.min_staff, payload.description,
            ),
        )
        write_audit(conn, current_user["id"], "CREATE_SHIFT", "shift", cur.lastrowid, payload.name)
    return {"id": cur.lastrowid, "name": payload.name}


@router.put("/shifts/{shift_id}")
def update_shift(shift_id: int, payload: ShiftPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        cur = conn.execute(
            """
            UPDATE shifts
            SET name = ?, start_time = ?, end_time = ?, break_minutes = ?, is_overnight = ?, min_staff = ?, description = ?
            WHERE id = ?
            """,
            (
                payload.name, payload.start_time, payload.end_time,
                payload.break_minutes, payload.is_overnight, payload.min_staff, payload.description, shift_id,
            ),
        )
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Không tìm thấy ca làm")
        write_audit(conn, current_user["id"], "UPDATE_SHIFT", "shift", shift_id, payload.name)
    return {"message": "Đã cập nhật ca làm việc"}


@router.put("/shifts/{shift_id}/staffing")
def update_shift_staffing(shift_id: int, payload: ShiftStaffingPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        cur = conn.execute("UPDATE shifts SET min_staff = ? WHERE id = ?", (payload.min_staff, shift_id))
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Không tìm thấy ca làm")
        write_audit(conn, current_user["id"], "UPDATE_SHIFT_STAFFING", "shift", shift_id, f"Số người tối thiểu={payload.min_staff}")
    return {"message": "Đã cập nhật số người tối thiểu cho ca"}


@router.get("/locations")
def list_locations(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, name, address, latitude, longitude, radius_meters FROM locations ORDER BY id"
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("/locations")
def create_location(payload: LocationPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO locations (name, address, latitude, longitude, radius_meters, qr_secret)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name, payload.address, payload.latitude,
                payload.longitude, payload.radius_meters, secrets.token_hex(16),
            ),
        )
        write_audit(conn, current_user["id"], "CREATE_LOCATION", "location", cur.lastrowid, payload.name)
    return {"id": cur.lastrowid, "name": payload.name}


@router.put("/locations/{location_id}")
def update_location(location_id: int, payload: LocationPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        cur = conn.execute(
            """
            UPDATE locations
            SET name = ?, address = ?, latitude = ?, longitude = ?, radius_meters = ?
            WHERE id = ?
            """,
            (payload.name, payload.address, payload.latitude, payload.longitude, payload.radius_meters, location_id),
        )
        if not cur.rowcount:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm")
        write_audit(conn, current_user["id"], "UPDATE_LOCATION", "location", location_id, payload.name)
    return {"message": "Đã cập nhật địa điểm chấm công"}


@router.get("/holidays")
def list_holidays(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM holidays ORDER BY holiday_date").fetchall()
    return [dict(r) for r in rows]


@router.post("/holidays")
def create_holiday(payload: HolidayPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO holidays (holiday_date, name, multiplier) VALUES (?, ?, ?)",
            (payload.holiday_date, payload.name, payload.multiplier),
        )
        write_audit(conn, current_user["id"], "CREATE_HOLIDAY", "holiday", cur.lastrowid, f"{payload.holiday_date} - {payload.name}")
    return {"id": cur.lastrowid}


@router.delete("/holidays/{holiday_id}")
def delete_holiday(holiday_id: int, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        conn.execute("DELETE FROM holidays WHERE id = ?", (holiday_id,))
        write_audit(conn, current_user["id"], "DELETE_HOLIDAY", "holiday", holiday_id, "")
    return {"message": "Đã xóa ngày lễ"}


@router.get("/rules")
def get_rules(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM rules WHERE id = 1").fetchone()
    return dict(row)


@router.put("/rules")
def update_rules(payload: RulesUpdatePayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        conn.execute(
            """
            UPDATE rules
            SET late_grace_minutes = ?, early_leave_grace_minutes = ?, rounding_minutes = ?,
                ot_weekday_multiplier = ?, ot_weekend_multiplier = ?, ot_holiday_multiplier = ?,
                require_gps = ?, require_qr = ?, require_device_binding = ?,
                payroll_close_day = ?, payroll_pay_day = ?
            WHERE id = 1
            """,
            (
                payload.late_grace_minutes, payload.early_leave_grace_minutes, payload.rounding_minutes,
                payload.ot_weekday_multiplier, payload.ot_weekend_multiplier, payload.ot_holiday_multiplier,
                payload.require_gps, payload.require_qr, payload.require_device_binding,
                payload.payroll_close_day, payload.payroll_pay_day,
            ),
        )
        write_audit(conn, current_user["id"], "UPDATE_RULES", "rules", 1, "Cập nhật quy tắc chấm công & tăng ca")
    return {"message": "Đã lưu cấu hình quy tắc"}


def _build_monthly_summary(conn, month: str):
    employees = conn.execute(
        """
        SELECT u.id, u.employee_code, u.full_name, u.role, t.name AS team_name, u.annual_leave_balance
        FROM users u
        LEFT JOIN teams t ON u.team_id = t.id
        WHERE u.is_active = 1 AND u.role IN ('worker', 'leader')
        ORDER BY u.employee_code
        """
    ).fetchall()
    lock_row = conn.execute(
        "SELECT * FROM monthly_locks WHERE year_month = ?", (month,)
    ).fetchone()

    summary_rows = []
    for emp in employees:
        logs = conn.execute(
            """
            SELECT * FROM attendance_logs
            WHERE user_id = ? AND substr(work_date, 1, 7) = ?
            """,
            (emp["id"], month),
        ).fetchall()
        present_days = sum(1 for l in logs if l["status"] in ("present", "late", "early_leave"))
        late_days = sum(1 for l in logs if l["late_minutes"] > 0)
        total_late_minutes = sum(l["late_minutes"] for l in logs)
        leave_days = sum(1 for l in logs if l["status"] == "on_leave")
        total_worked_hours = round(sum(l["worked_hours"] for l in logs), 2)
        total_ot_hours = round(sum(l["overtime_hours"] for l in logs), 2)
        confirmed_days = sum(1 for l in logs if l["is_leader_confirmed"])
        summary_rows.append(
            {
                "user_id": emp["id"],
                "employee_code": emp["employee_code"],
                "full_name": emp["full_name"],
                "role": emp["role"],
                "team_name": emp["team_name"] or "-",
                "present_days": present_days,
                "late_days": late_days,
                "total_late_minutes": total_late_minutes,
                "leave_days": leave_days,
                "total_worked_hours": total_worked_hours,
                "total_ot_hours": total_ot_hours,
                "confirmed_days": confirmed_days,
                "annual_leave_balance": emp["annual_leave_balance"],
            }
        )
    return {
        "month": month,
        "is_locked": bool(lock_row and lock_row["is_locked"]),
        "locked_at": lock_row["locked_at"] if lock_row else None,
        "rows": summary_rows,
    }


@router.get("/timesheet")
def admin_timesheet(
    month: str = Query(default_factory=lambda: vietnam_today().strftime("%Y-%m")),
    current_user: dict = Depends(require_roles("admin")),
):
    with get_db() as conn:
        return _build_monthly_summary(conn, month)


@router.post("/lock-month")
def lock_month(payload: MonthLockPayload, current_user: dict = Depends(require_roles("admin"))):
    now_iso = vietnam_now().replace(microsecond=0).isoformat()
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO monthly_locks (year_month, locked_by_id, locked_at, is_locked)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(year_month) DO UPDATE SET
                locked_by_id = excluded.locked_by_id,
                locked_at = excluded.locked_at,
                is_locked = 1
            """,
            (payload.year_month, current_user["id"], now_iso),
        )
        conn.execute(
            "UPDATE attendance_logs SET is_locked = 1 WHERE substr(work_date, 1, 7) = ?",
            (payload.year_month,),
        )
        write_audit(conn, current_user["id"], "LOCK_MONTH", "monthly_lock", payload.year_month, "Khóa bảng công tháng")
    return {"message": f"Đã khóa bảng công tháng {payload.year_month}"}


@router.post("/unlock-month")
def unlock_month(payload: MonthLockPayload, current_user: dict = Depends(require_roles("admin"))):
    with get_db() as conn:
        period = conn.execute(
            "SELECT status FROM payroll_periods WHERE year_month = ?",
            (payload.year_month,),
        ).fetchone()
        if period and period["status"] == "closed":
            raise HTTPException(
                status_code=400,
                detail=f"Kỳ lương tháng {payload.year_month} đang chốt; vui lòng mở lại kỳ lương trước khi mở khóa bảng công",
            )
        conn.execute("UPDATE monthly_locks SET is_locked = 0 WHERE year_month = ?", (payload.year_month,))
        conn.execute(
            "UPDATE attendance_logs SET is_locked = 0 WHERE substr(work_date, 1, 7) = ?",
            (payload.year_month,),
        )
        write_audit(conn, current_user["id"], "UNLOCK_MONTH", "monthly_lock", payload.year_month, "Mở khóa bảng công tháng")
    return {"message": f"Đã mở khóa bảng công tháng {payload.year_month}"}


@router.get("/export-excel")
def export_excel(
    month: str = Query(default_factory=lambda: vietnam_today().strftime("%Y-%m")),
    current_user: dict = Depends(require_roles("admin")),
):
    with get_db() as conn:
        data = _build_monthly_summary(conn, month)
        write_audit(conn, current_user["id"], "EXPORT_EXCEL", "timesheet", month, "Xuất bảng công Excel")

    wb = Workbook()
    ws = wb.active
    ws.title = f"BangCong_{month}"

    ws.merge_cells("A1:J1")
    ws["A1"] = f"BẢNG CHẤM CÔNG TỔNG HỢP THÁNG {month}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A1"].alignment = Alignment(horizontal="center")

    headers = [
        "Mã NV", "Họ và tên", "Tổ / Nhóm", "Số ngày công",
        "Số lần đi trễ", "Tổng phút trễ", "Số ngày nghỉ phép",
        "Tổng giờ làm", "Giờ tăng ca (OT)", "Phép năm còn lại",
    ]
    ws.append(headers)
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=2, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r in data["rows"]:
        ws.append([
            r["employee_code"],
            r["full_name"],
            r["team_name"],
            r["present_days"],
            r["late_days"],
            r["total_late_minutes"],
            r["leave_days"],
            r["total_worked_hours"],
            r["total_ot_hours"],
            r["annual_leave_balance"],
        ])

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col[1:])
        ws.column_dimensions[col[1].column_letter].width = max(14, max_len + 4)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"bang_cong_{month}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: dict = Depends(require_roles("admin")),
):
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT a.*, u.full_name AS actor_name, u.employee_code AS actor_code
            FROM audit_logs a
            LEFT JOIN users u ON a.actor_id = u.id
            ORDER BY a.id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
    return [dict(r) for r in rows]


@router.get("/on-shift-dashboard")
def on_shift_dashboard(
    work_date: str | None = None,
    current_user: dict = Depends(require_roles("admin")),
):
    target_date = work_date or vietnam_today().isoformat()
    with get_db() as conn:
        shifts = [dict(r) for r in conn.execute("SELECT * FROM shifts ORDER BY id").fetchall()]
        shift_map = {s["id"]: s for s in shifts}

        employees = conn.execute(
            """
            SELECT u.id, u.employee_code, u.full_name, u.role, u.team_id, t.name AS team_name, u.shift_id
            FROM users u
            LEFT JOIN teams t ON u.team_id = t.id
            WHERE u.is_active = 1 AND u.role IN ('worker', 'leader')
            ORDER BY u.employee_code
            """
        ).fetchall()

        assignments = {
            r["user_id"]: r["shift_id"]
            for r in conn.execute(
                "SELECT user_id, shift_id FROM shift_assignments WHERE work_date = ?",
                (target_date,),
            ).fetchall()
        }

        logs = {
            r["user_id"]: dict(r)
            for r in conn.execute(
                """
                SELECT al.*, l.name AS location_name
                FROM attendance_logs al
                LEFT JOIN locations l ON al.location_id = l.id
                WHERE al.work_date = ?
                """,
                (target_date,),
            ).fetchall()
        }

    by_shift = {
        s["id"]: {
            "shift_id": s["id"],
            "shift_name": s["name"],
            "start_time": s["start_time"],
            "end_time": s["end_time"],
            "on_shift_count": 0,
            "total_assigned": 0,
        }
        for s in shifts
    }

    summary = {
        "total_employees": len(employees),
        "on_shift_count": 0,
        "completed_count": 0,
        "on_leave_count": 0,
        "not_checked_in_count": 0,
        "late_count": 0,
    }

    rows = []
    for emp in employees:
        sid = assignments.get(emp["id"]) or emp["shift_id"] or (shifts[0]["id"] if shifts else None)
        shift = shift_map.get(sid) if sid else None
        log = logs.get(emp["id"])

        if sid and sid in by_shift:
            by_shift[sid]["total_assigned"] += 1

        if log and log["status"] == "on_leave":
            shift_state = "on_leave"
            summary["on_leave_count"] += 1
        elif log and log["check_in_at"] and not log["check_out_at"]:
            shift_state = "on_shift"
            summary["on_shift_count"] += 1
            if sid and sid in by_shift:
                by_shift[sid]["on_shift_count"] += 1
        elif log and log["check_in_at"] and log["check_out_at"]:
            shift_state = "completed"
            summary["completed_count"] += 1
        else:
            shift_state = "not_checked_in"
            summary["not_checked_in_count"] += 1

        if log and log["late_minutes"] > 0:
            summary["late_count"] += 1

        rows.append(
            {
                "user_id": emp["id"],
                "employee_code": emp["employee_code"],
                "full_name": emp["full_name"],
                "role": emp["role"],
                "team_name": emp["team_name"] or "-",
                "shift_id": sid,
                "shift_name": shift["name"] if shift else "-",
                "shift_time": f"{shift['start_time']} - {shift['end_time']}" if shift else "-",
                "check_in_at": log["check_in_at"] if log else None,
                "check_out_at": log["check_out_at"] if log else None,
                "check_in_method": log["check_in_method"] if log else None,
                "location_name": log["location_name"] if log else None,
                "late_minutes": log["late_minutes"] if log else 0,
                "shift_state": shift_state,
            }
        )

    return {
        "work_date": target_date,
        "summary": summary,
        "by_shift": list(by_shift.values()),
        "employees": rows,
    }
