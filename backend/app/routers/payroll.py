from __future__ import annotations

import calendar
import io
import re
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from ..auth import require_roles
from ..database import get_db
from .notifications import notify_user
from ..schemas import PayslipConfirmPayload, PayslipResolvePayload, PayrollReopenPayload, PayrollUpdatePayload
from ..utils import vietnam_now, write_audit

router = APIRouter(prefix="/api/payroll", tags=["payroll"])
STANDARD_WORK_DAYS = 26
STANDARD_HOURS_PER_DAY = 8


def _validate_month(month: str) -> str:
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        raise HTTPException(status_code=400, detail="Tháng không hợp lệ (định dạng YYYY-MM)")
    return month


def _next_month(month: str) -> tuple[int, int]:
    year, mon = map(int, month.split("-"))
    if mon == 12:
        return year + 1, 1
    return year, mon + 1


def _prev_month(d: date) -> str:
    if d.month == 1:
        return f"{d.year - 1}-12"
    return f"{d.year}-{d.month - 1:02d}"


def compute_payroll_schedule(conn, month: str) -> dict:
    row = conn.execute("SELECT payroll_close_day, payroll_pay_day FROM rules WHERE id = 1").fetchone()
    close_day = int(row["payroll_close_day"]) if row and row["payroll_close_day"] else 1
    pay_day = int(row["payroll_pay_day"]) if row and row["payroll_pay_day"] else 5
    next_year, next_mon = _next_month(month)
    max_day = calendar.monthrange(next_year, next_mon)[1]
    close_date = date(next_year, next_mon, min(close_day, max_day)).isoformat()
    pay_date = date(next_year, next_mon, min(pay_day, max_day)).isoformat()
    return {
        "close_day": close_day,
        "pay_day": pay_day,
        "close_date": close_date,
        "pay_date": pay_date,
    }


