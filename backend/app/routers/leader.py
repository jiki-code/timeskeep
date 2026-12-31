from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException

from ..auth import require_roles
from ..database import get_db
from ..schemas import ConfirmDayPayload, ProxyPunchPayload, ShiftAssignmentPayload
from ..utils import (
    compute_attendance_metrics,
    get_effective_shift,
    get_period_lock_reason,
    vietnam_today,
    write_audit,
)
from .notifications import notify_user

router = APIRouter(prefix="/api/leader", tags=["leader"])


@router.get("/monthly-attendance")
def team_monthly_attendance(
    month: str,
    current_user: dict = Depends(require_roles("leader")),
):
    try:
        date.fromisoformat(f"{month}-01")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Tháng không hợp lệ (định dạng YYYY-MM)") from exc
    if len(month) != 7 or month[4] != "-":
        raise HTTPException(status_code=400, detail="Tháng không hợp lệ (định dạng YYYY-MM)")
    if not current_user.get("team_id"):
        raise HTTPException(status_code=403, detail="Tài khoản leader chưa được gán nhóm")
    today = vietnam_today().isoformat()

    with get_db() as conn:
        rows = conn.execute(
            """SELECT u.id AS user_id, u.employee_code, u.full_name, sa.work_date,
                      sh.name AS shift_name, sh.start_time, sh.end_time,
                      CASE WHEN al.status IS NOT NULL THEN al.status
                           WHEN sa.work_date > ? THEN 'scheduled' ELSE 'not_checked_in' END AS status,
                      al.check_in_at, al.check_out_at, COALESCE(al.worked_hours, 0) AS worked_hours,
                      COALESCE(al.overtime_hours, 0) AS overtime_hours,
                      COALESCE(al.late_minutes, 0) AS late_minutes,
                      COALESCE(al.is_leader_confirmed, 0) AS is_leader_confirmed
               FROM shift_assignments sa
               JOIN users u ON u.id = sa.user_id
               LEFT JOIN shifts sh ON sh.id = sa.shift_id
               LEFT JOIN attendance_logs al ON al.user_id = sa.user_id AND al.work_date = sa.work_date
               WHERE u.team_id = ? AND u.role = 'worker' AND u.is_active = 1
                 AND substr(sa.work_date, 1, 7) = ?
               UNION ALL
               SELECT u.id AS user_id, u.employee_code, u.full_name, al.work_date,
                      sh.name AS shift_name, sh.start_time, sh.end_time, al.status,
                      al.check_in_at, al.check_out_at, COALESCE(al.worked_hours, 0) AS worked_hours,
                      COALESCE(al.overtime_hours, 0) AS overtime_hours,
                      COALESCE(al.late_minutes, 0) AS late_minutes,
                      COALESCE(al.is_leader_confirmed, 0) AS is_leader_confirmed
               FROM attendance_logs al
               JOIN users u ON u.id = al.user_id
               LEFT JOIN shifts sh ON sh.id = al.shift_id
               LEFT JOIN shift_assignments sa ON sa.user_id = al.user_id AND sa.work_date = al.work_date
               WHERE u.team_id = ? AND u.role = 'worker' AND u.is_active = 1
                 AND substr(al.work_date, 1, 7) = ? AND sa.id IS NULL
               ORDER BY work_date, employee_code""",
            (today, current_user["team_id"], month, current_user["team_id"], month),
        ).fetchall()
    return {"month": month, "rows": [dict(row) for row in rows]}


