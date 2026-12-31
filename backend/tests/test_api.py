from __future__ import annotations

import os
import asyncio
from datetime import datetime, timedelta
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch):
    db_file = tmp_path / "test_timekeeping.db"
    monkeypatch.setenv("TIMEKEEPING_DB_PATH", str(db_file))
    import importlib
    from app import config, database, main

    importlib.reload(config)
    importlib.reload(database)
    importlib.reload(main)

    database.init_db(db_file, seed=True)
    with TestClient(main.app) as c:
        yield c


def _login(client: TestClient, username: str, password: str = "123456", device_id: str | None = None):
    res = client.post(
        "/api/auth/login",
        json={"username": username, "password": password, "device_id": device_id},
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_health(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_worker_gps_and_qr_punch_flow(client: TestClient):
    print("🚀 ~ test_worker_gps_and_qr_punch_flow ~ client:", client)
    login_data = _login(client, "worker1", device_id="dev-worker-01")
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}

    # Check today status
    today = client.get("/api/attendance/today", headers=headers)
    assert today.status_code == 200
    assert today.json()["log"] is None

    # Out-of-range GPS fails
    bad_gps = client.post(
        "/api/attendance/punch",
        headers=headers,
        json={
            "action": "check_in",
            "method": "gps",
            "location_id": 1,
            "latitude": 11.5,
            "longitude": 107.5,
            "device_id": "dev-worker-01",
        },
    )
    assert bad_gps.status_code == 400

    # Valid GPS check-in
    ok_in = client.post(
        "/api/attendance/punch",
        headers=headers,
        json={
            "action": "check_in",
            "method": "gps",
            "location_id": 1,
            "latitude": 10.9032,
            "longitude": 106.7185,
            "device_id": "dev-worker-01",
        },
    )
    assert ok_in.status_code == 200
    assert ok_in.json()["log"]["check_in_at"] is not None

    # Worker cannot fetch dynamic QR token directly
    qr_forbidden = client.get("/api/attendance/qr/1", headers=headers)
    assert qr_forbidden.status_code == 403

    # Admin/kiosk fetches dynamic QR token for check-out
    admin = _login(client, "admin")
    qr_res = client.get("/api/attendance/qr/1", headers={"Authorization": f"Bearer {admin['access_token']}"})
    assert qr_res.status_code == 200
    qr_token = qr_res.json()["qr_token"]

    ok_out = client.post(
        "/api/attendance/punch",
        headers=headers,
        json={
            "action": "check_out",
            "method": "qr",
            "location_id": 1,
            "qr_token": qr_token,
            "device_id": "dev-worker-01",
        },
    )
    assert ok_out.status_code == 200
    assert ok_out.json()["log"]["check_out_at"] is not None


def test_device_binding_blocks_mismatched_device_on_punch(client: TestClient):
    login_data = _login(client, "worker1", device_id="new-unknown-phone")
    assert login_data["device_mismatch"] is True
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    res = client.post(
        "/api/attendance/punch",
        headers=headers,
        json={
            "action": "check_in",
            "method": "gps",
            "location_id": 1,
            "latitude": 10.9032,
            "longitude": 106.7185,
            "device_id": "new-unknown-phone",
        },
    )
    assert res.status_code == 403


def test_second_check_in_is_rejected_without_duplicate_log(client: TestClient):
    worker = _login(client, "worker1")
    headers = {"Authorization": f"Bearer {worker['access_token']}"}
    payload = {"action": "check_in", "method": "gps", "location_id": 1, "latitude": 10.9032, "longitude": 106.7185}
    first = client.post("/api/attendance/punch", headers=headers, json=payload)
    second = client.post("/api/attendance/punch", headers=headers, json=payload)
    assert first.status_code == 200
    assert second.status_code == 400
    assert "đã chấm công vào" in second.json()["detail"]


def test_leader_proxy_punch_and_approve_request(client: TestClient):
    leader = _login(client, "leader1")
    l_headers = {"Authorization": f"Bearer {leader['access_token']}"}

    # Proxy punch for worker3 (id=6, no phone)
    proxy_res = client.post(
        "/api/leader/proxy-punch",
        headers=l_headers,
        json={
            "user_id": 6,
            "action": "check_in",
            "punch_time": "08:05",
            "reason": "Công nhân quên điện thoại ở nhà",
        },
    )
    assert proxy_res.status_code == 200

    # Confirm day
    confirm_res = client.post(
        "/api/leader/confirm-day",
        headers=l_headers,
        json={"work_date": date.today().isoformat()},
    )
    assert confirm_res.status_code == 200

    # Approve pending request
    reqs = client.get("/api/requests", headers=l_headers).json()
    pending = [r for r in reqs if r["status"] == "pending"]
    assert len(pending) >= 1
    rev = client.post(
        f"/api/requests/{pending[0]['id']}/review",
        headers=l_headers,
        json={"status": "approved", "review_note": "Đồng ý"},
    )
    assert rev.status_code == 200
    expected_status = "leader_approved" if pending[0]["request_type"] == "leave" else "approved"
    assert rev.json()["status"] == expected_status


def test_admin_timesheet_lock_and_excel_export(client: TestClient):
    admin = _login(client, "admin")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    month = date.today().strftime("%Y-%m")

    ts = client.get(f"/api/admin/timesheet?month={month}", headers=a_headers)
    assert ts.status_code == 200
    assert len(ts.json()["rows"]) >= 4

    excel = client.get(f"/api/admin/export-excel?month={month}", headers=a_headers)
    assert excel.status_code == 200
    assert "spreadsheetml" in excel.headers["content-type"]
    assert len(excel.content) > 1000

    lock = client.post("/api/admin/lock-month", headers=a_headers, json={"year_month": month})
    assert lock.status_code == 200


def test_register_new_account(client: TestClient):
    opts = client.get("/api/auth/register-options")
    assert opts.status_code == 200
    assert len(opts.json()["teams"]) >= 2
    assert len(opts.json()["shifts"]) >= 3

    reg = client.post(
        "/api/auth/register",
        json={
            "username": "new_worker_99",
            "password": "secret",
            "full_name": "Nguyễn Văn Mới",
            "phone": "0909999999",
            "role": "worker",
            "team_id": 1,
            "shift_id": 1,
            "device_id": "dev-new-99",
            "consent_accepted": True,
        },
    )
    assert reg.status_code == 201, reg.text
    data = reg.json()
    assert data["user"]["username"] == "0909999999"
    assert data["user"]["employee_code"].startswith("CN")
    assert data["access_token"]

    # Duplicate username rejected
    dup = client.post(
        "/api/auth/register",
        json={
            "username": "new_worker_99",
            "password": "secret",
            "full_name": "Trùng Tên",
            "phone": "0909999999",
        },
    )
    assert dup.status_code == 400


def test_overnight_check_out_updates_previous_work_date(client: TestClient, monkeypatch):
    from app.routers import attendance

    login_data = _login(client, "worker1")
    headers = {"Authorization": f"Bearer {login_data['access_token']}"}
    from app.database import get_db
    with get_db() as conn:
        conn.execute("UPDATE shifts SET start_time='22:00', end_time='06:00', is_overnight=1, break_minutes=0 WHERE id=1")

    monkeypatch.setattr(attendance, "vietnam_now", lambda: datetime(2031, 1, 5, 22, 0))
    check_in = client.post("/api/attendance/punch", headers=headers, json={
        "action": "check_in", "method": "gps", "location_id": 1,
        "latitude": 10.9032, "longitude": 106.7185,
    })
    assert check_in.status_code == 200, check_in.text
    assert check_in.json()["log"]["work_date"] == "2031-01-05"

    monkeypatch.setattr(attendance, "vietnam_now", lambda: datetime(2031, 1, 6, 6, 0))
    check_out = client.post("/api/attendance/punch", headers=headers, json={
        "action": "check_out", "method": "gps", "location_id": 1,
        "latitude": 10.9032, "longitude": 106.7185,
    })
    assert check_out.status_code == 200, check_out.text
    assert check_out.json()["log"]["work_date"] == "2031-01-05"
    assert check_out.json()["log"]["worked_hours"] == 8


def test_overlapping_leave_request_is_blocked_but_rejected_can_resubmit(client: TestClient):
    worker = _login(client, "worker1")
    headers = {"Authorization": f"Bearer {worker['access_token']}"}
    payload = {"request_type": "leave", "target_date": "2032-02-10", "end_date": "2032-02-12", "reason": "Xin nghỉ nhiều ngày"}
    created = client.post("/api/requests", headers=headers, json=payload)
    assert created.status_code == 200
    duplicate = client.post("/api/requests", headers=headers, json={**payload, "target_date": "2032-02-12", "end_date": "2032-02-13"})
    assert duplicate.status_code == 409

    leader = _login(client, "leader1")
    l_headers = {"Authorization": f"Bearer {leader['access_token']}"}
    rejected = client.post(f"/api/requests/{created.json()['id']}/review", headers=l_headers, json={"status": "rejected", "review_note": "Không đủ người"})
    assert rejected.status_code == 200
    retry = client.post("/api/requests", headers=headers, json=payload)
    assert retry.status_code == 200


def test_leave_range_is_written_per_day_and_counted_across_months(client: TestClient):
    worker = _login(client, "worker1")
    headers = {"Authorization": f"Bearer {worker['access_token']}"}
    created = client.post("/api/requests", headers=headers, json={
        "request_type": "leave", "target_date": "2033-12-30", "end_date": "2034-01-02", "reason": "Nghỉ theo kế hoạch",
    })
    assert created.status_code == 200
    request_id = created.json()["id"]
    leader = _login(client, "leader1")
    admin = _login(client, "admin")
    for token in (leader["access_token"], admin["access_token"]):
        reviewed = client.post(f"/api/requests/{request_id}/review", headers={"Authorization": f"Bearer {token}"}, json={"status": "approved"})
        assert reviewed.status_code == 200, reviewed.text
    dec = client.get("/api/payroll/me?month=2033-12", headers=headers).json()["payslip"]
    jan = client.get("/api/payroll/me?month=2034-01", headers=headers).json()["payslip"]
    assert dec["paid_leave_hours"] == 16
    assert jan["paid_leave_hours"] == 16


def test_unassigned_leader_cannot_get_unscoped_team_data(client: TestClient):
    from app.database import get_db
    with get_db() as conn:
        conn.execute("UPDATE users SET team_id = NULL WHERE username = 'leader1'")
    leader = _login(client, "leader1")
    headers = {"Authorization": f"Bearer {leader['access_token']}"}
    assert client.get("/api/leader/team-status", headers=headers).status_code == 403
    assert client.post("/api/leader/confirm-day", headers=headers, json={"work_date": "2035-01-01"}).status_code == 403


def test_notification_history_is_user_scoped_and_persistent(client: TestClient):
    from app.routers.notifications import notify_user
    worker = _login(client, "worker1")
    asyncio.run(notify_user(worker["user"]["id"], {"type": "request_reviewed", "message": "Đơn đã duyệt", "status": "approved"}))
    own = client.get("/api/notifications", headers={"Authorization": f"Bearer {worker['access_token']}"})
    other = _login(client, "worker2")
    theirs = client.get("/api/notifications", headers={"Authorization": f"Bearer {other['access_token']}"})
    assert own.status_code == 200 and len(own.json()) == 1
    assert own.json()[0]["message"] == "Đơn đã duyệt"
    assert theirs.status_code == 200 and theirs.json() == []


def test_payroll_applies_holiday_and_overtime_multiplier(client: TestClient):
    from app.database import get_db
    admin = _login(client, "admin")
    worker = _login(client, "worker1")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}
    month = "2036-04"
    holiday = "2036-04-30"
    assert client.post("/api/admin/holidays", headers=a_headers, json={"holiday_date": holiday, "name": "Ngày lễ kiểm thử", "multiplier": 3}).status_code == 200
    updated = client.put("/api/payroll/4?month=" + month, headers=a_headers, json={"monthly_salary": 9000000, "allowance": 0, "deduction": 0, "note": ""})
    assert updated.status_code == 200, updated.text
    with get_db() as conn:
        conn.execute("""INSERT INTO attendance_logs (user_id, work_date, shift_id, location_id, check_in_at, check_out_at, status, worked_hours, overtime_hours)
                        VALUES (4, ?, 1, 1, ?, ?, 'present', 10, 2)""", (holiday, f"{holiday}T08:00:00", f"{holiday}T18:00:00"))
    payslip = client.get("/api/payroll/me?month=" + month, headers=w_headers).json()["payslip"]
    assert payslip["premium_pay"] == 9000000 / 208 * 20, payslip
    assert payslip["total_salary"] == 9000000 / 208 * 30