def _payroll_rows(conn, month: str, current_user: dict, employee_id: int | None = None):
    scope = ""
    params: list = []
    if current_user["role"] == "leader":
        scope = " AND u.team_id = ?"
        params.append(current_user.get("team_id"))
    if employee_id is not None:
        scope += " AND u.id = ?"
        params.append(employee_id)

    rows = conn.execute(
        f"""
        WITH RECURSIVE attendance AS (
            SELECT user_id,
                   COUNT(CASE WHEN check_in_at IS NOT NULL AND status IN ('present', 'late', 'early_leave') THEN 1 END) AS work_days,
                   COALESCE(SUM(CASE WHEN check_in_at IS NOT NULL AND status IN ('present', 'late', 'early_leave') THEN worked_hours ELSE 0 END), 0) AS worked_hours,
                   COALESCE(SUM(CASE WHEN check_in_at IS NOT NULL AND status IN ('present', 'late', 'early_leave') THEN
                       max(0, worked_hours - overtime_hours) + overtime_hours * CASE
                           WHEN EXISTS (SELECT 1 FROM holidays h WHERE h.holiday_date = attendance_logs.work_date)
                               THEN (SELECT h.multiplier FROM holidays h WHERE h.holiday_date = attendance_logs.work_date)
                           WHEN strftime('%w', attendance_logs.work_date) IN ('0', '6')
                               THEN (SELECT ot_weekend_multiplier FROM rules WHERE id = 1)
                           ELSE (SELECT ot_weekday_multiplier FROM rules WHERE id = 1)
                       END ELSE 0 END), 0) AS weighted_work_hours,
                   COALESCE(SUM(CASE WHEN check_in_at IS NOT NULL AND status IN ('present', 'late', 'early_leave')
                       AND EXISTS (SELECT 1 FROM holidays h WHERE h.holiday_date = attendance_logs.work_date)
                       THEN max(0, worked_hours - overtime_hours) * ((SELECT h.multiplier FROM holidays h WHERE h.holiday_date = attendance_logs.work_date) - 1)
                       ELSE 0 END), 0) AS holiday_premium_hours,
                   COUNT(CASE WHEN status = 'absent' THEN 1 END) AS absence_days
            FROM attendance_logs
            WHERE substr(work_date, 1, 7) = ?
            GROUP BY user_id
        ), leave_dates(user_id, leave_date, end_date, hours) AS (
            SELECT user_id, target_date, COALESCE(end_date, target_date), COALESCE(hours, 0)
            FROM requests WHERE request_type = 'leave' AND status = 'approved'
            UNION ALL
            SELECT user_id, date(leave_date, '+1 day'), end_date, hours
            FROM leave_dates WHERE leave_date < end_date
        ), approved_leave AS (
            SELECT user_id,
                   COALESCE(SUM(CASE WHEN hours > 0 THEN hours ELSE 8 END), 0) AS paid_leave_hours,
                   COALESCE(SUM(CASE WHEN hours > 0 THEN hours ELSE 8 END), 0) / 8.0 AS paid_leave_days
            FROM leave_dates WHERE substr(leave_date, 1, 7) = ?
            GROUP BY user_id
        ), scheduled_absence AS (
            SELECT sa.user_id, COUNT(*) AS absence_days
            FROM shift_assignments sa
            WHERE substr(sa.work_date, 1, 7) = ? AND sa.work_date < ?
              AND NOT EXISTS (
                  SELECT 1 FROM holidays h WHERE h.holiday_date = sa.work_date
              )
              AND NOT EXISTS (
                  SELECT 1 FROM attendance_logs al
                  WHERE al.user_id = sa.user_id AND al.work_date = sa.work_date
              )
            GROUP BY sa.user_id
        )
        SELECT u.id AS user_id, u.employee_code, u.full_name, u.role, t.name AS team_name,
               COALESCE(a.work_days, 0) AS work_days,
               COALESCE(a.worked_hours, 0) AS worked_hours,
               COALESCE(a.weighted_work_hours, 0) AS weighted_work_hours,
               COALESCE(a.holiday_premium_hours, 0) AS holiday_premium_hours,
               COALESCE(p.monthly_salary, 0) / ({STANDARD_WORK_DAYS} * {STANDARD_HOURS_PER_DAY})
                    * (COALESCE(a.weighted_work_hours, 0) - COALESCE(a.worked_hours, 0) + COALESCE(a.holiday_premium_hours, 0)) AS premium_pay,
               COALESCE(l.paid_leave_hours, 0) AS paid_leave_hours,
               COALESCE(l.paid_leave_days, 0) AS paid_leave_days,
               COALESCE(a.absence_days, 0) + COALESCE(sa.absence_days, 0) AS absence_days,
               COALESCE(p.monthly_salary, 0) AS monthly_salary,
               COALESCE(p.allowance, 0) AS allowance,
               COALESCE(p.deduction, 0) AS deduction,
               COALESCE(p.note, '') AS note,
               COALESCE(p.updated_at, '') AS updated_at,
               COALESCE(pc.status, '') AS confirmation_status,
               COALESCE(pc.note, '') AS confirmation_note,
               COALESCE(pc.resolution_note, '') AS confirmation_resolution_note,
               COALESCE(pc.updated_at, '') AS confirmation_updated_at,
               COALESCE(pc.resolved_at, '') AS confirmation_resolved_at,
               MAX(0, COALESCE(p.monthly_salary, 0) / ({STANDARD_WORK_DAYS} * {STANDARD_HOURS_PER_DAY})
                    * (COALESCE(a.weighted_work_hours, 0) + COALESCE(a.holiday_premium_hours, 0) + COALESCE(l.paid_leave_hours, 0))
                    + COALESCE(p.allowance, 0) - COALESCE(p.deduction, 0)) AS total_salary,
               {STANDARD_WORK_DAYS} AS standard_work_days, {STANDARD_HOURS_PER_DAY} AS standard_hours_per_day
        FROM users u
        LEFT JOIN teams t ON t.id = u.team_id
        LEFT JOIN attendance a ON a.user_id = u.id
        LEFT JOIN approved_leave l ON l.user_id = u.id
        LEFT JOIN scheduled_absence sa ON sa.user_id = u.id
        LEFT JOIN payroll_records p ON p.user_id = u.id AND p.year_month = ?
        LEFT JOIN payslip_confirmations pc ON pc.user_id = u.id AND pc.year_month = ?
        WHERE u.role IN ('worker', 'leader') AND u.is_active = 1 {scope}
        ORDER BY u.employee_code
        """,
        [month, month, month, vietnam_now().date().isoformat(), month, month, *params],
    ).fetchall()
    return [dict(row) for row in rows]