@router.get("/team-status")
def team_status(
    work_date: str | None = None,
    team_id: int | None = None,
    current_user: dict = Depends(require_roles("leader", "admin")),
):
    target_date = work_date or vietnam_today().isoformat()
    if current_user["role"] == "leader" and not current_user.get("team_id"):
        raise HTTPException(status_code=403, detail="Tài khoản leader chưa được gán nhóm")
    effective_team_id = team_id if (current_user["role"] == "admin" and team_id) else current_user["team_id"]
    with get_db() as conn:
        if effective_team_id:
            members = conn.execute(
                """
                SELECT u.id, u.full_name, u.employee_code, u.phone, u.shift_id,
                       s.name AS shift_name, s.start_time, s.end_time
                FROM users u
                LEFT JOIN shifts s ON u.shift_id = s.id
                WHERE u.team_id = ? AND u.role = 'worker' AND u.is_active = 1
                ORDER BY u.employee_code
                """,
                (effective_team_id,),
            ).fetchall()
        else:
            members = conn.execute(
                """
                SELECT u.id, u.full_name, u.employee_code, u.phone, u.shift_id,
                       s.name AS shift_name, s.start_time, s.end_time
                FROM users u
                LEFT JOIN shifts s ON u.shift_id = s.id
                WHERE u.role = 'worker' AND u.is_active = 1
                ORDER BY u.employee_code
                """
            ).fetchall()

        result = []
        counts = {"present": 0, "late": 0, "on_leave": 0, "absent": 0, "not_checked_in": 0}
        for m in members:
            m_dict = dict(m)
            eff_shift = get_effective_shift(conn, m["id"], target_date, m["shift_id"])
            if eff_shift:
                m_dict["shift_id"] = eff_shift["id"]
                m_dict["shift_name"] = eff_shift["name"]
                m_dict["start_time"] = eff_shift["start_time"]
                m_dict["end_time"] = eff_shift["end_time"]
            log = conn.execute(
                """
                SELECT al.*, p.full_name AS proxy_by_name
                FROM attendance_logs al
                LEFT JOIN users p ON al.proxy_by_id = p.id
                WHERE al.user_id = ? AND al.work_date = ?
                """,
                (m["id"], target_date),
            ).fetchone()
            log_dict = dict(log) if log else None
            state = log_dict["status"] if log_dict else "not_checked_in"
            if state in counts:
                counts[state] += 1
            else:
                counts["present"] += 1
            m_dict["attendance"] = log_dict
            m_dict["display_status"] = state
            result.append(m_dict)
    return {
        "work_date": target_date,
        "team_id": effective_team_id,
        "counts": counts,
        "members": result,
    }