def test_payroll_close_blocks_edits_until_reopened_with_reason(client: TestClient):
    admin = _login(client, "admin")
    leader_a = _login(client, "leader1")
    leader_b = _login(client, "leader2")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    month = "2037-08"
    for leader in (leader_a, leader_b):
        reviewed = client.post(f"/api/payroll/review-team?month={month}", headers={"Authorization": f"Bearer {leader['access_token']}"}, json={})
        assert reviewed.status_code == 200
    assert client.post(f"/api/payroll/close?month={month}", headers=a_headers, json={}).status_code == 200
    payload = {"monthly_salary": 8000000, "allowance": 0, "deduction": 0, "note": ""}
    assert client.put(f"/api/payroll/4?month={month}", headers=a_headers, json=payload).status_code == 403
    assert client.post(f"/api/payroll/reopen?month={month}", headers=a_headers, json={"reason": " "}).status_code == 422
    assert client.post(f"/api/payroll/reopen?month={month}", headers=a_headers, json={"reason": "Điều chỉnh sai công"}).status_code == 200
    assert client.put(f"/api/payroll/4?month={month}", headers=a_headers, json=payload).status_code == 200


def test_schedule_coverage_reports_a_day_with_no_assignments(client: TestClient):
    from app.database import get_db
    leader = _login(client, "leader1")
    headers = {"Authorization": f"Bearer {leader['access_token']}"}
    with get_db() as conn:
        conn.execute("UPDATE shifts SET min_staff=2 WHERE id=1")
    response = client.get("/api/leader/schedule/coverage?start_date=2040-05-01&end_date=2040-05-01", headers=headers)
    assert response.status_code == 200
    assert response.json()["shortages"] == [{"work_date": "2040-05-01", "shift_name": "Ca sáng", "assigned": 0, "min_staff": 2}]


