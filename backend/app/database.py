from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterator

from .config import DB_PATH
from .utils import vietnam_today


def _legacy_sha256(password: str) -> str:
    salt = "tk_salt_2026"
    return hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1)
    return f"scrypt${salt}${derived.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    if password_hash.startswith("scrypt$"):
        parts = password_hash.split("$")
        if len(parts) != 3:
            return False
        _, salt, expected_hex = parts
        derived = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1)
        return hmac.compare_digest(derived.hex(), expected_hex)
    return hmac.compare_digest(_legacy_sha256(password), password_hash)


def needs_password_rehash(password_hash: str) -> bool:
    return not password_hash.startswith("scrypt$")


@contextmanager
def get_db(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or DB_PATH
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS teams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    leader_id INTEGER
);

CREATE TABLE IF NOT EXISTS shifts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    break_minutes INTEGER NOT NULL DEFAULT 60,
    is_overnight INTEGER NOT NULL DEFAULT 0,
    min_staff INTEGER NOT NULL DEFAULT 0,
    description TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS locations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    address TEXT DEFAULT '',
    latitude REAL NOT NULL,
    longitude REAL NOT NULL,
    radius_meters INTEGER NOT NULL DEFAULT 200,
    qr_secret TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name TEXT NOT NULL,
    employee_code TEXT NOT NULL UNIQUE,
    phone TEXT DEFAULT '',
    role TEXT NOT NULL CHECK(role IN ('worker', 'leader', 'admin')),
    team_id INTEGER REFERENCES teams(id) ON DELETE SET NULL,
    shift_id INTEGER REFERENCES shifts(id) ON DELETE SET NULL,
    annual_leave_balance REAL NOT NULL DEFAULT 12.0,
    device_id TEXT,
    pending_device_id TEXT,
    consent_accepted INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS holidays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    holiday_date TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    multiplier REAL NOT NULL DEFAULT 3.0
);

CREATE TABLE IF NOT EXISTS rules (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    late_grace_minutes INTEGER NOT NULL DEFAULT 10,
    early_leave_grace_minutes INTEGER NOT NULL DEFAULT 10,
    rounding_minutes INTEGER NOT NULL DEFAULT 15,
    ot_weekday_multiplier REAL NOT NULL DEFAULT 1.5,
    ot_weekend_multiplier REAL NOT NULL DEFAULT 2.0,
    ot_holiday_multiplier REAL NOT NULL DEFAULT 3.0,
    require_gps INTEGER NOT NULL DEFAULT 1,
    require_qr INTEGER NOT NULL DEFAULT 0,
    require_device_binding INTEGER NOT NULL DEFAULT 1,
    payroll_close_day INTEGER NOT NULL DEFAULT 1,
    payroll_pay_day INTEGER NOT NULL DEFAULT 5
);

CREATE TABLE IF NOT EXISTS shift_assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    work_date TEXT NOT NULL,
    shift_id INTEGER NOT NULL REFERENCES shifts(id) ON DELETE CASCADE,
    notes TEXT DEFAULT '',
    UNIQUE(user_id, work_date)
);

CREATE TABLE IF NOT EXISTS attendance_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    work_date TEXT NOT NULL,
    shift_id INTEGER REFERENCES shifts(id) ON DELETE SET NULL,
    location_id INTEGER REFERENCES locations(id) ON DELETE SET NULL,
    check_in_at TEXT,
    check_out_at TEXT,
    check_in_lat REAL,
    check_in_lng REAL,
    check_out_lat REAL,
    check_out_lng REAL,
    check_in_method TEXT DEFAULT 'gps',
    check_out_method TEXT,
    status TEXT NOT NULL DEFAULT 'present' CHECK(status IN ('present', 'late', 'early_leave', 'absent', 'on_leave')),
    late_minutes INTEGER NOT NULL DEFAULT 0,
    early_leave_minutes INTEGER NOT NULL DEFAULT 0,
    worked_hours REAL NOT NULL DEFAULT 0.0,
    overtime_hours REAL NOT NULL DEFAULT 0.0,
    proxy_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    proxy_reason TEXT DEFAULT '',
    is_leader_confirmed INTEGER NOT NULL DEFAULT 0,
    is_locked INTEGER NOT NULL DEFAULT 0,
    synced_offline INTEGER NOT NULL DEFAULT 0,
    offline_client_id TEXT,
    notes TEXT DEFAULT '',
    UNIQUE(user_id, work_date)
);

CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    request_type TEXT NOT NULL CHECK(request_type IN ('leave', 'overtime', 'missed_punch', 'device_change')),
    target_date TEXT NOT NULL,
    end_date TEXT,
    start_time TEXT,
    end_time TEXT,
    hours REAL DEFAULT 0.0,
    reason TEXT NOT NULL,
    new_device_id TEXT,
    status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'leader_approved', 'approved', 'rejected')),
    reviewer_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    review_note TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reviewed_at TEXT
);

CREATE TABLE IF NOT EXISTS monthly_locks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year_month TEXT NOT NULL UNIQUE,
    locked_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    locked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_locked INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS payroll_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    year_month TEXT NOT NULL,
    monthly_salary REAL NOT NULL DEFAULT 0,
    allowance REAL NOT NULL DEFAULT 0,
    deduction REAL NOT NULL DEFAULT 0,
    note TEXT NOT NULL DEFAULT '',
    updated_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, year_month)
);

CREATE TABLE IF NOT EXISTS payroll_periods (
    year_month TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft', 'pending_admin', 'closed')),
    closed_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    closed_at TEXT,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payroll_team_reviews (
    year_month TEXT NOT NULL,
    team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
    reviewed_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    reviewed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (year_month, team_id)
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    target_type TEXT NOT NULL,
    target_id TEXT DEFAULT '',
    details TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    notification_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_user_notifications_user_id_id ON user_notifications(user_id, id DESC);

CREATE TABLE IF NOT EXISTS announcements (
    announcement_date TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS payslip_confirmations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    year_month TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('confirmed', 'disputed', 'resolved')),
    note TEXT NOT NULL DEFAULT '',
    resolution_note TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_by_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    resolved_at TEXT,
    UNIQUE(user_id, year_month)
);

CREATE TABLE IF NOT EXISTS attendance_reminders (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    work_date TEXT NOT NULL,
    reminder_type TEXT NOT NULL CHECK(reminder_type IN ('check_in_soon', 'missed_checkout')),
    sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, work_date, reminder_type)
);

