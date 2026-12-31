from __future__ import annotations

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import get_current_user, require_roles
from ..config import QR_ROTATION_SECONDS
from ..database import get_db
from .notifications import notify_user
from ..schemas import PunchRequest
from ..utils import (
    VIETNAM_TZ,
    compute_attendance_metrics,
    generate_qr_token,
    get_effective_shift,
    get_period_lock_reason,
    haversine_meters,
    verify_qr_token,
    vietnam_now,
    vietnam_today,
    write_audit,
)

router = APIRouter(prefix="/api/attendance", tags=["attendance"])


def _get_effective_shift(conn, user_id: int, work_date: str, default_shift_id: int | None):
    return get_effective_shift(conn, user_id, work_date, default_shift_id)


@router.get("/today")
def get_today_status(current_user: dict = Depends(get_current_user)):
    today_str = vietnam_today().isoformat()
    with get_db() as conn:
        shift = _get_effective_shift(conn, current_user["id"], today_str, current_user.get("shift_id"))
        log = conn.execute(
            """
            SELECT al.*, l.name AS location_name
            FROM attendance_logs al
            LEFT JOIN locations l ON al.location_id = l.id
            WHERE al.user_id = ? AND al.work_date = ?
            """,
            (current_user["id"], today_str),
        ).fetchone()
        if not log:
            yesterday = (vietnam_today() - timedelta(days=1)).isoformat()
            overnight_log = conn.execute(
                """SELECT al.*, l.name AS location_name FROM attendance_logs al
                   JOIN shifts s ON s.id = al.shift_id LEFT JOIN locations l ON l.id = al.location_id
                   WHERE al.user_id = ? AND al.work_date = ? AND al.check_in_at IS NOT NULL
                     AND al.check_out_at IS NULL AND s.is_overnight = 1""",
                (current_user["id"], yesterday),
            ).fetchone()
            if overnight_log:
                log = overnight_log
                if log["shift_id"]:
                    overnight_shift = conn.execute("SELECT * FROM shifts WHERE id = ?", (log["shift_id"],)).fetchone()
                    if overnight_shift:
                        shift = dict(overnight_shift)
        locations = [
            {
                "id": r["id"],
                "name": r["name"],
                "address": r["address"],
                "latitude": r["latitude"],
                "longitude": r["longitude"],
                "radius_meters": r["radius_meters"],
            }
            for r in conn.execute("SELECT * FROM locations ORDER BY id").fetchall()
        ]
        rules = dict(conn.execute("SELECT * FROM rules WHERE id = 1").fetchone())
    return {
        "work_date": log["work_date"] if log and log["work_date"] != today_str else today_str,
        "shift": shift,
        "log": dict(log) if log else None,
        "locations": locations,
        "rules": rules,
    }


@router.get("/qr/{location_id}")
def get_location_qr(
    location_id: int,
    current_user: dict = Depends(require_roles("admin", "leader")),
):
    with get_db() as conn:
        loc = conn.execute("SELECT * FROM locations WHERE id = ?", (location_id,)).fetchone()
        if not loc:
            raise HTTPException(status_code=404, detail="Không tìm thấy địa điểm")
    token, expires_in = generate_qr_token(loc["id"], loc["qr_secret"])
    return {
        "location_id": loc["id"],
        "location_name": loc["name"],
        "qr_token": token,
        "expires_in": expires_in,
        "rotation_seconds": QR_ROTATION_SECONDS,
    }


def _parse_punch_timestamp(client_timestamp: str | None, fallback_now: datetime) -> datetime:
    if not client_timestamp:
        return fallback_now
    raw = client_timestamp.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Thời gian chấm công offline không hợp lệ") from exc
    if dt.tzinfo is not None:
        dt = dt.astimezone(VIETNAM_TZ).replace(tzinfo=None)
    if dt > fallback_now + timedelta(minutes=10):
        raise HTTPException(status_code=400, detail="Thời gian chấm công offline không được ở tương lai")
    if dt < fallback_now - timedelta(days=7):
        raise HTTPException(status_code=400, detail="Dữ liệu chấm công offline quá 7 ngày không thể đồng bộ")
    return dt