def test_repeating_same_schedule_does_not_create_duplicate_rows_or_audit(client: TestClient):
    from app.database import get_db

    leader = _login(client, "leader1")
    headers = {"Authorization": f"Bearer {leader['access_token']}"}
    payload = {
        "user_id": 4,
        "start_date": "2040-06-01",
        "end_date": "2040-06-03",
        "shift_id": 1,
        "notes": "Lịch tuần mặc định",
    }

    first = client.post("/api/leader/schedule", headers=headers, json=payload)
    second = client.post("/api/leader/schedule", headers=headers, json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["changed_days"] == 3
    assert second.status_code == 200, second.text
    assert second.json()["changed_days"] == 0

    with get_db() as conn:
        assignment_count = conn.execute(
            "SELECT COUNT(*) FROM shift_assignments WHERE user_id = 4 AND work_date BETWEEN '2040-06-01' AND '2040-06-03'"
        ).fetchone()[0]
        audit_count = conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE action = 'ASSIGN_SHIFT' AND target_type = 'shift_assignment' AND target_id LIKE '4:2040-06-%'"
        ).fetchone()[0]
    assert assignment_count == 3
    assert audit_count == 3


def test_admin_announcement_is_visible_to_workers_and_leaders_on_its_date(client: TestClient):
    from app.utils import vietnam_today

    today = vietnam_today().isoformat()
    admin = _login(client, "admin")
    leader = _login(client, "leader1")
    worker = _login(client, "worker1", device_id="dev-worker-01")
    admin_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    leader_headers = {"Authorization": f"Bearer {leader['access_token']}"}
    worker_headers = {"Authorization": f"Bearer {worker['access_token']}"}
    payload = {"announcement_date": today, "title": "Thông báo lịch nghỉ", "message": "Toàn thể nhân viên nghỉ lễ."}

    saved = client.put("/api/admin/announcements", headers=admin_headers, json=payload)
    assert saved.status_code == 200, saved.text
    assert client.get("/api/announcements/today", headers=leader_headers).json()["title"] == payload["title"]
    assert client.get("/api/announcements/today", headers=worker_headers).json()["message"] == payload["message"]
    assert client.get("/api/announcements/today", headers=admin_headers).json() is None
    assert client.put("/api/admin/announcements", headers=worker_headers, json=payload).status_code == 403