CREATE TABLE IF NOT EXISTS payroll_schedule_reminders (
    year_month TEXT NOT NULL,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reminder_type TEXT NOT NULL CHECK(reminder_type IN ('payroll_close_due', 'payroll_payday')),
    sent_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (year_month, user_id, reminder_type)
);
"""


def init_db(db_path: Path | None = None, seed: bool = True) -> None:
    with get_db(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        shift_columns = {row["name"] for row in conn.execute("PRAGMA table_info(shifts)").fetchall()}
        if "min_staff" not in shift_columns:
            conn.execute("ALTER TABLE shifts ADD COLUMN min_staff INTEGER NOT NULL DEFAULT 0")
        notification_columns = {row["name"] for row in conn.execute("PRAGMA table_info(user_notifications)").fetchall()}
        if "read_at" not in notification_columns:
            conn.execute("ALTER TABLE user_notifications ADD COLUMN read_at TEXT")
            conn.execute("UPDATE user_notifications SET read_at = created_at WHERE read_at IS NULL")
        payroll_columns = {row["name"] for row in conn.execute("PRAGMA table_info(payroll_records)").fetchall()}
        if "monthly_salary" not in payroll_columns:
            conn.execute("ALTER TABLE payroll_records ADD COLUMN monthly_salary REAL NOT NULL DEFAULT 0")
        attendance_columns = {row["name"] for row in conn.execute("PRAGMA table_info(attendance_logs)").fetchall()}
        if "synced_offline" not in attendance_columns:
            conn.execute("ALTER TABLE attendance_logs ADD COLUMN synced_offline INTEGER NOT NULL DEFAULT 0")
        if "offline_client_id" not in attendance_columns:
            conn.execute("ALTER TABLE attendance_logs ADD COLUMN offline_client_id TEXT")
        rules_columns = {row["name"] for row in conn.execute("PRAGMA table_info(rules)").fetchall()}
        if "payroll_close_day" not in rules_columns:
            conn.execute("ALTER TABLE rules ADD COLUMN payroll_close_day INTEGER NOT NULL DEFAULT 1")
        if "payroll_pay_day" not in rules_columns:
            conn.execute("ALTER TABLE rules ADD COLUMN payroll_pay_day INTEGER NOT NULL DEFAULT 5")
        if seed:
            _seed_if_empty(conn)


def _seed_if_empty(conn: sqlite3.Connection) -> None:
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if count > 0:
        return

    # Rules
    conn.execute(
        """
        INSERT INTO rules (
            id, late_grace_minutes, early_leave_grace_minutes, rounding_minutes,
            ot_weekday_multiplier, ot_weekend_multiplier, ot_holiday_multiplier,
            require_gps, require_qr, require_device_binding,
            payroll_close_day, payroll_pay_day
        ) VALUES (1, 10, 10, 15, 1.5, 2.0, 3.0, 1, 0, 1, 1, 5)
        """
    )

    # Shifts
    shifts = [
        ("Ca sáng", "08:00", "17:00", 60, 0, "Ca hành chính / sản xuất sáng (nghỉ trưa 60 phút)"),
        ("Ca chiều", "14:00", "22:00", 30, 0, "Ca chiều (nghỉ giữa ca 30 phút)"),
        ("Ca đêm", "22:00", "06:00", 30, 1, "Ca đêm qua ngày hôm sau"),
    ]
    conn.executemany(
        "INSERT INTO shifts (name, start_time, end_time, break_minutes, is_overnight, description) VALUES (?, ?, ?, ?, ?, ?)",
        shifts,
    )

    # Locations
    locations = [
        ("Xưởng Chính - Bình Dương", "KCN VSIP 1, Thuận An, Bình Dương", 10.9032, 106.7185, 250, secrets.token_hex(16)),
        ("Công trường Quận 9", "Khu Công Nghệ Cao, TP. Thủ Đức, TP.HCM", 10.8412, 106.8098, 300, secrets.token_hex(16)),
    ]
    conn.executemany(
        "INSERT INTO locations (name, address, latitude, longitude, radius_meters, qr_secret) VALUES (?, ?, ?, ?, ?, ?)",
        locations,
    )

    # Teams
    teams = [
        ("Tổ Cơ Khí A", "Tổ gia công và lắp ráp cơ khí"),
        ("Tổ Đóng Gói B", "Tổ hoàn thiện và đóng gói thành phẩm"),
    ]
    conn.executemany("INSERT INTO teams (name, description) VALUES (?, ?)", teams)

    # Users (password for all demo accounts: 123456)
    pw_hash = hash_password("123456")
    users = [
        ("admin", pw_hash, "Nguyễn Quản Trị", "NV001", "0901000001", "admin", None, 1, 15.0, "dev-admin-01", 1),
        ("leader1", pw_hash, "Trần Văn Hùng", "NV002", "0901000002", "leader", 1, 1, 12.0, "dev-leader-01", 1),
        ("leader2", pw_hash, "Lê Thị Mai", "NV003", "0901000003", "leader", 2, 1, 12.0, "dev-leader-02", 1),
        ("worker1", pw_hash, "Phạm Văn An", "CN001", "0902000001", "worker", 1, 1, 11.0, "dev-worker-01", 1),
        ("worker2", pw_hash, "Hoàng Thị Bình", "CN002", "0902000002", "worker", 1, 1, 12.0, "dev-worker-02", 1),
        ("worker3", pw_hash, "Đỗ Minh Cường", "CN003", "0902000003", "worker", 1, 2, 10.5, None, 1),
        ("worker4", pw_hash, "Vũ Thị Dung", "CN004", "0902000004", "worker", 2, 1, 12.0, "dev-worker-04", 1),
    ]
    conn.executemany(
        """
        INSERT INTO users (
            username, password_hash, full_name, employee_code, phone, role,
            team_id, shift_id, annual_leave_balance, device_id, consent_accepted
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        users,
    )

    # Link team leaders
    conn.execute("UPDATE teams SET leader_id = 2 WHERE id = 1")
    conn.execute("UPDATE teams SET leader_id = 3 WHERE id = 2")

    # Holidays
    year = vietnam_today().year
    holidays = [
        (f"{year}-01-01", "Tết Dương lịch", 3.0),
        (f"{year}-04-30", "Ngày Giải phóng miền Nam", 3.0),
        (f"{year}-05-01", "Ngày Quốc tế Lao động", 3.0),
        (f"{year}-09-02", "Ngày Quốc khánh", 3.0),
    ]
    conn.executemany("INSERT INTO holidays (holiday_date, name, multiplier) VALUES (?, ?, ?)", holidays)

    # Seed recent 5 days of attendance logs for demo visibility
    today = vietnam_today()
    for delta in range(1, 6):
        d = today - timedelta(days=delta)
        if d.weekday() == 6:  # Sunday
            continue
        d_str = d.isoformat()
        # worker1 present on time
        conn.execute(
            """
            INSERT INTO attendance_logs (
                user_id, work_date, shift_id, location_id, check_in_at, check_out_at,
                check_in_lat, check_in_lng, check_in_method, check_out_method,
                status, late_minutes, early_leave_minutes, worked_hours, overtime_hours, is_leader_confirmed
            ) VALUES (4, ?, 1, 1, ?, ?, 10.9032, 106.7185, 'gps', 'gps', 'present', 0, 0, 8.0, ?, 1)
            """,
            (d_str, f"{d_str}T07:55:00", f"{d_str}T17:30:00" if delta == 1 else f"{d_str}T17:00:00", 0.5 if delta == 1 else 0.0),
        )
        # worker2 slightly late on delta==2
        is_late = delta == 2
        conn.execute(
            """
            INSERT INTO attendance_logs (
                user_id, work_date, shift_id, location_id, check_in_at, check_out_at,
                check_in_lat, check_in_lng, check_in_method, check_out_method,
                status, late_minutes, early_leave_minutes, worked_hours, overtime_hours, is_leader_confirmed
            ) VALUES (5, ?, 1, 1, ?, ?, 10.9033, 106.7184, 'qr', 'qr', ?, ?, 0, 8.0, 0.0, 1)
            """,
            (
                d_str,
                f"{d_str}T08:18:00" if is_late else f"{d_str}T07:58:00",
                f"{d_str}T17:05:00",
                "late" if is_late else "present",
                18 if is_late else 0,
            ),
        )

    # Seed shift assignments for current week
    for offset in range(-1, 6):
        d_str = (today + timedelta(days=offset)).isoformat()
        for uid, sid in [(4, 1), (5, 1), (6, 2), (7, 1)]:
            conn.execute(
                "INSERT OR IGNORE INTO shift_assignments (user_id, work_date, shift_id, notes) VALUES (?, ?, ?, ?)",
                (uid, d_str, sid, "Lịch tuần mặc định"),
            )

    # Seed sample requests
    conn.execute(
        """
        INSERT INTO requests (user_id, request_type, target_date, end_date, hours, reason, status)
        VALUES (5, 'overtime', ?, ?, 2.0, 'Tăng ca hoàn thành đơn hàng gấp', 'pending')
        """,
        (today.isoformat(), today.isoformat()),
    )
    conn.execute(
        """
        INSERT INTO requests (user_id, request_type, target_date, end_date, hours, reason, status)
        VALUES (4, 'leave', ?, ?, 8.0, 'Xin nghỉ phép việc gia đình', 'pending')
        """,
        ((today + timedelta(days=2)).isoformat(), (today + timedelta(days=2)).isoformat()),
    )

    # Audit log entry
    conn.execute(
        "INSERT INTO audit_logs (actor_id, action, target_type, target_id, details) VALUES (1, 'SEED_INIT', 'system', '1', 'Khởi tạo dữ liệu mẫu hệ thống chấm công')"
    )
