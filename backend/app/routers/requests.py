from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query

from ..auth import get_current_user, require_roles
from ..database import get_db
from .notifications import notify_user
from ..schemas import CreateRequestPayload, ReviewRequestPayload
from ..utils import (
    compute_attendance_metrics,
    get_effective_shift,
    get_period_lock_reason,
    vietnam_now,
    write_audit,
)

router = APIRouter(prefix="/api/requests", tags=["requests"])


@router.get("")
def list_requests(
    status: str | None = Query(default=None),
    request_type: str | None = Query(default=None),
    current_user: dict = Depends(get_current_user),
):
    conditions: list[str] = []
    params: list = []
    if current_user["role"] == "admin":
        pass
    elif current_user["role"] == "leader":
        conditions.append("(u.team_id = ? OR r.user_id = ?)")
        params.extend([current_user["team_id"], current_user["id"]])
    else:
        conditions.append("r.user_id = ?")
        params.append(current_user["id"])

    if status:
        conditions.append("r.status = ?")
        params.append(status)
    if request_type:
        conditions.append("r.request_type = ?")
        params.append(request_type)

    where_sql = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    with get_db() as conn:
        rows = conn.execute(
            f"""
            SELECT r.*, u.full_name, u.employee_code, t.name AS team_name,
                   rv.full_name AS reviewer_name
            FROM requests r
            JOIN users u ON r.user_id = u.id
            LEFT JOIN teams t ON u.team_id = t.id
            LEFT JOIN users rv ON r.reviewer_id = rv.id
            {where_sql}
            ORDER BY r.created_at DESC, r.id DESC
            """,
            params,
        ).fetchall()
    return [dict(r) for r in rows]


