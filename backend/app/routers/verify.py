from __future__ import annotations

from fastapi import APIRouter

from app.db import db
from app.services.boundary_step import window_reading
from app.services.common import row_dict

router = APIRouter(tags=["核读廊"])


@router.get("/核读廊")
def list_proj():
    with db() as conn:
        rows = [
            row_dict(r)
            for r in conn.execute(
                "SELECT * FROM verify_proj ORDER BY id DESC LIMIT 80"
            ).fetchall()
        ]
        # 廊上的窗读数：直接从带「边界」钉记的握手回执投影而来（读模型，
        # 不另存第二本账）。读数与回执步号、结果按同一种按下瞬间口径生成，
        # 不会再出现「廊写到期、回执按按下算完成、步号却停着」的拆账。
        boundary_steps = conn.execute(
            "SELECT * FROM handshake_steps WHERE detail LIKE '%边界%' ORDER BY id DESC"
        ).fetchall()
        for step in boundary_steps:
            rows.insert(
                0,
                {
                    "kind": "窗",
                    "ref_id": step["session_id"],
                    "projection": window_reading(step),
                    "at": step["at"],
                },
            )
        return rows


@router.get("/核读廊/摘要")
def summary():
    with db() as conn:
        devices = conn.execute("SELECT COUNT(*) AS c FROM devices WHERE join_state!='已撤'").fetchone()["c"]
        open_s = conn.execute(
            "SELECT COUNT(*) AS c FROM join_sessions WHERE status IN ('开闸中','握手中')"
        ).fetchone()["c"]
        valid_c = conn.execute("SELECT COUNT(*) AS c FROM credentials WHERE status='有效'").fetchone()["c"]
        lit = conn.execute("SELECT COUNT(*) AS c FROM online_lamps WHERE lamp='亮'").fetchone()["c"]
        return {
            "在册设备": devices,
            "开闸中会话": open_s,
            "有效凭证": valid_c,
            "在线灯亮": lit,
        }