@router.get("")
def get_payroll(
    month: str = Query(default_factory=lambda: vietnam_now().strftime("%Y-%m")),
    current_user: dict = Depends(require_roles("admin")),
):
    month = _validate_month(month)
    with get_db() as conn:
        rows = _payroll_rows(conn, month, current_user)
        period = conn.execute("SELECT * FROM payroll_periods WHERE year_month = ?", (month,)).fetchone()
        reviews = conn.execute(
            """SELECT r.team_id, t.name AS team_name, u.full_name AS reviewer_name, r.reviewed_at
               FROM payroll_team_reviews r LEFT JOIN teams t ON t.id = r.team_id
               LEFT JOIN users u ON u.id = r.reviewed_by_id WHERE r.year_month = ?""",
            (month,),
        ).fetchall()
        schedule = compute_payroll_schedule(conn, month)
    return {
        "month": month,
        "rows": rows,
        "period": dict(period) if period else {"year_month": month, "status": "draft"},
        "team_reviews": [dict(r) for r in reviews],
        "schedule": schedule,
    }


@router.get("/review-status")
def get_team_payroll_review_status(
    month: str = Query(default_factory=lambda: vietnam_now().strftime("%Y-%m")),
    current_user: dict = Depends(require_roles("leader")),
):
    month = _validate_month(month)
    team_id = current_user.get("team_id")
    if not team_id:
        raise HTTPException(status_code=400, detail="Tài khoản leader chưa được gán nhóm")
    with get_db() as conn:
        period = conn.execute("SELECT status FROM payroll_periods WHERE year_month = ?", (month,)).fetchone()
        reviewed = conn.execute(
            "SELECT 1 FROM payroll_team_reviews WHERE year_month = ? AND team_id = ?", (month, team_id)
        ).fetchone()
        employee_count = conn.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'worker' AND is_active = 1 AND team_id = ?", (team_id,)
        ).fetchone()[0]
        schedule = compute_payroll_schedule(conn, month)
    return {
        "month": month,
        "status": period["status"] if period else "draft",
        "reviewed": bool(reviewed),
        "employee_count": employee_count,
        "schedule": schedule,
    }


@router.post("/review-team")
def review_team_payroll(
    month: str = Query(...),
    current_user: dict = Depends(require_roles("leader")),
):
    month = _validate_month(month)
    team_id = current_user.get("team_id")
    if not team_id:
        raise HTTPException(status_code=400, detail="Tài khoản leader chưa được gán nhóm")
    with get_db() as conn:
        period = conn.execute("SELECT status FROM payroll_periods WHERE year_month = ?", (month,)).fetchone()
        if period and period["status"] == "closed":
            raise HTTPException(status_code=400, detail="Kỳ lương đã chốt")
        conn.execute(
            """INSERT INTO payroll_team_reviews (year_month, team_id, reviewed_by_id, reviewed_at)
               VALUES (?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(year_month, team_id) DO UPDATE SET
                   reviewed_by_id = excluded.reviewed_by_id, reviewed_at = CURRENT_TIMESTAMP""",
            (month, team_id, current_user["id"]),
        )
        pending_teams = conn.execute(
            """SELECT t.id FROM teams t
               WHERE EXISTS (SELECT 1 FROM users u WHERE u.team_id = t.id AND u.role IN ('worker', 'leader') AND u.is_active = 1)
                 AND NOT EXISTS (SELECT 1 FROM payroll_team_reviews r WHERE r.team_id = t.id AND r.year_month = ?)""",
            (month,),
        ).fetchall()
        status = "pending_admin" if not pending_teams else "draft"
        conn.execute(
            """INSERT INTO payroll_periods (year_month, status, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(year_month) DO UPDATE SET status = excluded.status, updated_at = CURRENT_TIMESTAMP""",
            (month, status),
        )
        write_audit(conn, current_user["id"], "REVIEW_PAYROLL_TEAM", "payroll_period", month, f"Team={team_id}")
    return {"message": "Đã xác nhận chấm công nhóm", "status": status, "pending_teams": len(pending_teams)}


