from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from ..auth import create_access_token, get_current_user
from ..database import get_db, hash_password, needs_password_rehash, verify_password
from ..schemas import ChangePasswordRequest, ConsentRequest, LoginRequest, RegisterRequest
from ..utils import write_audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _normalize_phone(value: str) -> str:
    return "".join(ch for ch in value.strip() if ch.isdigit() or ch == "+")


@router.post("/login")
def login(payload: LoginRequest):
    raw_identifier = payload.username.strip()
    norm_phone = _normalize_phone(raw_identifier)
    with get_db() as conn:
        row = conn.execute(
            """
            SELECT u.*, t.name AS team_name, s.name AS shift_name,
                   s.start_time AS shift_start, s.end_time AS shift_end
            FROM users u
            LEFT JOIN teams t ON u.team_id = t.id
            LEFT JOIN shifts s ON u.shift_id = s.id
            WHERE (u.username = ? OR (u.phone != '' AND u.phone = ?)) AND u.is_active = 1
            """,
            (raw_identifier, norm_phone or raw_identifier),
        ).fetchone()
        if not row or not verify_password(payload.password, row["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sai số điện thoại/tên đăng nhập hoặc mật khẩu",
            )

        if needs_password_rehash(row["password_hash"]):
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (hash_password(payload.password), row["id"]),
            )

        rules = conn.execute("SELECT require_device_binding FROM rules WHERE id = 1").fetchone()
        require_device = bool(rules and rules["require_device_binding"])
        device_mismatch = False
        if require_device and row["role"] == "worker" and payload.device_id:
            if not row["device_id"]:
                conn.execute(
                    "UPDATE users SET device_id = ? WHERE id = ?",
                    (payload.device_id.strip(), row["id"]),
                )
            elif row["device_id"] != payload.device_id.strip():
                device_mismatch = True

        user = dict(row)
        user.pop("password_hash", None)
        if require_device and row["role"] == "worker" and payload.device_id and not row["device_id"]:
            user["device_id"] = payload.device_id.strip()
        token = create_access_token(user["id"], user["username"], user["role"])
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": user,
            "device_mismatch": device_mismatch,
        }


@router.get("/me")
def me(current_user: dict = Depends(get_current_user)):
    return current_user


@router.post("/change-password")
def change_password(payload: ChangePasswordRequest, current_user: dict = Depends(get_current_user)):
    if payload.current_password == payload.new_password:
        raise HTTPException(status_code=400, detail="Mật khẩu mới phải khác mật khẩu hiện tại")
    with get_db() as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE id = ? AND is_active = 1", (current_user["id"],)).fetchone()
        if not row or not verify_password(payload.current_password, row["password_hash"]):
            raise HTTPException(status_code=400, detail="Mật khẩu hiện tại không đúng")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(payload.new_password), current_user["id"]))
        write_audit(conn, current_user["id"], "CHANGE_PASSWORD", "user", current_user["id"], "Người dùng tự đổi mật khẩu")
    return {"message": "Đổi mật khẩu thành công"}


@router.post("/consent")
def accept_consent(payload: ConsentRequest, current_user: dict = Depends(get_current_user)):
    val = 1 if payload.accepted else 0
    with get_db() as conn:
        conn.execute("UPDATE users SET consent_accepted = ? WHERE id = ?", (val, current_user["id"]))
        write_audit(conn, current_user["id"], "CONSENT_UPDATE", "user", current_user["id"], f"Đồng ý GPS/Ảnh: {bool(val)}")
    return {"consent_accepted": bool(val)}


@router.get("/register-options")
def register_options():
    with get_db() as conn:
        teams = [dict(r) for r in conn.execute("SELECT id, name FROM teams ORDER BY id").fetchall()]
        shifts = [
            dict(r)
            for r in conn.execute("SELECT id, name, start_time, end_time FROM shifts ORDER BY id").fetchall()
        ]
    return {"teams": teams, "shifts": shifts}


@router.post("/register", status_code=201)
def register(payload: RegisterRequest):
    phone = _normalize_phone(payload.phone)
    if len(phone) < 9:
        raise HTTPException(status_code=400, detail="Số điện thoại không hợp lệ")
    username = phone
    with get_db() as conn:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ? OR phone = ?",
            (username, phone),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=400, detail="Số điện thoại này đã được đăng ký")

        emp_code = (payload.employee_code or "").strip().upper()
        if not emp_code:
            next_num = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM users").fetchone()[0]
            emp_code = f"CN{next_num:03d}"
        else:
            dup_code = conn.execute("SELECT id FROM users WHERE employee_code = ?", (emp_code,)).fetchone()
            if dup_code:
                raise HTTPException(status_code=400, detail="Mã nhân viên đã tồn tại")

        cur = conn.execute(
            """
            INSERT INTO users (
                username, password_hash, full_name, employee_code, phone, role,
                team_id, shift_id, annual_leave_balance, device_id, consent_accepted
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 12.0, ?, ?)
            """,
            (
                username,
                hash_password(payload.password),
                payload.full_name.strip(),
                emp_code,
                phone,
                "worker",
                payload.team_id,
                payload.shift_id,
                payload.device_id,
                1 if payload.consent_accepted else 0,
            ),
        )
        uid = cur.lastrowid
        write_audit(conn, uid, "REGISTER", "user", uid, f"Đăng ký tài khoản mới: {username} ({emp_code})")

        row = conn.execute(
            """
            SELECT u.*, t.name AS team_name, s.name AS shift_name,
                   s.start_time AS shift_start, s.end_time AS shift_end
            FROM users u
            LEFT JOIN teams t ON u.team_id = t.id
            LEFT JOIN shifts s ON u.shift_id = s.id
            WHERE u.id = ?
            """,
            (uid,),
        ).fetchone()
    user = dict(row)
    user.pop("password_hash", None)
    token = create_access_token(user["id"], user["username"], user["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user,
        "device_mismatch": False,
    }