@router.post("/punch")
def punch(payload: PunchRequest, current_user: dict = Depends(get_current_user)):
    server_now = vietnam_now()
    now = _parse_punch_timestamp(payload.client_timestamp, server_now) if payload.synced_offline else server_now
    today_str = now.date().isoformat()
    year_month = today_str[:7]
    now_iso = now.replace(microsecond=0).isoformat()
    offline_flag = 1 if payload.synced_offline else 0
    offline_id = (payload.offline_id or "").strip() or None

    if not current_user.get("consent_accepted"):
        raise HTTPException(
            status_code=400,
            detail="Vui lòng đồng ý điều khoản sử dụng dữ liệu GPS/chấm công trước khi chấm công",
        )

    with get_db() as conn:
        if offline_id:
            already = conn.execute(
                """
                SELECT al.*, l.name AS location_name
                FROM attendance_logs al
                LEFT JOIN locations l ON al.location_id = l.id
                WHERE al.user_id = ? AND al.offline_client_id = ?
                """,
                (current_user["id"], offline_id),
            ).fetchone()
            if already:
                return {"message": "Chấm công offline đã được đồng bộ trước đó", "log": dict(already), "already_synced": True}
        rules = dict(conn.execute("SELECT * FROM rules WHERE id = 1").fetchone())
        if rules.get("require_device_binding") and current_user["role"] == "worker":
            incoming_device = (payload.device_id or "").strip()
            bound_device = (current_user.get("device_id") or "").strip()
            if bound_device and incoming_device and incoming_device != bound_device:
                raise HTTPException(
                    status_code=403,
                    detail="Thiết bị không khớp với thiết bị đã đăng ký. Vui lòng gửi yêu cầu đổi thiết bị để được duyệt.",
                )
            if not bound_device and incoming_device:
                conn.execute(
                    "UPDATE users SET device_id = ? WHERE id = ?",
                    (incoming_device, current_user["id"]),
                )

        loc = conn.execute("SELECT * FROM locations WHERE id = ?", (payload.location_id,)).fetchone()
        if not loc:
            raise HTTPException(status_code=404, detail="Địa điểm chấm công không hợp lệ")

        if payload.method == "qr":
            if not payload.qr_token or not verify_qr_token(loc["id"], loc["qr_secret"], payload.qr_token):
                raise HTTPException(status_code=400, detail="Mã QR không hợp lệ hoặc đã hết hạn (đổi mỗi 30 giây)")
        elif payload.method == "gps":
            if rules["require_gps"]:
                if payload.latitude is None or payload.longitude is None:
                    raise HTTPException(status_code=400, detail="Thiếu tọa độ GPS để chấm công")
                dist = haversine_meters(payload.latitude, payload.longitude, loc["latitude"], loc["longitude"])
                if dist > loc["radius_meters"]:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Bạn đang cách {loc['name']} {int(dist)}m (cho phép tối đa {loc['radius_meters']}m)",
                    )

        shift = _get_effective_shift(conn, current_user["id"], today_str, current_user.get("shift_id"))
        if not shift:
            raise HTTPException(status_code=400, detail="Chưa có ca làm việc được gán")

        existing_date = today_str
        existing = conn.execute(
            "SELECT * FROM attendance_logs WHERE user_id = ? AND work_date = ?",
            (current_user["id"], today_str),
        ).fetchone()

        if payload.action == "check_out" and (not existing or not existing["check_in_at"]):
            yesterday = (now.date() - timedelta(days=1)).isoformat()
            overnight = conn.execute(
                """SELECT al.* FROM attendance_logs al JOIN shifts s ON s.id = al.shift_id
                   WHERE al.user_id = ? AND al.work_date = ? AND al.check_in_at IS NOT NULL
                     AND al.check_out_at IS NULL AND s.is_overnight = 1""",
                (current_user["id"], yesterday),
            ).fetchone()
            if overnight:
                existing = overnight
                existing_date = yesterday
                shift = _get_effective_shift(conn, current_user["id"], yesterday, current_user.get("shift_id"))
                year_month = yesterday[:7]
                lock_reason = get_period_lock_reason(conn, year_month)
                if lock_reason:
                    raise HTTPException(status_code=400, detail=lock_reason)

        if payload.action == "check_in":
            lock_reason = get_period_lock_reason(conn, year_month)
            if lock_reason:
                raise HTTPException(status_code=400, detail=lock_reason)
            if existing and existing["check_in_at"]:
                raise HTTPException(status_code=400, detail="Hôm nay bạn đã chấm công vào rồi")
            metrics = compute_attendance_metrics(
                work_date=existing_date,
                check_in_iso=now_iso,
                check_out_iso=None,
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
                    SET shift_id = ?, location_id = ?, check_in_at = ?, check_in_lat = ?, check_in_lng = ?,
                        check_in_method = ?, status = ?, late_minutes = ?,
                        synced_offline = MAX(synced_offline, ?),
                        offline_client_id = COALESCE(?, offline_client_id),
                        notes = ?
                    WHERE id = ?
                    """,
                    (
                        shift["id"], loc["id"], now_iso, payload.latitude, payload.longitude,
                        payload.method, metrics["status"], metrics["late_minutes"],
                        offline_flag, offline_id, payload.notes, existing["id"],
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO attendance_logs (
                        user_id, work_date, shift_id, location_id, check_in_at,
                        check_in_lat, check_in_lng, check_in_method, status, late_minutes,
                        synced_offline, offline_client_id, notes
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        current_user["id"], today_str, shift["id"], loc["id"], now_iso,
                        payload.latitude, payload.longitude, payload.method,
                        metrics["status"], metrics["late_minutes"],
                        offline_flag, offline_id, payload.notes,
                    ),
                )
            write_audit(conn, current_user["id"], "CHECK_IN", "attendance", today_str, f"Method={payload.method}, Loc={loc['name']}, Offline={bool(offline_flag)}")
        else:
            if not existing or not existing["check_in_at"]:
                raise HTTPException(status_code=400, detail="Bạn chưa chấm công vào hôm nay")
            if existing["check_out_at"]:
                raise HTTPException(status_code=400, detail="Hôm nay bạn đã chấm công ra rồi")
            metrics = compute_attendance_metrics(
                work_date=existing_date,
                check_in_iso=existing["check_in_at"],
                check_out_iso=now_iso,
                shift_start=shift["start_time"],
                shift_end=shift["end_time"],
                break_minutes=shift["break_minutes"],
                is_overnight=bool(shift["is_overnight"]),
                late_grace_minutes=rules["late_grace_minutes"],
                early_leave_grace_minutes=rules["early_leave_grace_minutes"],
                rounding_minutes=rules["rounding_minutes"],
            )
            approved_ot = conn.execute(
                """
                SELECT COALESCE(SUM(hours), 0) AS approved_hours
                FROM requests
                WHERE user_id = ? AND request_type = 'overtime' AND status = 'approved'
                  AND target_date <= ? AND COALESCE(end_date, target_date) >= ?
                """,
                (current_user["id"], existing_date, existing_date),
            ).fetchone()
            approved_ot_hours = float(approved_ot["approved_hours"]) if approved_ot else 0.0
            if metrics["overtime_hours"] > 0:
                if approved_ot_hours > 0:
                    metrics["overtime_hours"] = round(min(metrics["overtime_hours"], approved_ot_hours), 2)
                else:
                    metrics["overtime_hours"] = 0.0
            conn.execute(
                """
                UPDATE attendance_logs
                SET check_out_at = ?, check_out_lat = ?, check_out_lng = ?, check_out_method = ?,
                    status = ?, late_minutes = ?, early_leave_minutes = ?, worked_hours = ?, overtime_hours = ?,
                    synced_offline = MAX(synced_offline, ?),
                    offline_client_id = COALESCE(?, offline_client_id)
                WHERE id = ?
                """,
                (
                    now_iso, payload.latitude, payload.longitude, payload.method,
                    metrics["status"], metrics["late_minutes"], metrics["early_leave_minutes"],
                    metrics["worked_hours"], metrics["overtime_hours"],
                    offline_flag, offline_id, existing["id"],
                ),
            )
            write_audit(conn, current_user["id"], "CHECK_OUT", "attendance", existing_date, f"Worked={metrics['worked_hours']}h, OT={metrics['overtime_hours']}h (approved_cap={approved_ot_hours}h), Offline={bool(offline_flag)}")

        updated = conn.execute(
            """
            SELECT al.*, l.name AS location_name
            FROM attendance_logs al
            LEFT JOIN locations l ON al.location_id = l.id
            WHERE al.user_id = ? AND al.work_date = ?
            """,
            (current_user["id"], existing_date),
        ).fetchone()
    return {"message": "Chấm công thành công", "log": dict(updated)}


@router.get("/my-timesheet")
def my_timesheet(
    month: str = Query(default_factory=lambda: vietnam_today().strftime("%Y-%m")),
    current_user: dict = Depends(get_current_user),
):
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT al.*, s.name AS shift_name, l.name AS location_name,
                   p.full_name AS proxy_by_name
            FROM attendance_logs al
            LEFT JOIN shifts s ON al.shift_id = s.id
            LEFT JOIN locations l ON al.location_id = l.id
            LEFT JOIN users p ON al.proxy_by_id = p.id
            WHERE al.user_id = ? AND substr(al.work_date, 1, 7) = ?
            ORDER BY al.work_date DESC
            """,
            (current_user["id"], month),
        ).fetchall()
        logs = [dict(r) for r in rows]
        total_hours = round(sum(r["worked_hours"] for r in logs), 2)
        total_ot = round(sum(r["overtime_hours"] for r in logs), 2)
        late_count = sum(1 for r in logs if r["late_minutes"] > 0)
        present_days = sum(1 for r in logs if r["status"] in ("present", "late", "early_leave"))
        leave_days = sum(1 for r in logs if r["status"] == "on_leave")
    return {
        "month": month,
        "logs": logs,
        "summary": {
            "present_days": present_days,
            "leave_days": leave_days,
            "late_count": late_count,
            "total_hours": total_hours,
            "total_overtime": total_ot,
            "annual_leave_balance": current_user["annual_leave_balance"],
        },
    }


