from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import now_iso, row_dict

router = APIRouter(tags=["回退痕"])


class RollbackIn(BaseModel):
    session_id: int
    note: str | None = None


@router.get("/回退痕")
def list_marks():
    with db() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM rollback_marks ORDER BY id DESC").fetchall()]


@router.post("/回退痕/半截回退")
def rollback(body: RollbackIn):
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (body.session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        if s["status"] in ("已入网", "已关闸", "已回退"):
            raise HTTPException(409, "会话已收口，拒回退")
        rules = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
        kind = rules["rollback_default"] if rules else "收回凭证"
        if kind == "收回凭证":
            conn.execute(
                "UPDATE credentials SET status='已收回', revoked_at=? WHERE session_id=? AND status='有效'",
                (now_iso(), body.session_id),
            )
        else:
            conn.execute(
                "UPDATE credentials SET status='废标留行' WHERE session_id=? AND status='有效'",
                (body.session_id,),
            )
        cur = conn.execute(
            "INSERT INTO rollback_marks(session_id, kind, at, note) VALUES (?,?,?,?)",
            (body.session_id, kind, now_iso(), body.note or "半截回退"),
        )
        conn.execute(
            "UPDATE join_sessions SET status='已回退', closed_at=?, detail=? WHERE id=?",
            (now_iso(), f"回退·{kind}", body.session_id),
        )
        conn.execute(
            "UPDATE devices SET join_state='待入网' WHERE id=? AND join_state!='已撤'",
            (s["device_id"],),
        )
        lamp = conn.execute(
            "SELECT id FROM online_lamps WHERE device_id=?", (s["device_id"],)
        ).fetchone()
        if lamp:
            conn.execute(
                "UPDATE online_lamps SET lamp='熄', updated_at=? WHERE device_id=?",
                (now_iso(), s["device_id"]),
            )
        conn.execute(
            "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            ("回退", cur.lastrowid, kind, now_iso()),
        )
        return row_dict(conn.execute("SELECT * FROM rollback_marks WHERE id=?", (cur.lastrowid,)).fetchone())