@router.post("")
async def create_request(payload: CreateRequestPayload, current_user: dict = Depends(get_current_user)):
    try:
        first = date.fromisoformat(payload.target_date)
        last = date.fromisoformat(payload.end_date or payload.target_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Ngày yêu cầu không hợp lệ") from exc
    if last < first:
        raise HTTPException(status_code=400, detail="Ngày kết thúc phải bằng hoặc sau ngày bắt đầu")
    if (last - first).days > 61:
        raise HTTPException(status_code=400, detail="Mỗi đơn chỉ được đăng ký tối đa 62 ngày")
    if payload.request_type == "leave" and payload.hours < 0:
        raise HTTPException(status_code=400, detail="Số giờ nghỉ không hợp lệ")
    if payload.request_type == "leave" and payload.hours > 0:
        max_hours = ((last - first).days + 1) * 8
        if payload.hours > max_hours:
            raise HTTPException(status_code=400, detail=f"Số giờ nghỉ không được vượt quá {max_hours} giờ trong khoảng ngày này")
    with get_db() as conn:
        if payload.request_type in ("leave", "missed_punch"):
            duplicate = conn.execute(
                """SELECT id FROM requests WHERE user_id = ? AND request_type = ?
                   AND status IN ('pending', 'leader_approved', 'approved')
                   AND target_date <= ? AND COALESCE(end_date, target_date) >= ? LIMIT 1""",
                (current_user["id"], payload.request_type, last.isoformat(), first.isoformat()),
            ).fetchone()
            if duplicate:
                raise HTTPException(status_code=409, detail="Đã có đơn cùng loại đang chờ hoặc đã được duyệt trong khoảng ngày này")
        cur = conn.execute(
            """
            INSERT INTO requests (
                user_id, request_type, target_date, end_date, start_time, end_time,
                hours, reason, new_device_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                current_user["id"],
                payload.request_type,
                payload.target_date,
                payload.end_date or payload.target_date,
                payload.start_time,
                payload.end_time,
                payload.hours,
                payload.reason,
                payload.new_device_id,
            ),
        )
        req_id = cur.lastrowid
        write_audit(
            conn,
            current_user["id"],
            "CREATE_REQUEST",
            "request",
            req_id,
            f"Loại={payload.request_type}, Ngày={payload.target_date}, Giờ={payload.start_time}-{payload.end_time}, Lý do={payload.reason}",
        )
        row = conn.execute("SELECT * FROM requests WHERE id = ?", (req_id,)).fetchone()
        notify_targets: list[int] = []
        if payload.request_type == "device_change" or not current_user.get("team_id"):
            notify_targets = [
                r["id"]
                for r in conn.execute("SELECT id FROM users WHERE role = 'admin' AND is_active = 1").fetchall()
                if r["id"] != current_user["id"]
            ]
        else:
            notify_targets = [
                r["id"]
                for r in conn.execute(
                    "SELECT id FROM users WHERE role = 'leader' AND team_id = ? AND is_active = 1",
                    (current_user["team_id"],),
                ).fetchall()
                if r["id"] != current_user["id"]
            ]
            if not notify_targets:
                notify_targets = [
                    r["id"]
                    for r in conn.execute("SELECT id FROM users WHERE role = 'admin' AND is_active = 1").fetchall()
                    if r["id"] != current_user["id"]
                ]

    type_labels = {
        "leave": "xin nghỉ phép",
        "overtime": "đăng ký tăng ca",
        "missed_punch": "bổ sung công",
        "device_change": "đổi thiết bị",
    }
    for target_id in notify_targets:
        await notify_user(
            target_id,
            {
                "type": "request_created",
                "request_id": req_id,
                "request_type": payload.request_type,
                "target_date": payload.target_date,
                "message": f"{current_user['full_name']} vừa gửi đơn {type_labels.get(payload.request_type, payload.request_type)} ngày {payload.target_date}.",
            },
        )
    return dict(row)


@router.post("/{request_id}/review")
async def review_request(
    request_id: int,
    payload: ReviewRequestPayload,
    current_user: dict = Depends(require_roles("leader", "admin")),
):
    if current_user["role"] == "leader" and not current_user.get("team_id"):
        raise HTTPException(status_code=403, detail="Tài khoản leader chưa được gán nhóm")
    now_iso = vietnam_now().replace(microsecond=0).isoformat()
    staged = False
    notification_status = payload.status
    with get_db() as conn:
        req = conn.execute(
            """
            SELECT r.*, u.team_id, u.shift_id, u.annual_leave_balance
            FROM requests r
            JOIN users u ON r.user_id = u.id
            WHERE r.id = ?
            """,
            (request_id,),
        ).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn yêu cầu")

        if req["request_type"] == "leave":
            if req["status"] in ("approved", "rejected"):
                raise HTTPException(status_code=400, detail="Đơn nghỉ phép này đã hoàn tất xử lý")

            if req["status"] == "pending":
                if current_user["role"] == "leader" and req["team_id"] != current_user["team_id"]:
                    raise HTTPException(status_code=403, detail="Bạn chỉ được duyệt đơn của nhóm mình")
                if current_user["role"] == "admin":
                    raise HTTPException(
                        status_code=400,
                        detail="Đơn nghỉ phép cần Nhóm trưởng duyệt trước khi Admin duyệt cuối",
                    )
                next_status = "leader_approved" if payload.status == "approved" else "rejected"
                conn.execute(
                    """
                    UPDATE requests
                    SET status = ?, reviewer_id = ?, review_note = ?, reviewed_at = ?
                    WHERE id = ?
                    """,
                    (next_status, current_user["id"], payload.review_note, now_iso, request_id),
                )
                write_audit(
                    conn,
                    current_user["id"],
                    "LEADER_REVIEW_LEAVE",
                    "request",
                    request_id,
                    f"Trạng thái={next_status}, Ghi chú={payload.review_note}",
                )
                updated = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
                notification_status = next_status
                staged = True

            elif current_user["role"] != "admin":
                raise HTTPException(
                    status_code=403,
                    detail="Nhóm trưởng đã duyệt đơn này, đang chờ Admin duyệt cuối",
                )
        elif req["request_type"] == "missed_punch":
            if req["status"] == "pending":
                if current_user["role"] != "leader":
                    raise HTTPException(status_code=400, detail="Yêu cầu bổ sung công cần Nhóm trưởng duyệt trước")
                if req["team_id"] != current_user["team_id"]:
                    raise HTTPException(status_code=403, detail="Bạn chỉ được duyệt đơn của nhóm mình")
                next_status = "leader_approved" if payload.status == "approved" else "rejected"
                conn.execute(
                    "UPDATE requests SET status = ?, reviewer_id = ?, review_note = ?, reviewed_at = ? WHERE id = ?",
                    (next_status, current_user["id"], payload.review_note, now_iso, request_id),
                )
                write_audit(conn, current_user["id"], "LEADER_REVIEW_ATTENDANCE_CORRECTION", "request", request_id,
                            f"Trạng thái={next_status}; ngày={req['target_date']}; giờ={req['start_time']}-{req['end_time']}; lý do={req['reason']}; ghi chú={payload.review_note}")
                updated = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()
                notification_status = next_status
                staged = True
            elif req["status"] == "leader_approved":
                if current_user["role"] != "admin":
                    raise HTTPException(status_code=403, detail="Yêu cầu đang chờ Admin duyệt cuối")
            else:
                raise HTTPException(status_code=400, detail="Đơn này đã được xử lý trước đó")
        else:
            if req["status"] != "pending":
                raise HTTPException(status_code=400, detail="Đơn này đã được xử lý trước đó")
            if current_user["role"] == "leader" and req["team_id"] != current_user["team_id"]:
                raise HTTPException(status_code=403, detail="Bạn chỉ được duyệt đơn của nhóm mình")

        if not staged:
            conn.execute(
                """
                UPDATE requests
                SET status = ?, reviewer_id = ?, review_note = ?, reviewed_at = ?
                WHERE id = ?
                """,
                (payload.status, current_user["id"], payload.review_note, now_iso, request_id),
            )

        if not staged and payload.status == "approved":
            if req["request_type"] == "leave":
                first = date.fromisoformat(req["target_date"])
                last = date.fromisoformat(req["end_date"] or req["target_date"])
                months_to_check = set()
                d_chk = first
                while d_chk <= last:
                    months_to_check.add(d_chk.strftime("%Y-%m"))
                    d_chk += timedelta(days=1)
                for ym in sorted(months_to_check):
                    lock_reason = get_period_lock_reason(conn, ym)
                    if lock_reason:
                        raise HTTPException(status_code=400, detail=lock_reason)

                date_count = (last - first).days + 1
                hours_per_day = float(req["hours"] or 8.0)
                leave_hours = hours_per_day * date_count
                days = round(leave_hours / 8.0, 2)
                if req["annual_leave_balance"] < days:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Số dư phép năm không đủ (còn {req['annual_leave_balance']} ngày, cần {days} ngày)",
                    )
                new_bal = round(req["annual_leave_balance"] - days, 2)
                conn.execute(
                    "UPDATE users SET annual_leave_balance = ? WHERE id = ?",
                    (new_bal, req["user_id"]),
                )
                day = first
                while day <= last:
                    day_str = day.isoformat()
                    eff_shift = get_effective_shift(conn, req["user_id"], day_str, req["shift_id"])
                    conn.execute(
                        """INSERT INTO attendance_logs (user_id, work_date, shift_id, status, notes, is_leader_confirmed)
                           VALUES (?, ?, ?, 'on_leave', ?, 1)
                           ON CONFLICT(user_id, work_date) DO UPDATE SET
                               status = CASE WHEN attendance_logs.check_in_at IS NOT NULL THEN attendance_logs.status ELSE 'on_leave' END,
                               notes = excluded.notes,
                               is_leader_confirmed = 1""",
                        (req["user_id"], day_str, eff_shift["id"] if eff_shift else req["shift_id"], f"Nghỉ phép được duyệt: {req['reason']}"),
                    )
                    day += timedelta(days=1)
            elif req["request_type"] == "missed_punch":
                lock_reason = get_period_lock_reason(conn, req["target_date"][:7])
                if lock_reason:
                    raise HTTPException(status_code=400, detail=lock_reason)
                ci = f"{req['target_date']}T{req['start_time'] or '08:00'}:00"
                shift = get_effective_shift(conn, req["user_id"], req["target_date"], req["shift_id"])
                if not shift:
                    raise HTTPException(status_code=400, detail="Không tìm thấy ca làm việc của nhân viên")
                end_day = date.fromisoformat(req["target_date"])
                if bool(shift["is_overnight"]) and (req["end_time"] or "17:00") <= (req["start_time"] or "08:00"):
                    end_day += timedelta(days=1)
                co = f"{end_day.isoformat()}T{req['end_time'] or '17:00'}:00"
                rules = conn.execute("SELECT * FROM rules WHERE id = 1").fetchone()
                metrics = compute_attendance_metrics(
                    work_date=req["target_date"],
                    check_in_iso=ci,
                    check_out_iso=co,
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
                    (req["user_id"], req["target_date"], req["target_date"]),
                ).fetchone()
                approved_ot_hours = float(approved_ot["approved_hours"]) if approved_ot else 0.0
                if metrics["overtime_hours"] > 0:
                    metrics["overtime_hours"] = round(min(metrics["overtime_hours"], approved_ot_hours), 2) if approved_ot_hours > 0 else 0.0
                conn.execute(
                    """
                    INSERT INTO attendance_logs (
                        user_id, work_date, shift_id, location_id, check_in_at, check_out_at,
                        check_in_method, check_out_method, status, late_minutes, early_leave_minutes,
                        worked_hours, overtime_hours, is_leader_confirmed, notes
                    ) VALUES (?, ?, ?, 1, ?, ?, 'manual', 'manual', ?, ?, ?, ?, ?, 1, ?)
                    ON CONFLICT(user_id, work_date) DO UPDATE SET
                        check_in_at = excluded.check_in_at,
                        check_out_at = excluded.check_out_at,
                        status = excluded.status,
                        late_minutes = excluded.late_minutes,
                        early_leave_minutes = excluded.early_leave_minutes,
                        worked_hours = excluded.worked_hours,
                        overtime_hours = excluded.overtime_hours,
                        is_leader_confirmed = 1,
                        notes = excluded.notes
                    """,
                    (
                        req["user_id"], req["target_date"], shift["id"], ci, co,
                        metrics["status"], metrics["late_minutes"], metrics["early_leave_minutes"],
                        metrics["worked_hours"], metrics["overtime_hours"],
                        f"Bổ sung công được duyệt: {req['reason']}",
                    ),
                )
            elif req["request_type"] == "device_change" and req["new_device_id"]:
                conn.execute(
                    "UPDATE users SET device_id = ?, pending_device_id = NULL WHERE id = ?",
                    (req["new_device_id"], req["user_id"]),
                )

        if not staged:
            write_audit(
                conn,
                current_user["id"],
                "REVIEW_REQUEST",
                "request",
                request_id,
                f"Trạng thái={payload.status}, ngày={req['target_date']}, giờ={req['start_time']}-{req['end_time']}, lý do={req['reason']}, ghi chú={payload.review_note}",
            )
            updated = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()

    status_text = {
        "leader_approved": "Yêu cầu của bạn đã được nhóm trưởng duyệt và đang chờ admin duyệt cuối.",
        "approved": "Đơn của bạn đã được duyệt.",
        "rejected": "Đơn của bạn đã bị từ chối.",
    }.get(notification_status, "Đơn của bạn đã được cập nhật.")
    await notify_user(
        req["user_id"],
        {
            "type": "request_reviewed",
            "request_id": request_id,
            "request_type": req["request_type"],
            "target_date": req["target_date"],
            "status": notification_status,
            "review_note": payload.review_note,
            "message": status_text,
        },
    )
    return dict(updated)


@router.post("/{request_id}/cancel")
async def cancel_request(
    request_id: int,
    current_user: dict = Depends(get_current_user),
):
    now_iso = vietnam_now().replace(microsecond=0).isoformat()
    refunded_days = 0.0
    with get_db() as conn:
        req = conn.execute(
            """
            SELECT r.*, u.annual_leave_balance
            FROM requests r
            JOIN users u ON r.user_id = u.id
            WHERE r.id = ?
            """,
            (request_id,),
        ).fetchone()
        if not req:
            raise HTTPException(status_code=404, detail="Không tìm thấy đơn yêu cầu")

        is_owner = req["user_id"] == current_user["id"]
        is_admin = current_user["role"] == "admin"
        if not is_owner and not is_admin:
            raise HTTPException(status_code=403, detail="Bạn không có quyền hủy đơn này")

        if req["status"] == "rejected":
            raise HTTPException(status_code=400, detail="Không thể hủy đơn đã bị từ chối")

        if req["status"] == "approved":
            if not is_admin or req["request_type"] != "leave":
                raise HTTPException(status_code=400, detail="Chỉ Admin mới được hủy đơn nghỉ phép đã duyệt")
            first = date.fromisoformat(req["target_date"])
            last = date.fromisoformat(req["end_date"] or req["target_date"])
            months_to_check = set()
            d_chk = first
            while d_chk <= last:
                months_to_check.add(d_chk.strftime("%Y-%m"))
                d_chk += timedelta(days=1)
            for ym in sorted(months_to_check):
                lock_reason = get_period_lock_reason(conn, ym)
                if lock_reason:
                    raise HTTPException(status_code=400, detail=lock_reason)

            date_count = (last - first).days + 1
            hours_per_day = float(req["hours"] or 8.0)
            refunded_days = round((hours_per_day * date_count) / 8.0, 2)
            conn.execute(
                "UPDATE users SET annual_leave_balance = ROUND(annual_leave_balance + ?, 2) WHERE id = ?",
                (refunded_days, req["user_id"]),
            )
            conn.execute(
                """
                DELETE FROM attendance_logs
                WHERE user_id = ? AND work_date BETWEEN ? AND ?
                  AND status = 'on_leave' AND check_in_at IS NULL
                """,
                (req["user_id"], first.isoformat(), last.isoformat()),
            )

        conn.execute(
            "UPDATE requests SET status = 'rejected', reviewer_id = ?, review_note = ?, reviewed_at = ? WHERE id = ?",
            (
                current_user["id"],
                "Đã hủy đơn" + (f" (hoàn {refunded_days} ngày phép)" if refunded_days else ""),
                now_iso,
                request_id,
            ),
        )
        write_audit(
            conn,
            current_user["id"],
            "CANCEL_REQUEST",
            "request",
            request_id,
            f"Loại={req['request_type']}, Trạng thái cũ={req['status']}, Hoàn phép={refunded_days}",
        )
        updated = conn.execute("SELECT * FROM requests WHERE id = ?", (request_id,)).fetchone()

    if is_admin and req["user_id"] != current_user["id"]:
        await notify_user(
            req["user_id"],
            {
                "type": "request_reviewed",
                "request_id": request_id,
                "request_type": req["request_type"],
                "target_date": req["target_date"],
                "status": "rejected",
                "message": "Admin đã hủy đơn của bạn" + (f" và hoàn {refunded_days} ngày phép." if refunded_days else "."),
            },
        )
    return {**dict(updated), "refunded_days": refunded_days}
