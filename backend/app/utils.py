from __future__ import annotations

import hashlib
import hmac
import math
import sqlite3
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .config import QR_ROTATION_SECONDS

VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def vietnam_now() -> datetime:
    """Business clock used by attendance and payroll (Vietnam local time)."""
    return datetime.now(VIETNAM_TZ).replace(tzinfo=None)


def vietnam_today() -> date:
    return datetime.now(VIETNAM_TZ).date()


def haversine_meters(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate distance in meters between two GPS coordinates."""
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def generate_qr_token(location_id: int, qr_secret: str, offset_steps: int = 0) -> tuple[str, int]:
    """Generate a time-based rotating QR token valid for QR_ROTATION_SECONDS."""
    now_ts = int(time.time())
    step = (now_ts // QR_ROTATION_SECONDS) + offset_steps
    msg = f"{location_id}:{step}".encode("utf-8")
    sig = hmac.new(qr_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:12].upper()
    token = f"TK-{location_id}-{step}-{sig}"
    expires_in = QR_ROTATION_SECONDS - (now_ts % QR_ROTATION_SECONDS)
    return token, expires_in


def verify_qr_token(location_id: int, qr_secret: str, token: str) -> bool:
    """Verify current or immediately previous QR step (to allow clock/scan boundary tolerance)."""
    cleaned = token.strip().upper()
    for offset in (0, -1):
        expected, _ = generate_qr_token(location_id, qr_secret, offset_steps=offset)
        if hmac.compare_digest(cleaned, expected):
            return True
    return False


def round_hours(hours: float, rounding_minutes: int) -> float:
    if rounding_minutes <= 0:
        return round(hours, 2)
    step = rounding_minutes / 60.0
    return round(round(hours / step) * step, 2)


def compute_attendance_metrics(
    work_date: str,
    check_in_iso: str,
    check_out_iso: str | None,
    shift_start: str,
    shift_end: str,
    break_minutes: int,
    is_overnight: bool,
    late_grace_minutes: int,
    early_leave_grace_minutes: int,
    rounding_minutes: int,
) -> dict:
    ci_dt = datetime.fromisoformat(check_in_iso)
    base_date = datetime.strptime(work_date, "%Y-%m-%d").date()
    sh_start_t = datetime.strptime(shift_start, "%H:%M").time()
    sh_end_t = datetime.strptime(shift_end, "%H:%M").time()

    sched_start = datetime.combine(base_date, sh_start_t)
    sched_end = datetime.combine(base_date + timedelta(days=1 if is_overnight else 0), sh_end_t)

    late_diff = int((ci_dt - sched_start).total_seconds() // 60)
    late_minutes = late_diff if late_diff > late_grace_minutes else 0

    early_leave_minutes = 0
    worked_hours = 0.0
    overtime_hours = 0.0

    if check_out_iso:
        co_dt = datetime.fromisoformat(check_out_iso)
        early_diff = int((sched_end - co_dt).total_seconds() // 60)
        early_leave_minutes = early_diff if early_diff > early_leave_grace_minutes else 0

        raw_minutes = max(0.0, (co_dt - ci_dt).total_seconds() / 60.0)
        net_minutes = max(0.0, raw_minutes - (break_minutes if raw_minutes > 240 else 0))
        worked_hours = round_hours(net_minutes / 60.0, rounding_minutes)

        sched_net_hours = max(0.0, ((sched_end - sched_start).total_seconds() / 60.0 - break_minutes) / 60.0)
        if worked_hours > sched_net_hours:
            overtime_hours = round_hours(worked_hours - sched_net_hours, rounding_minutes)

    status = "present"
    if late_minutes > 0:
        status = "late"
    elif early_leave_minutes > 0:
        status = "early_leave"

    return {
        "status": status,
        "late_minutes": late_minutes,
        "early_leave_minutes": early_leave_minutes,
        "worked_hours": worked_hours,
        "overtime_hours": overtime_hours,
    }


def write_audit(
    conn: sqlite3.Connection,
    actor_id: int | None,
    action: str,
    target_type: str,
    target_id: str | int = "",
    details: str = "",
) -> None:
    conn.execute(
        "INSERT INTO audit_logs (actor_id, action, target_type, target_id, details) VALUES (?, ?, ?, ?, ?)",
        (actor_id, action, target_type, str(target_id), details),
    )


def get_effective_shift(conn: sqlite3.Connection, user_id: int, work_date: str, default_shift_id: int | None) -> dict | None:
    row = conn.execute(
        """
        SELECT s.* FROM shift_assignments sa
        JOIN shifts s ON sa.shift_id = s.id
        WHERE sa.user_id = ? AND sa.work_date = ?
        """,
        (user_id, work_date),
    ).fetchone()
    if row:
        return dict(row)
    if default_shift_id:
        row = conn.execute("SELECT * FROM shifts WHERE id = ?", (default_shift_id,)).fetchone()
        if row:
            return dict(row)
    row = conn.execute("SELECT * FROM shifts ORDER BY id LIMIT 1").fetchone()
    return dict(row) if row else None


def get_period_lock_reason(conn: sqlite3.Connection, year_month: str) -> str | None:
    period = conn.execute(
        "SELECT status FROM payroll_periods WHERE year_month = ?",
        (year_month,),
    ).fetchone()
    if period and period["status"] == "closed":
        return f"Kỳ lương tháng {year_month} đã chốt; Admin cần mở lại kỳ lương kèm lý do trước khi chỉnh sửa"
    lock = conn.execute(
        "SELECT is_locked FROM monthly_locks WHERE year_month = ?",
        (year_month,),
    ).fetchone()
    if lock and lock["is_locked"]:
        return f"Bảng công tháng {year_month} đã khóa"
    return None