@router.post("/close")
def close_payroll_period(
    month: str = Query(...),
    current_user: dict = Depends(require_roles("admin")),
):
    month = _validate_month(month)
    with get_db() as conn:
        period = conn.execute("SELECT status FROM payroll_periods WHERE year_month = ?", (month,)).fetchone()
        if not period or period["status"] != "pending_admin":
            raise HTTPException(status_code=400, detail="Cần tổ trưởng các nhóm xác nhận chấm công trước khi admin lập và chốt lương")
        missing = conn.execute(
            """SELECT COUNT(*) FROM teams t
               WHERE EXISTS (SELECT 1 FROM users u WHERE u.team_id = t.id AND u.role IN ('worker', 'leader') AND u.is_active = 1)
                 AND NOT EXISTS (SELECT 1 FROM payroll_team_reviews r WHERE r.team_id = t.id AND r.year_month = ?)""",
            (month,),
        ).fetchone()[0]
        if missing:
            raise HTTPException(status_code=400, detail="Vẫn còn nhóm chưa xác nhận chấm công")
        now_iso = vietnam_now().replace(microsecond=0).isoformat()
        conn.execute(
            "UPDATE payroll_periods SET status = 'closed', closed_by_id = ?, closed_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP WHERE year_month = ?",
            (current_user["id"], month),
        )
        conn.execute(
            """
            INSERT INTO monthly_locks (year_month, locked_by_id, locked_at, is_locked)
            VALUES (?, ?, ?, 1)
            ON CONFLICT(year_month) DO UPDATE SET
                locked_by_id = excluded.locked_by_id,
                locked_at = excluded.locked_at,
                is_locked = 1
            """,
            (month, current_user["id"], now_iso),
        )
        conn.execute(
            "UPDATE attendance_logs SET is_locked = 1 WHERE substr(work_date, 1, 7) = ?",
            (month,),
        )
        write_audit(conn, current_user["id"], "CLOSE_PAYROLL_PERIOD", "payroll_period", month, "Admin chốt kỳ lương và khóa bảng công tháng")
    return {"message": f"Đã chốt kỳ lương {month} và khóa bảng công"}


@router.post("/reopen")
def reopen_payroll_period(
    payload: PayrollReopenPayload,
    month: str = Query(...),
    current_user: dict = Depends(require_roles("admin")),
):
    month = _validate_month(month)
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise HTTPException(status_code=400, detail="Vui lòng nhập lý do mở lại kỳ lương")
    with get_db() as conn:
        period = conn.execute("SELECT status FROM payroll_periods WHERE year_month = ?", (month,)).fetchone()
        if not period or period["status"] != "closed":
            raise HTTPException(status_code=400, detail="Kỳ lương chưa được chốt")
        conn.execute("DELETE FROM payroll_team_reviews WHERE year_month = ?", (month,))
        conn.execute(
            "UPDATE payroll_periods SET status = 'draft', closed_by_id = NULL, closed_at = NULL, updated_at = CURRENT_TIMESTAMP WHERE year_month = ?",
            (month,),
        )
        write_audit(conn, current_user["id"], "REOPEN_PAYROLL_PERIOD", "payroll_period", month, f"Lý do: {reason}")
    return {"message": "Đã mở lại kỳ lương. Các nhóm cần xác nhận lại chấm công trước khi chốt."}


@router.get("/me")
def get_my_payslip(
    month: str = Query(default_factory=lambda: vietnam_now().strftime("%Y-%m")),
    current_user: dict = Depends(require_roles("worker", "leader")),
):
    month = _validate_month(month)
    with get_db() as conn:
        rows = _payroll_rows(conn, month, current_user, current_user["id"])
        period = conn.execute("SELECT status, closed_at FROM payroll_periods WHERE year_month = ?", (month,)).fetchone()
        schedule = compute_payroll_schedule(conn, month)
    return {
        "month": month,
        "period_status": period["status"] if period else "draft",
        "closed_at": period["closed_at"] if period else None,
        "schedule": schedule,
        "payslip": rows[0] if rows else None,
    }