@router.get("/leave-summary")
def get_leave_summary(
    month: str = Query(default_factory=lambda: vietnam_today().strftime("%Y-%m")),
    current_user: dict = Depends(get_current_user),
):
    year = month[:4]
    month_num = int(month[5:7])
    monthly_quota = 1.0
    yearly_accrued = float(month_num) * 1.0

    with get_db() as conn:
        leave_rows = conn.execute(
            """
            SELECT r.*, rv.full_name AS reviewer_name
            FROM requests r
            LEFT JOIN users rv ON r.reviewer_id = rv.id
            WHERE r.user_id = ? AND r.request_type = 'leave'
            ORDER BY r.target_date DESC, r.id DESC
            """,
            (current_user["id"],),
        ).fetchall()
        leaves = [dict(r) for r in leave_rows]

    def _req_days(r: dict) -> float:
        try:
            first = date.fromisoformat(r["target_date"])
            last = date.fromisoformat(r.get("end_date") or r["target_date"])
        except (TypeError, ValueError):
            return 0.0
        hours_per_day = r.get("hours") or 8.0
        return round(((last - first).days + 1) * hours_per_day / 8.0, 2)

    def _req_days_in_month(r: dict, month_key: str) -> float:
        try:
            first = date.fromisoformat(r["target_date"])
            last = date.fromisoformat(r.get("end_date") or r["target_date"])
        except (TypeError, ValueError):
            return 0.0
        hours_per_day = r.get("hours") or 8.0
        day = first
        count = 0
        while day <= last:
            if day.strftime("%Y-%m") == month_key:
                count += 1
            day += timedelta(days=1)
        return round(count * hours_per_day / 8.0, 2)

    def _req_days_in_year(r: dict, year_key: str) -> float:
        try:
            first = date.fromisoformat(r["target_date"])
            last = date.fromisoformat(r.get("end_date") or r["target_date"])
        except (TypeError, ValueError):
            return 0.0
        hours_per_day = r.get("hours") or 8.0
        day = first
        count = 0
        while day <= last:
            if day.strftime("%Y") == year_key:
                count += 1
            day += timedelta(days=1)
        return round(count * hours_per_day / 8.0, 2)

    monthly_used = round(
        sum(_req_days_in_month(r, month) for r in leaves if r["status"] == "approved"),
        2,
    )
    monthly_pending = round(
        sum(_req_days_in_month(r, month) for r in leaves if r["status"] in ("pending", "leader_approved")),
        2,
    )
    yearly_used = round(
        sum(_req_days_in_year(r, year) for r in leaves if r["status"] == "approved"),
        2,
    )
    monthly_remaining = round(max(0.0, monthly_quota - monthly_used), 2)

    return {
        "month": month,
        "monthly_quota": monthly_quota,
        "monthly_used": monthly_used,
        "monthly_pending": monthly_pending,
        "monthly_remaining": monthly_remaining,
        "yearly_accrued": yearly_accrued,
        "yearly_used": yearly_used,
        "annual_leave_balance": current_user["annual_leave_balance"],
        "requests": leaves,
    }