def test_notification_bell_marks_only_current_users_items_as_read(client: TestClient):
    import json
    from app.database import get_db

    worker = _login(client, "worker1", device_id="dev-worker-01")
    headers = {"Authorization": f"Bearer {worker['access_token']}"}
    with get_db() as conn:
        conn.execute(
            "INSERT INTO user_notifications (user_id, notification_type, payload_json) VALUES (4, 'system', ?)",
            (json.dumps({"type": "system", "message": "Có thông báo mới"}),),
        )

    unread = client.get("/api/notifications", headers=headers)
    assert unread.status_code == 200
    assert unread.json()[0]["is_read"] is False
    assert client.post("/api/notifications/read", headers=headers, json={}).status_code == 200
    read = client.get("/api/notifications", headers=headers)
    assert read.json()[0]["is_read"] is True


def test_monthly_leave_quota_calculation(client: TestClient):
    worker = _login(client, "worker1", device_id="dev-worker-01")
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}
    leader = _login(client, "leader1")
    l_headers = {"Authorization": f"Bearer {leader['access_token']}"}
    admin = _login(client, "admin")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    month = date.today().strftime("%Y-%m")
    before = client.get(f"/api/attendance/leave-summary?month={month}", headers=w_headers)
    assert before.status_code == 200
    assert before.json()["monthly_quota"] == 1.0
    assert before.json()["monthly_used"] == 0.0
    assert before.json()["monthly_remaining"] == 1.0

    # Request half day off (4h = 0.5 day)
    req = client.post(
        "/api/requests",
        headers=w_headers,
        json={
            "request_type": "leave",
            "target_date": date.today().isoformat(),
            "hours": 4.0,
            "reason": "Xin nghỉ nửa ngày việc riêng",
        },
    )
    assert req.status_code == 200
    req_id = req.json()["id"]

    # Admin cannot skip leader approval
    skip = client.post(
        f"/api/requests/{req_id}/review",
        headers=a_headers,
        json={"status": "approved", "review_note": "Skip"},
    )
    assert skip.status_code == 400

    # Leader approves -> status becomes leader_approved, not counted as used yet
    rev_leader = client.post(
        f"/api/requests/{req_id}/review",
        headers=l_headers,
        json={"status": "approved", "review_note": "Nhóm trưởng đồng ý"},
    )
    assert rev_leader.status_code == 200
    assert rev_leader.json()["status"] == "leader_approved"

    mid = client.get(f"/api/attendance/leave-summary?month={month}", headers=w_headers)
    assert mid.json()["monthly_used"] == 0.0

    # Admin approves -> status becomes approved, counted as 0.5 day used
    rev_admin = client.post(
        f"/api/requests/{req_id}/review",
        headers=a_headers,
        json={"status": "approved", "review_note": "Admin duyệt cuối"},
    )
    assert rev_admin.status_code == 200
    assert rev_admin.json()["status"] == "approved"

    after = client.get(f"/api/attendance/leave-summary?month={month}", headers=w_headers)
    assert after.status_code == 200
    assert after.json()["monthly_used"] == 0.5
    assert after.json()["monthly_remaining"] == 0.5

    # Rejected leave request -> fail, does not consume quota
    req2 = client.post(
        "/api/requests",
        headers=w_headers,
        json={
            "request_type": "leave",
            "target_date": (date.today() + timedelta(days=1)).isoformat(),
            "hours": 8.0,
            "reason": "Xin nghỉ thêm",
        },
    )
    req2_id = req2.json()["id"]
    rej = client.post(
        f"/api/requests/{req2_id}/review",
        headers=l_headers,
        json={"status": "rejected", "review_note": "Thiếu người"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"
    after2 = client.get(f"/api/attendance/leave-summary?month={month}", headers=w_headers)
    assert after2.json()["monthly_used"] == 0.5


def test_admin_on_shift_dashboard(client: TestClient):
    worker = _login(client, "worker1", device_id="dev-worker-01")
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}
    admin = _login(client, "admin")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    # worker1 punches in -> should appear as on_shift
    punch_in = client.post(
        "/api/attendance/punch",
        headers=w_headers,
        json={
            "action": "check_in",
            "method": "gps",
            "location_id": 1,
            "latitude": 10.9032,
            "longitude": 106.7185,
            "device_id": "dev-worker-01",
        },
    )
    assert punch_in.status_code == 200

    dash = client.get("/api/admin/on-shift-dashboard", headers=a_headers)
    assert dash.status_code == 200
    body = dash.json()
    assert body["summary"]["on_shift_count"] >= 1
    w1 = [e for e in body["employees"] if e["employee_code"] == "CN001"][0]
    assert w1["shift_state"] == "on_shift"


def test_register_cannot_escalate_to_leader(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={
            "password": "secret",
            "full_name": "Try Leader",
            "phone": "0908887766",
            "role": "leader",
        },
    )
    assert reg.status_code == 422


def test_legacy_sha256_password_rehashes_to_scrypt(client: TestClient):
    from app.database import _legacy_sha256, get_db

    with get_db() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE username = 'worker2'",
            (_legacy_sha256("123456"),),
        )
    login_data = _login(client, "worker2", device_id="dev-worker-02")
    assert login_data["access_token"]
    with get_db() as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE username = 'worker2'").fetchone()["password_hash"]
    assert stored.startswith("scrypt$")


