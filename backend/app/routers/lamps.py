from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import now_iso, row_dict

router = APIRouter(tags=["在线灯"])


class LampIn(BaseModel):
    device_id: int
    lamp: str


@router.get("/在线灯")
def list_lamps():
    with db() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM online_lamps ORDER BY id").fetchall()]


@router.post("/在线灯/拨灯")
def set_lamp(body: LampIn):
    if body.lamp not in ("亮", "熄", "闪"):
        raise HTTPException(400, "灯态只能是亮/熄/闪")
    with db() as conn:
        d = conn.execute("SELECT * FROM devices WHERE id=?", (body.device_id,)).fetchone()
        if not d:
            raise HTTPException(404, "设备不存在")
        row = conn.execute("SELECT id FROM online_lamps WHERE device_id=?", (body.device_id,)).fetchone()
        if row:
            conn.execute(
                "UPDATE online_lamps SET lamp=?, updated_at=? WHERE device_id=?",
                (body.lamp, now_iso(), body.device_id),
            )
        else:
            conn.execute(
                "INSERT INTO online_lamps(device_id, lamp, updated_at) VALUES (?,?,?)",
                (body.device_id, body.lamp, now_iso()),
            )
        return row_dict(
            conn.execute("SELECT * FROM online_lamps WHERE device_id=?", (body.device_id,)).fetchone()
        )