@router.get("/my-schedule")
def my_schedule(
    start_date: str | None = None,
    end_date: str | None = None,
    current_user: dict = Depends(get_current_user),
):
    if not start_date:
        start_date = (vietnam_today() - timedelta(days=1)).isoformat()
    if not end_date:
        end_date = (vietnam_today() + timedelta(days=13)).isoformat()
    with get_db() as conn:
        rows = conn.execute(
            """
            SELECT sa.*, s.name AS shift_name, s.start_time, s.end_time
            FROM shift_assignments sa
            JOIN shifts s ON sa.shift_id = s.id
            WHERE sa.user_id = ? AND sa.work_date BETWEEN ? AND ?
            ORDER BY sa.work_date ASC
            """,
            (current_user["id"], start_date, end_date),
        ).fetchall()
    return {"start_date": start_date, "end_date": end_date, "items": [dict(r) for r in rows]}


async def evaluate_shift_reminders(target_user_id: int | None = None) -> list[dict]:
    now = vietnam_now()
    today_str = now.date().isoformat()
    yesterday_str = (now.date() - timedelta(days=1)).isoformat()
    pending_notifications: list[tuple[int, dict]] = []

    with get_db() as conn:
        if target_user_id is not None:
            users = conn.execute(
                "SELECT id, full_name, shift_id FROM users WHERE id = ? AND is_active = 1 AND role IN ('worker', 'leader')",
                (target_user_id,),
            ).fetchall()
        else:
            users = conn.execute(
                "SELECT id, full_name, shift_id FROM users WHERE is_active = 1 AND role IN ('worker', 'leader')"
            ).fetchall()

        for u in users:
            uid = u["id"]
            # 1) Check-in reminder: 0..10 minutes before today's shift start
            shift_today = get_effective_shift(conn, uid, today_str, u["shift_id"])
            if shift_today:
                log_today = conn.execute(
                    "SELECT check_in_at, status FROM attendance_logs WHERE user_id = ? AND work_date = ?",
                    (uid, today_str),
                ).fetchone()
                if not log_today or (not log_today["check_in_at"] and log_today["status"] != "on_leave"):
                    sh_start_t = datetime.strptime(shift_today["start_time"], "%H:%M").time()
                    sched_start = datetime.combine(now.date(), sh_start_t)
                    minutes_until = (sched_start - now).total_seconds() / 60.0
                    if 0 <= minutes_until <= 10:
                        cur = conn.execute(
                            "INSERT OR IGNORE INTO attendance_reminders (user_id, work_date, reminder_type) VALUES (?, ?, 'check_in_soon')",
                            (uid, today_str),
                        )
                        if cur.rowcount:
                            pending_notifications.append((
                                uid,
                                {
                                    "type": "shift_reminder",
                                    "reminder_type": "check_in_soon",
                                    "work_date": today_str,
                                    "shift_name": shift_today["name"],
                                    "message": f"Sắp đến giờ vào {shift_today['name']} ({shift_today['start_time']}). Hãy chấm công đúng giờ nhé!",
                                },
                            ))

            # 2) Missed checkout reminder: >= 30 minutes after shift end (today or yesterday overnight)
            for wd in (today_str, yesterday_str):
                open_log = conn.execute(
                    """
                    SELECT al.work_date, al.shift_id, al.check_in_at
                    FROM attendance_logs al
                    WHERE al.user_id = ? AND al.work_date = ?
                      AND al.check_in_at IS NOT NULL AND al.check_out_at IS NULL
                    """,
                    (uid, wd),
                ).fetchone()
                if not open_log:
                    continue
                sh = None
                if open_log["shift_id"]:
                    sh_row = conn.execute("SELECT * FROM shifts WHERE id = ?", (open_log["shift_id"],)).fetchone()
                    if sh_row:
                        sh = dict(sh_row)
                if not sh:
                    sh = get_effective_shift(conn, uid, wd, u["shift_id"])
                if not sh:
                    continue
                if wd == yesterday_str and not sh["is_overnight"]:
                    continue
                base_d = datetime.strptime(wd, "%Y-%m-%d").date()
                end_d = base_d + timedelta(days=1 if sh["is_overnight"] else 0)
                sh_end_t = datetime.strptime(sh["end_time"], "%H:%M").time()
                sched_end = datetime.combine(end_d, sh_end_t)
                minutes_since_end = (now - sched_end).total_seconds() / 60.0
                if minutes_since_end >= 30:
                    cur = conn.execute(
                        "INSERT OR IGNORE INTO attendance_reminders (user_id, work_date, reminder_type) VALUES (?, ?, 'missed_checkout')",
                        (uid, wd),
                    )
                    if cur.rowcount:
                        pending_notifications.append((
                            uid,
                            {
                                "type": "shift_reminder",
                                "reminder_type": "missed_checkout",
                                "work_date": wd,
                                "shift_name": sh["name"],
                                "message": f"Bạn đã qua giờ tan {sh['name']} ({sh['end_time']}) hơn 30 phút nhưng chưa chấm công ra ca. Vui lòng checkout ngay!",
                            },
                        ))

    sent = []
    for uid, payload in pending_notifications:
        await notify_user(uid, payload)
        sent.append(payload)
    return sent


@router.post("/reminders/check")
async def check_my_reminders(current_user: dict = Depends(get_current_user)):
    sent = await evaluate_shift_reminders(target_user_id=current_user["id"])
    return {"triggered": sent}
