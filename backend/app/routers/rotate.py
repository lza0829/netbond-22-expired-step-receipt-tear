from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import now_iso, row_dict

router = APIRouter(tags=["轮换口"])


class RotateIn(BaseModel):
    device_id: int
    ssid: str = "home-edge-new"


@router.get("/轮换口")
def list_jobs():
    with db() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM rotate_jobs ORDER BY id DESC").fetchall()]


@router.post("/轮换口/开轮换")
def start_rotate(body: RotateIn):
    with db() as conn:
        d = conn.execute("SELECT * FROM devices WHERE id=?", (body.device_id,)).fetchone()
        if not d:
            raise HTTPException(404, "设备不存在")
        if d["join_state"] != "已入网":
            raise HTTPException(409, "未入网设备不可轮换")
        old = conn.execute(
            "SELECT * FROM credentials WHERE device_id=? AND status='有效' ORDER BY id DESC LIMIT 1",
            (body.device_id,),
        ).fetchone()
        rules = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
        policy = rules["rotate_policy"] if rules else "旧证即废"
        ver = (
            conn.execute(
                "SELECT COALESCE(MAX(token_ver),0)+1 AS v FROM credentials WHERE device_id=?",
                (body.device_id,),
            ).fetchone()["v"]
        )
        cur_c = conn.execute(
            "INSERT INTO credentials(device_id, session_id, ssid, token_ver, status, issued_at) VALUES (?,?,?,?,?,?)",
            (body.device_id, None, body.ssid, ver, "有效", now_iso()),
        )
        new_id = cur_c.lastrowid
        if old and policy == "旧证即废":
            conn.execute(
                "UPDATE credentials SET status='已收回', revoked_at=? WHERE id=?",
                (now_iso(), old["id"]),
            )
        cur = conn.execute(
            "INSERT INTO rotate_jobs(device_id, old_cred_id, new_cred_id, status, at, detail) VALUES (?,?,?,?,?,?)",
            (
                body.device_id,
                old["id"] if old else None,
                new_id,
                "已完成",
                now_iso(),
                policy,
            ),
        )
        conn.execute(
            "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            ("轮换", cur.lastrowid, f"{policy}·新v{ver}", now_iso()),
        )
        return row_dict(conn.execute("SELECT * FROM rotate_jobs WHERE id=?", (cur.lastrowid,)).fetchone())