@router.post("/me/confirm")
async def confirm_my_payslip(
    payload: PayslipConfirmPayload,
    month: str = Query(...),
    current_user: dict = Depends(require_roles("worker", "leader")),
):
    month = _validate_month(month)
    note = payload.note.strip()
    if payload.status == "disputed" and len(note) < 2:
        raise HTTPException(status_code=400, detail="Vui lòng nhập nội dung sai lệch để Admin kiểm tra")

    admin_ids: list[int] = []
    with get_db() as conn:
        period = conn.execute("SELECT status FROM payroll_periods WHERE year_month = ?", (month,)).fetchone()
        if not period or period["status"] != "closed":
            raise HTTPException(status_code=400, detail="Chỉ xác nhận hoặc phản hồi sau khi kỳ lương đã được chốt")
        conn.execute(
            """
            INSERT INTO payslip_confirmations (user_id, year_month, status, note, resolution_note, updated_at)
            VALUES (?, ?, ?, ?, '', CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, year_month) DO UPDATE SET
                status = excluded.status,
                note = excluded.note,
                resolution_note = '',
                resolved_by_id = NULL,
                resolved_at = NULL,
                updated_at = CURRENT_TIMESTAMP
            """,
            (current_user["id"], month, payload.status, note),
        )
        write_audit(
            conn,
            current_user["id"],
            "PAYSLIP_CONFIRM" if payload.status == "confirmed" else "PAYSLIP_DISPUTE",
            "payslip",
            f"{current_user['id']}:{month}",
            note or "Xác nhận đúng phiếu lương",
        )
        if payload.status == "disputed":
            admin_ids = [
                r["id"]
                for r in conn.execute("SELECT id FROM users WHERE role = 'admin' AND is_active = 1").fetchall()
            ]
        rows = _payroll_rows(conn, month, current_user, current_user["id"])

    if payload.status == "disputed":
        for admin_id in admin_ids:
            await notify_user(
                admin_id,
                {
                    "type": "payslip_disputed",
                    "month": month,
                    "user_id": current_user["id"],
                    "message": f"{current_user['full_name']} ({current_user['employee_code']}) phản hồi sai lệch phiếu lương tháng {month}: {note}",
                },
            )
    return {
        "message": "Đã xác nhận đúng phiếu lương" if payload.status == "confirmed" else "Đã gửi phản hồi sai lệch đến Admin",
        "payslip": rows[0] if rows else None,
    }