def test_request_notifies_leader_and_admin_cancel_refunds_leave(client: TestClient):
    worker = _login(client, "worker1", device_id="dev-worker-01")
    leader = _login(client, "leader1")
    admin = _login(client, "admin")
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}
    l_headers = {"Authorization": f"Bearer {leader['access_token']}"}
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}

    bal_before = worker["user"]["annual_leave_balance"]
    created = client.post(
        "/api/requests",
        headers=w_headers,
        json={"request_type": "leave", "target_date": "2038-03-10", "hours": 8.0, "reason": "Nghỉ việc gia đình"},
    )
    assert created.status_code == 200
    req_id = created.json()["id"]

    # Leader receives request_created notification
    leader_notifs = client.get("/api/notifications", headers=l_headers).json()
    assert any(n["type"] == "request_created" and n.get("request_id") == req_id for n in leader_notifs)

    # Approve 2-step
    assert client.post(f"/api/requests/{req_id}/review", headers=l_headers, json={"status": "approved"}).status_code == 200
    assert client.post(f"/api/requests/{req_id}/review", headers=a_headers, json={"status": "approved"}).status_code == 200
    bal_after = client.get("/api/auth/me", headers=w_headers).json()["annual_leave_balance"]
    assert bal_after == round(bal_before - 1.0, 2)

    # Admin cancels approved leave -> refunds 1.0 day
    cancelled = client.post(f"/api/requests/{req_id}/cancel", headers=a_headers, json={})
    assert cancelled.status_code == 200
    assert cancelled.json()["refunded_days"] == 1.0
    bal_refunded = client.get("/api/auth/me", headers=w_headers).json()["annual_leave_balance"]
    assert bal_refunded == bal_before


