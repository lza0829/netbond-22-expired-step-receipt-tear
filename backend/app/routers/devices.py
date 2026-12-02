from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import row_dict

router = APIRouter(tags=["待入网册"])


class DeviceIn(BaseModel):
    name: str
    serial: str
    note: str | None = None


@router.get("/待入网册")
def list_devices():
    with db() as conn:
        rows = conn.execute("SELECT * FROM devices ORDER BY id").fetchall()
        return [row_dict(r) for r in rows]


@router.post("/待入网册")
def add_device(body: DeviceIn):
    with db() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO devices(name, serial, join_state, note) VALUES (?,?,?,?)",
                (body.name, body.serial, "待入网", body.note),
            )
        except Exception as e:
            raise HTTPException(400, f"登记失败: {e}") from e
        return row_dict(conn.execute("SELECT * FROM devices WHERE id=?", (cur.lastrowid,)).fetchone())


@router.post("/待入网册/{device_id}/撤册")
def retire_device(device_id: int):
    with db() as conn:
        d = conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone()
        if not d:
            raise HTTPException(404, "设备不存在")
        open_s = conn.execute(
            "SELECT id FROM join_sessions WHERE device_id=? AND status IN ('开闸中','握手中')",
            (device_id,),
        ).fetchone()
        if open_s:
            raise HTTPException(409, "有未收口配网会话，拒撤")
        conn.execute("UPDATE devices SET join_state='已撤' WHERE id=?", (device_id,))
        return row_dict(conn.execute("SELECT * FROM devices WHERE id=?", (device_id,)).fetchone())