@router.post("/proxy-punch")
def proxy_punch(
    payload: ProxyPunchPayload,
    current_user: dict = Depends(require_roles("leader", "admin")),
):
    if current_user["role"] == "leader" and not current_user.get("team_id"):
        raise HTTPException(status_code=403, detail="Tài khoản leader chưa được gán nhóm")
    target_date = payload.work_date or vietnam_today().isoformat()
    punch_time = payload.punch_time or ("08:00" if payload.action == "check_in" else "17:00")
    punch_iso = f"{target_date}T{punch_time}:00"

    with get_db() as conn:
        lock_reason = get_period_lock_reason(conn, target_date[:7])
        if lock_reason:
            raise HTTPException(status_code=400, detail=lock_reason)

        worker = conn.execute("SELECT * FROM users WHERE id = ?", (payload.user_id,)).fetchone()
        if not worker:
            raise HTTPException(status_code=404, detail="Không tìm thấy công nhân")
        if current_user["role"] == "leader" and worker["team_id"] != current_user["team_id"]:
            raise HTTPException(status_code=403, detail="Không thể chấm hộ công nhân ngoài nhóm")

        shift = get_effective_shift(conn, worker["id"], target_date, worker["shift_id"])
        if not shift:
            raise HTTPException(status_code=400, detail="Chưa có ca làm việc được gán")
        rules = conn.execute("SELECT * FROM rules WHERE id = 1").fetchone()
        existing = conn.execute(
            "SELECT * FROM attendance_logs WHERE user_id = ? AND work_date = ?",
            (worker["id"], target_date),
        ).fetchone()

        if payload.action == "check_in":
            metrics = compute_attendance_metrics(
                work_date=target_date,
                check_in_iso=punch_iso,
                check_out_iso=existing["check_out_at"] if existing else None,
                shift_start=shift["start_time"],
                shift_end=shift["end_time"],
                break_minutes=shift["break_minutes"],
                is_overnight=bool(shift["is_overnight"]),
                late_grace_minutes=rules["late_grace_minutes"],
                early_leave_grace_minutes=rules["early_leave_grace_minutes"],
                rounding_minutes=rules["rounding_minutes"],
            )
            if existing:
                conn.execute(
                    """
                    UPDATE attendance_logs
                    SET check_in_at = ?, check_in_method = 'proxy', proxy_by_id = ?, proxy_reason = ?,
                        status = ?, late_minutes = ?, worked_hours = ?, overtime_hours = ?
                    WHERE id = ?
                    """,
                    (
                        punch_iso, current_user["id"], payload.reason,
                        metrics["status"], metrics["late_minutes"],
                        metrics["worked_hours"], metrics["overtime_hours"], existing["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO attendance_logs (
                        user_id, work_date, shift_id, location_id, check_in_at, check_in_method,
                        status, late_minutes, proxy_by_id, proxy_reason
                    ) VALUES (?, ?, ?, ?, ?, 'proxy', ?, ?, ?, ?)
                    """,
                    (
                        worker["id"], target_date, shift["id"], payload.location_id, punch_iso,
                        metrics["status"], metrics["late_minutes"], current_user["id"], payload.reason,
                    ),
                )
        else:
            if not existing or not existing["check_in_at"]:
                raise HTTPException(status_code=400, detail="Công nhân chưa có giờ vào để chấm ra hộ")
            metrics = compute_attendance_metrics(
                work_date=target_date,
                check_in_iso=existing["check_in_at"],
                check_out_iso=punch_iso,
                shift_start=shift["start_time"],
                shift_end=shift["end_time"],
                break_minutes=shift["break_minutes"],
                is_overnight=bool(shift["is_overnight"]),
                late_grace_minutes=rules["late_grace_minutes"],
                early_leave_grace_minutes=rules["early_leave_grace_minutes"],
                rounding_minutes=rules["rounding_minutes"],
            )
            conn.execute(
                """
                UPDATE attendance_logs
                SET check_out_at = ?, check_out_method = 'proxy', proxy_by_id = ?, proxy_reason = ?,
                    status = ?, early_leave_minutes = ?, worked_hours = ?, overtime_hours = ?
                WHERE id = ?
                """,
                (
                    punch_iso, current_user["id"], payload.reason,
                    metrics["status"], metrics["early_leave_minutes"],
                    metrics["worked_hours"], metrics["overtime_hours"], existing["id"],
                ),
            )

        write_audit(
            conn,
            current_user["id"],
            "PROXY_PUNCH",
            "attendance",
            f"{worker['employee_code']}:{target_date}",
            f"Action={payload.action}, Time={punch_time}, Reason={payload.reason}",
        )
    return {"message": f"Đã chấm công hộ cho {worker['full_name']}"}


@router.post("/confirm-day")
def confirm_day(
    payload: ConfirmDayPayload,
    current_user: dict = Depends(require_roles("leader", "admin")),
):
    effective_team_id = payload.team_id if (current_user["role"] == "admin" and payload.team_id) else current_user["team_id"]
    if current_user["role"] == "leader" and not effective_team_id:
        raise HTTPException(status_code=403, detail="Tài khoản leader chưa được gán nhóm")
    with get_db() as conn:
        if effective_team_id:
            conn.execute(
                """
                UPDATE attendance_logs
                SET is_leader_confirmed = 1
                WHERE work_date = ? AND user_id IN (SELECT id FROM users WHERE team_id = ?)
                """,
                (payload.work_date, effective_team_id),
            )
        else:
            conn.execute(
                "UPDATE attendance_logs SET is_leader_confirmed = 1 WHERE work_date = ?",
                (payload.work_date,),
            )
        write_audit(
            conn,
            current_user["id"],
            "CONFIRM_TEAM_DAY",
            "attendance",
            payload.work_date,
            f"Xác nhận công cuối ngày cho nhóm {effective_team_id}",
        )
    return {"message": f"Đã xác nhận bảng công ngày {payload.work_date}"}


@router.get("/schedule")
def get_team_schedule(
    start_date: str | None = None,
    end_date: str | None = None,
    current_user: dict = Depends(require_roles("leader", "admin")),
):
    if not start_date:
        start_date = (vietnam_today() - timedelta(days=1)).isoformat()
    if not end_date:
        end_date = (vietnam_today() + timedelta(days=6)).isoformat()
    with get_db() as conn:
        if current_user["role"] == "admin":
            rows = conn.execute(
                """
                SELECT sa.*, u.full_name, u.employee_code, s.name AS shift_name, s.start_time, s.end_time
                FROM shift_assignments sa
                JOIN users u ON sa.user_id = u.id
                JOIN shifts s ON sa.shift_id = s.id
                WHERE sa.work_date BETWEEN ? AND ?
                ORDER BY sa.work_date, u.employee_code
                """,
                (start_date, end_date),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT sa.*, u.full_name, u.employee_code, s.name AS shift_name, s.start_time, s.end_time
                FROM shift_assignments sa
                JOIN users u ON sa.user_id = u.id
                JOIN shifts s ON sa.shift_id = s.id
                WHERE u.team_id = ? AND sa.work_date BETWEEN ? AND ?
                ORDER BY sa.work_date, u.employee_code
                """,
                (current_user["team_id"], start_date, end_date),
            ).fetchall()
    return [dict(r) for r in rows]


@router.get("/schedule/coverage")
def schedule_coverage(
    start_date: str,
    end_date: str,
    current_user: dict = Depends(require_roles("leader", "admin")),
):
    try:
        first = date.fromisoformat(start_date)
        last = date.fromisoformat(end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Ngày không hợp lệ") from exc
    if last < first or (last - first).days > 62:
        raise HTTPException(status_code=400, detail="Khoảng ngày không hợp lệ")
    team_filter = " AND u.team_id = ?" if current_user["role"] == "leader" else ""
    params = [start_date, end_date]
    if team_filter:
        params.append(current_user.get("team_id"))
    with get_db() as conn:
        shifts = conn.execute("SELECT id, name, min_staff FROM shifts WHERE min_staff > 0 ORDER BY id").fetchall()
        counts = conn.execute(
            f"""SELECT sa.work_date, sa.shift_id, COUNT(*) AS assigned
                FROM shift_assignments sa JOIN users u ON u.id = sa.user_id
                WHERE sa.work_date BETWEEN ? AND ? AND u.is_active = 1 {team_filter}
                GROUP BY sa.work_date, sa.shift_id""",
            params,
        ).fetchall()
    count_map = {(r["work_date"], r["shift_id"]): r["assigned"] for r in counts}
    shortages = []
    day = first
    while day <= last:
        for shift in shifts:
            assigned = count_map.get((day.isoformat(), shift["id"]), 0)
            if assigned < shift["min_staff"]:
                shortages.append({"work_date": day.isoformat(), "shift_name": shift["name"], "assigned": assigned, "min_staff": shift["min_staff"]})
        day += timedelta(days=1)
    return {"shortages": shortages, "configured_shifts": len(shifts)}


@router.post("/schedule")
async def upsert_schedule(
    payload: ShiftAssignmentPayload,
    current_user: dict = Depends(require_roles("leader", "admin")),
):
    try:
        first = date.fromisoformat(payload.start_date)
        last = date.fromisoformat(payload.end_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Ngày bắt đầu hoặc ngày kết thúc không hợp lệ") from exc
    if last < first:
        raise HTTPException(status_code=400, detail="Ngày kết thúc phải bằng hoặc sau ngày bắt đầu")
    if (last - first).days > 61:
        raise HTTPException(status_code=400, detail="Mỗi lần chỉ được phân ca tối đa 62 ngày")
    if current_user["role"] == "leader" and not current_user.get("team_id"):
        raise HTTPException(status_code=403, detail="Tài khoản leader chưa được gán nhóm")
    with get_db() as conn:
        employee = conn.execute(
            "SELECT id, full_name, team_id FROM users WHERE id = ? AND role = 'worker' AND is_active = 1",
            (payload.user_id,),
        ).fetchone()
        if not employee:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhân viên")
        if current_user["role"] == "leader" and employee["team_id"] != current_user.get("team_id"):
            raise HTTPException(status_code=403, detail="Bạn chỉ được phân ca cho nhân viên trong nhóm")
        new_shift = conn.execute("SELECT name FROM shifts WHERE id = ?", (payload.shift_id,)).fetchone()
        if not new_shift:
            raise HTTPException(status_code=404, detail="Không tìm thấy ca làm")
        shift_details = conn.execute("SELECT * FROM shifts WHERE id = ?", (payload.shift_id,)).fetchone()
        previous_date = (first - timedelta(days=1)).isoformat()
        next_date = (last + timedelta(days=1)).isoformat()
        previous_assignment = conn.execute(
            "SELECT s.* FROM shift_assignments sa JOIN shifts s ON s.id = sa.shift_id WHERE sa.user_id = ? AND sa.work_date = ?",
            (payload.user_id, previous_date),
        ).fetchone()
        if previous_assignment and previous_assignment["is_overnight"] and shift_details["start_time"] < previous_assignment["end_time"]:
            raise HTTPException(status_code=409, detail=f"Ca ngày {previous_date} kết thúc sau khi ca mới bắt đầu; lịch sẽ bị chồng giờ")
        next_assignment = conn.execute(
            "SELECT s.* FROM shift_assignments sa JOIN shifts s ON s.id = sa.shift_id WHERE sa.user_id = ? AND sa.work_date = ?",
            (payload.user_id, next_date),
        ).fetchone()
        if shift_details["is_overnight"] and next_assignment and next_assignment["start_time"] < shift_details["end_time"]:
            raise HTTPException(status_code=409, detail=f"Ca mới qua đêm chồng lên ca đã phân ngày {next_date}")
        day = first
        replaced_days = 0
        changed_days = 0
        while day <= last:
            work_date = day.isoformat()
            previous = conn.execute(
                "SELECT sa.shift_id, sa.notes, s.name AS shift_name FROM shift_assignments sa JOIN shifts s ON s.id = sa.shift_id WHERE sa.user_id = ? AND sa.work_date = ?",
                (payload.user_id, work_date),
            ).fetchone()
            assignment_changed = (
                not previous
                or previous["shift_id"] != payload.shift_id
                or (previous["notes"] or "") != payload.notes
            )
            if assignment_changed:
                conn.execute(
                    """INSERT INTO shift_assignments (user_id, work_date, shift_id, notes)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(user_id, work_date) DO UPDATE SET shift_id = excluded.shift_id, notes = excluded.notes""",
                    (payload.user_id, work_date, payload.shift_id, payload.notes),
                )
            if previous and previous["shift_id"] != payload.shift_id:
                replaced_days += 1
            if assignment_changed:
                changed_days += 1
                write_audit(
                    conn, current_user["id"], "ASSIGN_SHIFT", "shift_assignment", f"{payload.user_id}:{work_date}",
                    f"Ngày={work_date}; ca cũ={previous['shift_name'] if previous else 'chưa phân'}; ca mới={new_shift['name']}; ghi chú={payload.notes or ''}",
                )
            day += timedelta(days=1)
    if changed_days:
        await notify_user(payload.user_id, {
            "type": "schedule_changed",
            "work_date": payload.start_date,
            "end_date": payload.end_date,
            "message": f"Lịch làm việc từ {payload.start_date} đến {payload.end_date} đã được phân/điều chỉnh: {new_shift['name']}.",
        })
    message = f"Đã phân ca {new_shift['name']} từ {payload.start_date} đến {payload.end_date} ({(last - first).days + 1} ngày)"
    if replaced_days:
        message += f"; cảnh báo: đã thay ca cũ ở {replaced_days} ngày"
    if not changed_days:
        message = f"Lịch đã đúng với ca {new_shift['name']}; không có thay đổi mới"
    return {"message": message, "assigned_days": (last - first).days + 1, "replaced_days": replaced_days, "changed_days": changed_days}