def test_closed_payroll_blocks_proxy_and_unlock_until_reopened(client: TestClient):
    admin = _login(client, "admin")
    leader_a = _login(client, "leader1")
    leader_b = _login(client, "leader2")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    la_headers = {"Authorization": f"Bearer {leader_a['access_token']}"}
    month = "2039-06"
    for leader in (leader_a, leader_b):
        assert client.post(
            f"/api/payroll/review-team?month={month}",
            headers={"Authorization": f"Bearer {leader['access_token']}"},
            json={},
        ).status_code == 200
    assert client.post(f"/api/payroll/close?month={month}", headers=a_headers, json={}).status_code == 200

    # Unlocking monthly_locks directly is blocked while payroll is closed
    assert client.post("/api/admin/unlock-month", headers=a_headers, json={"year_month": month}).status_code == 400

    # Proxy punch in closed month is blocked
    assert client.post(
        "/api/leader/proxy-punch",
        headers=la_headers,
        json={"user_id": 6, "action": "check_in", "work_date": f"{month}-05", "punch_time": "08:00", "reason": "Quên chấm"},
    ).status_code == 400

    # Export payroll Excel works
    excel = client.get(f"/api/payroll/export-excel?month={month}", headers=a_headers)
    assert excel.status_code == 200
    assert "spreadsheetml" in excel.headers["content-type"]

    # Leader is included in payroll and can view own payslip
    leader_slip = client.get(f"/api/payroll/me?month={month}", headers=la_headers)
    assert leader_slip.status_code == 200
    assert leader_slip.json()["payslip"]["employee_code"] == "NV002"


