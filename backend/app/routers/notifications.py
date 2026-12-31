from __future__ import annotations

import json

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from ..auth import decode_access_token, get_current_user
from ..database import get_db
from ..utils import vietnam_today

router = APIRouter(tags=["notifications"])


@router.get("/api/announcements/today")
def today_announcement(current_user: dict = Depends(get_current_user)):
    if current_user["role"] == "admin":
        return None
    with get_db() as conn:
        row = conn.execute(
            "SELECT announcement_date, title, message, updated_at FROM announcements WHERE announcement_date = ?",
            (vietnam_today().isoformat(),),
        ).fetchone()
    return dict(row) if row else None


@router.get("/api/notifications")
def list_notifications(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT id, payload_json, created_at, read_at FROM user_notifications WHERE user_id = ? ORDER BY id DESC LIMIT 50",
            (current_user["id"],),
        ).fetchall()
    result = []
    for row in rows:
        payload = json.loads(row["payload_json"])
        payload["id"] = row["id"]
        payload["created_at"] = row["created_at"]
        payload["is_read"] = row["read_at"] is not None
        result.append(payload)
    return result


@router.post("/api/notifications/read")
def mark_notifications_read(current_user: dict = Depends(get_current_user)):
    with get_db() as conn:
        conn.execute(
            "UPDATE user_notifications SET read_at = CURRENT_TIMESTAMP WHERE user_id = ? AND read_at IS NULL",
            (current_user["id"],),
        )
    return {"message": "Đã đánh dấu thông báo là đã đọc"}


class NotificationConnections:
    def __init__(self):
        self.connections: dict[int, set[WebSocket]] = {}

    async def connect(self, user_id: int, websocket: WebSocket):
        self.connections.setdefault(user_id, set()).add(websocket)

    def disconnect(self, user_id: int, websocket: WebSocket):
        sockets = self.connections.get(user_id)
        if sockets:
            sockets.discard(websocket)
            if not sockets:
                self.connections.pop(user_id, None)

    async def send_to_user(self, user_id: int, payload: dict):
        for websocket in list(self.connections.get(user_id, set())):
            try:
                await websocket.send_json(payload)
            except Exception:
                self.disconnect(user_id, websocket)


notification_connections = NotificationConnections()


@router.websocket("/ws/notifications")
async def user_notifications(websocket: WebSocket):
    await websocket.accept()
    user_id = None
    try:
        auth_message = json.loads(await websocket.receive_text())
        if auth_message.get("type") != "auth" or not auth_message.get("token"):
            await websocket.close(code=1008, reason="Authentication required")
            return

        token_payload = decode_access_token(auth_message["token"])
        user_id = int(token_payload["sub"])
        with get_db() as conn:
            user = conn.execute("SELECT id FROM users WHERE id = ? AND is_active = 1", (user_id,)).fetchone()
        if not user:
            await websocket.close(code=1008, reason="Account unavailable")
            return

        await notification_connections.connect(user_id, websocket)
        await websocket.send_json({"type": "connected"})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await websocket.close(code=1008, reason="Invalid notification connection")
        except Exception:
            pass
    finally:
        if user_id is not None:
            notification_connections.disconnect(user_id, websocket)


async def notify_user(user_id: int, payload: dict):
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO user_notifications (user_id, notification_type, payload_json) VALUES (?, ?, ?)",
            (user_id, payload.get("type", "system"), json.dumps(payload, ensure_ascii=False)),
        )
        stored_payload = {**payload, "id": cursor.lastrowid}
    await notification_connections.send_to_user(user_id, stored_payload)