@router.post("/{user_id}/resolve-dispute")
async def resolve_payslip_dispute(
    user_id: int,
    payload: PayslipResolvePayload,
    month: str = Query(...),
    current_user: dict = Depends(require_roles("admin")),
):
    month = _validate_month(month)
    resolution_note = payload.resolution_note.strip()
    with get_db() as conn:
        existing = conn.execute(
            "SELECT * FROM payslip_confirmations WHERE user_id = ? AND year_month = ?",
            (user_id, month),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Không tìm thấy phản hồi phiếu lương của nhân viên này")
        conn.execute(
            """
            UPDATE payslip_confirmations
            SET status = 'resolved', resolution_note = ?, resolved_by_id = ?, resolved_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
            WHERE user_id = ? AND year_month = ?
            """,
            (resolution_note, current_user["id"], user_id, month),
        )
        write_audit(
            conn,
            current_user["id"],
            "RESOLVE_PAYSLIP_DISPUTE",
            "payslip",
            f"{user_id}:{month}",
            resolution_note,
        )
        rows = _payroll_rows(conn, month, current_user, user_id)

    await notify_user(
        user_id,
        {
            "type": "payslip_resolved",
            "month": month,
            "message": f"Admin đã xử lý phản hồi phiếu lương tháng {month}: {resolution_note}",
        },
    )
    return {"message": "Đã đánh dấu xử lý xong phản hồi", "row": rows[0] if rows else None}


async def evaluate_payroll_schedule_reminders() -> list[dict]:
    today = vietnam_now().date()
    prev_month = _prev_month(today)
    pending_notifications: list[tuple[int, dict]] = []

    with get_db() as conn:
        schedule = compute_payroll_schedule(conn, prev_month)
        today_str = today.isoformat()
        period = conn.execute("SELECT status FROM payroll_periods WHERE year_month = ?", (prev_month,)).fetchone()
        period_status = period["status"] if period else "draft"

        admins = [r["id"] for r in conn.execute("SELECT id FROM users WHERE role = 'admin' AND is_active = 1").fetchall()]

        if today_str == schedule["close_date"] and period_status != "closed":
            pending_teams = conn.execute(
                """SELECT t.id, t.leader_id FROM teams t
                   WHERE EXISTS (SELECT 1 FROM users u WHERE u.team_id = t.id AND u.role IN ('worker', 'leader') AND u.is_active = 1)
                     AND NOT EXISTS (SELECT 1 FROM payroll_team_reviews r WHERE r.team_id = t.id AND r.year_month = ?)""",
                (prev_month,),
            ).fetchall()
            for t in pending_teams:
                if t["leader_id"]:
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO payroll_schedule_reminders (year_month, user_id, reminder_type) VALUES (?, ?, 'payroll_close_due')",
                        (prev_month, t["leader_id"]),
                    )
                    if cur.rowcount:
                        pending_notifications.append((
                            t["leader_id"],
                            {
                                "type": "payroll_close_due",
                                "month": prev_month,
                                "message": f"Hôm nay ({today_str}) là ngày chốt lương tháng {prev_month}. Vui lòng xác nhận chấm công nhóm để Admin lập bảng lương (trả lương ngày {schedule['pay_date']}).",
                            },
                        ))
            for admin_id in admins:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO payroll_schedule_reminders (year_month, user_id, reminder_type) VALUES (?, ?, 'payroll_close_due')",
                    (prev_month, admin_id),
                )
                if cur.rowcount:
                    msg = (
                        f"Hôm nay ({today_str}) là ngày chốt lương tháng {prev_month}. Tất cả nhóm đã xác nhận chấm công, sẵn sàng lập bảng lương!"
                        if not pending_teams
                        else f"Hôm nay ({today_str}) là ngày chốt lương tháng {prev_month}. Còn {len(pending_teams)} nhóm chưa xác nhận chấm công."
                    )
                    pending_notifications.append((
                        admin_id,
                        {
                            "type": "payroll_close_due",
                            "month": prev_month,
                            "message": msg,
                        },
                    ))

        if today_str == schedule["pay_date"]:
            dispute_count = conn.execute(
                "SELECT COUNT(*) FROM payslip_confirmations WHERE year_month = ? AND status = 'disputed'",
                (prev_month,),
            ).fetchone()[0]
            for admin_id in admins:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO payroll_schedule_reminders (year_month, user_id, reminder_type) VALUES (?, ?, 'payroll_payday')",
                    (prev_month, admin_id),
                )
                if cur.rowcount:
                    if period_status != "closed":
                        msg = f"Hôm nay ({today_str}) là ngày trả lương tháng {prev_month}, nhưng kỳ lương vẫn chưa được chốt!"
                    elif dispute_count > 0:
                        msg = f"Hôm nay ({today_str}) là ngày trả lương tháng {prev_month}. Lưu ý còn {dispute_count} phản hồi sai lệch chưa xử lý."
                    else:
                        msg = f"Hôm nay ({today_str}) là ngày trả lương tháng {prev_month}. Kỳ lương đã chốt và không có phản hồi tồn đọng."
                    pending_notifications.append((
                        admin_id,
                        {
                            "type": "payroll_payday",
                            "month": prev_month,
                            "message": msg,
                        },
                    ))

    sent = []
    for uid, payload in pending_notifications:
        await notify_user(uid, payload)
        sent.append(payload)
    return sent


@router.post("/check-schedule")
async def check_payroll_schedule(current_user: dict = Depends(require_roles("admin", "leader"))):
    sent = await evaluate_payroll_schedule_reminders()
    return {"triggered": sent}