def test_admin_reset_password(client: TestClient):
    admin = _login(client, "admin")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    res = client.post("/api/admin/employees/4/reset-password", headers=a_headers, json={"new_password": "newpass123"})
    assert res.status_code == 200
    assert _login(client, "worker1", password="newpass123", device_id="dev-worker-01")["access_token"]


def test_payslip_confirmation_and_dispute_resolution_flow(client: TestClient):
    admin = _login(client, "admin")
    leader_a = _login(client, "leader1")
    leader_b = _login(client, "leader2")
    worker = _login(client, "worker1", device_id="dev-worker-01")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}
    month = "2041-03"

    # Cannot confirm before payroll period is closed
    not_closed = client.post(
        f"/api/payroll/me/confirm?month={month}",
        headers=w_headers,
        json={"status": "confirmed", "note": ""},
    )
    assert not_closed.status_code == 400

    for leader in (leader_a, leader_b):
        assert client.post(
            f"/api/payroll/review-team?month={month}",
            headers={"Authorization": f"Bearer {leader['access_token']}"},
            json={},
        ).status_code == 200
    assert client.post(f"/api/payroll/close?month={month}", headers=a_headers, json={}).status_code == 200

    # Dispute notifies admin
    dispute = client.post(
        f"/api/payroll/me/confirm?month={month}",
        headers=w_headers,
        json={"status": "disputed", "note": "Thiếu 2 giờ tăng ca ngày 15"},
    )
    assert dispute.status_code == 200
    assert dispute.json()["payslip"]["confirmation_status"] == "disputed"

    admin_notifs = client.get("/api/notifications", headers=a_headers).json()
    assert any(n["type"] == "payslip_disputed" for n in admin_notifs)

    # Admin resolves dispute -> notifies worker
    resolved = client.post(
        f"/api/payroll/4/resolve-dispute?month={month}",
        headers=a_headers,
        json={"resolution_note": "Đã kiểm tra và bổ sung phụ cấp OT"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["row"]["confirmation_status"] == "resolved"

    worker_notifs = client.get("/api/notifications", headers=w_headers).json()
    assert any(n["type"] == "payslip_resolved" for n in worker_notifs)

    # Worker confirms correct
    confirmed = client.post(
        f"/api/payroll/me/confirm?month={month}",
        headers=w_headers,
        json={"status": "confirmed", "note": ""},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["payslip"]["confirmation_status"] == "confirmed"


def test_shift_reminders_before_start_and_missed_checkout(client: TestClient, monkeypatch):
    from app.routers import attendance
    from app.database import get_db

    worker = _login(client, "worker1", device_id="dev-worker-01")
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}

    # 1) 8 minutes before 08:00 shift start -> triggers check_in_soon once
    monkeypatch.setattr(attendance, "vietnam_now", lambda: datetime(2042, 4, 10, 7, 52))
    first = client.post("/api/attendance/reminders/check", headers=w_headers, json={})
    assert first.status_code == 200
    assert len(first.json()["triggered"]) == 1
    assert first.json()["triggered"][0]["reminder_type"] == "check_in_soon"

    # Dedup on second check
    second = client.post("/api/attendance/reminders/check", headers=w_headers, json={})
    assert second.status_code == 200
    assert second.json()["triggered"] == []

    # 2) Worker checked in, then 35 minutes after 17:00 end without checkout -> missed_checkout
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO attendance_logs (user_id, work_date, shift_id, location_id, check_in_at, status)
            VALUES (4, '2042-04-10', 1, 1, '2042-04-10T07:58:00', 'present')
            """
        )
    monkeypatch.setattr(attendance, "vietnam_now", lambda: datetime(2042, 4, 10, 17, 35))
    third = client.post("/api/attendance/reminders/check", headers=w_headers, json={})
    assert third.status_code == 200
    assert len(third.json()["triggered"]) == 1
    assert third.json()["triggered"][0]["reminder_type"] == "missed_checkout"


def test_offline_punch_sync_preserves_timestamp_sets_flag_and_is_idempotent(client: TestClient, monkeypatch):
    from app.routers import attendance

    worker = _login(client, "worker1", device_id="dev-worker-01")
    w_headers = {"Authorization": f"Bearer {worker['access_token']}"}
    monkeypatch.setattr(attendance, "vietnam_now", lambda: datetime(2042, 5, 2, 18, 0))

    offline_in_payload = {
        "action": "check_in",
        "method": "gps",
        "location_id": 1,
        "latitude": 10.9032,
        "longitude": 106.7185,
        "device_id": "dev-worker-01",
        "client_timestamp": "2042-05-02T07:55:00",
        "synced_offline": True,
        "offline_id": "off-in-1",
    }
    res_in = client.post("/api/attendance/punch", headers=w_headers, json=offline_in_payload)
    assert res_in.status_code == 200, res_in.text
    assert res_in.json()["log"]["synced_offline"] == 1
    assert res_in.json()["log"]["check_in_at"] == "2042-05-02T07:55:00"

    # Idempotent retry with same offline_id succeeds without duplicate error
    res_retry = client.post("/api/attendance/punch", headers=w_headers, json=offline_in_payload)
    assert res_retry.status_code == 200
    assert res_retry.json().get("already_synced") is True

    # Offline checkout syncs cleanly too
    res_out = client.post(
        "/api/attendance/punch",
        headers=w_headers,
        json={
            "action": "check_out",
            "method": "gps",
            "location_id": 1,
            "latitude": 10.9032,
            "longitude": 106.7185,
            "device_id": "dev-worker-01",
            "client_timestamp": "2042-05-02T17:05:00",
            "synced_offline": True,
            "offline_id": "off-out-1",
        },
    )
    assert res_out.status_code == 200, res_out.text
    assert res_out.json()["log"]["check_out_at"] == "2042-05-02T17:05:00"
    assert res_out.json()["log"]["synced_offline"] == 1
    assert res_out.json()["log"]["worked_hours"] == 8.25


def test_payroll_schedule_close_day_1_and_payday_5_reminders(client: TestClient, monkeypatch):
    from app.routers import payroll

    admin = _login(client, "admin")
    leader = _login(client, "leader1")
    a_headers = {"Authorization": f"Bearer {admin['access_token']}"}
    l_headers = {"Authorization": f"Bearer {leader['access_token']}"}

    # Default schedule for 2043-02 -> close_date 2043-03-01, pay_date 2043-03-05
    res = client.get("/api/payroll?month=2043-02", headers=a_headers)
    assert res.status_code == 200
    sch = res.json()["schedule"]
    assert sch == {
        "close_day": 1,
        "pay_day": 5,
        "close_date": "2043-03-01",
        "pay_date": "2043-03-05",
    }

    # 1st of month -> triggers payroll_close_due reminders to pending leaders & admin
    monkeypatch.setattr(payroll, "vietnam_now", lambda: datetime(2043, 3, 1, 9, 0))
    close_due = client.post("/api/payroll/check-schedule", headers=a_headers, json={})
    assert close_due.status_code == 200
    assert any(t["type"] == "payroll_close_due" and t["month"] == "2043-02" for t in close_due.json()["triggered"])
    assert any(n["type"] == "payroll_close_due" for n in client.get("/api/notifications", headers=l_headers).json())

    # 5th of month -> triggers payroll_payday reminder to admin
    monkeypatch.setattr(payroll, "vietnam_now", lambda: datetime(2043, 3, 5, 9, 0))
    payday = client.post("/api/payroll/check-schedule", headers=a_headers, json={})
    assert payday.status_code == 200
    assert any(t["type"] == "payroll_payday" and t["month"] == "2043-02" for t in payday.json()["triggered"])
