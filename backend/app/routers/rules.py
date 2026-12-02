from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import row_dict
from app.services.expiry import POLICIES

router = APIRouter(tags=["配网规"])


class RulesIn(BaseModel):
    window_sec: int | None = None
    contend: str | None = None
    rollback_default: str | None = None
    rotate_policy: str | None = None
    expiry_policy: str | None = None


def _ensure_rules(conn):
    row = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
    if row is None:
        conn.execute("INSERT INTO join_rules(id) VALUES (1)")
        row = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
    return row


@router.get("/配网规")
def get_rules():
    with db() as conn:
        return row_dict(_ensure_rules(conn))


@router.post("/配网规")
def set_rules(body: RulesIn):
    with db() as conn:
        cur = _ensure_rules(conn)
        window_sec = body.window_sec if body.window_sec is not None else cur["window_sec"]
        if window_sec < 0:
            raise HTTPException(400, "窗秒不可为负")
        contend = body.contend or cur["contend"]
        rollback_default = body.rollback_default or cur["rollback_default"]
        rotate_policy = body.rotate_policy or cur["rotate_policy"]
        expiry_policy = body.expiry_policy or cur["expiry_policy"]
        if expiry_policy not in POLICIES:
            raise HTTPException(400, "到期口径只能是 到期禁握 / 到期可续窗")
        conn.execute(
            "UPDATE join_rules SET window_sec=?, contend=?, rollback_default=?, rotate_policy=?, expiry_policy=? WHERE id=1",
            (window_sec, contend, rollback_default, rotate_policy, expiry_policy),
        )
        return row_dict(conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone())