@router.get("/export-excel")
def export_payroll_excel(
    month: str = Query(default_factory=lambda: vietnam_now().strftime("%Y-%m")),
    current_user: dict = Depends(require_roles("admin")),
):
    month = _validate_month(month)
    with get_db() as conn:
        rows = _payroll_rows(conn, month, current_user)
        write_audit(conn, current_user["id"], "EXPORT_PAYROLL_EXCEL", "payroll", month, "Xuất bảng lương Excel")

    wb = Workbook()
    ws = wb.active
    ws.title = f"BangLuong_{month}"

    ws.merge_cells("A1:K1")
    ws["A1"] = f"BẢNG LƯƠNG TỔNG HỢP THÁNG {month}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A1"].alignment = Alignment(horizontal="center")

    headers = [
        "Mã NV", "Họ và tên", "Vai trò", "Tổ / Nhóm",
        "Ngày công", "Giờ làm", "Giờ nghỉ phép", "Lương tháng",
        "Phụ cấp", "Khấu trừ", "Thực lĩnh",
    ]
    ws.append(headers)
    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=2, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for r in rows:
        ws.append([
            r["employee_code"],
            r["full_name"],
            "Nhóm trưởng" if r.get("role") == "leader" else "Công nhân",
            r["team_name"] or "-",
            r["work_days"],
            round(r["worked_hours"], 2),
            round(r["paid_leave_hours"], 2),
            round(r["monthly_salary"], 0),
            round(r["allowance"], 0),
            round(r["deduction"], 0),
            round(r["total_salary"], 0),
        ])

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col[1:])
        ws.column_dimensions[col[1].column_letter].width = max(13, max_len + 4)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    filename = f"bang_luong_{month}.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.put("/{user_id}")
def update_payroll(
    user_id: int,
    payload: PayrollUpdatePayload,
    month: str = Query(...),
    current_user: dict = Depends(require_roles("admin")),
):
    month = _validate_month(month)
    with get_db() as conn:
        employee = conn.execute(
            "SELECT id, full_name, employee_code, team_id FROM users WHERE id = ? AND role IN ('worker', 'leader') AND is_active = 1",
            (user_id,),
        ).fetchone()
        if not employee:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên")
        if current_user["role"] == "leader" and employee["team_id"] != current_user.get("team_id"):
            raise HTTPException(status_code=403, detail="Bạn chỉ được chỉnh sửa bảng lương nhân viên trong nhóm")
        period = conn.execute("SELECT status FROM payroll_periods WHERE year_month = ?", (month,)).fetchone()
        if period and period["status"] == "closed":
            raise HTTPException(status_code=403, detail="Kỳ lương đã chốt; admin cần mở lại kèm lý do trước khi sửa")
        if current_user["role"] == "leader" and conn.execute(
            "SELECT 1 FROM payroll_team_reviews WHERE year_month = ? AND team_id = ?", (month, employee["team_id"])
        ).fetchone():
            raise HTTPException(status_code=403, detail="Nhóm đã xác nhận chấm công; chờ admin xử lý hoặc admin mở lại kỳ lương")

        conn.execute(
            """
            INSERT INTO payroll_records (user_id, year_month, monthly_salary, allowance, deduction, note, updated_by_id, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id, year_month) DO UPDATE SET
                monthly_salary = excluded.monthly_salary,
                allowance = excluded.allowance,
                deduction = excluded.deduction,
                note = excluded.note,
                updated_by_id = excluded.updated_by_id,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, month, payload.monthly_salary, payload.allowance, payload.deduction, payload.note.strip(), current_user["id"]),
        )
        write_audit(
            conn,
            current_user["id"],
            "UPDATE_PAYROLL",
            "payroll",
            f"{user_id}:{month}",
            f"MonthlySalary={payload.monthly_salary}, Allowance={payload.allowance}, Deduction={payload.deduction}",
        )
        row = next(item for item in _payroll_rows(conn, month, current_user) if item["user_id"] == user_id)
    return {"message": f"Đã lưu bảng lương {employee['full_name']}", "row": row}
