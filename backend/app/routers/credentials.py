from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import now_iso, row_dict
from app.services.expiry import expiry_verdict

router = APIRouter(tags=["凭证匣"])


class IssueIn(BaseModel):
    device_id: int
    session_id: int
    ssid: str = "home-edge"


@router.get("/凭证匣")
def list_creds():
    with db() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM credentials ORDER BY id DESC").fetchall()]


@router.post("/凭证匣/下发")
def issue_cred(body: IssueIn):
    rejected = False
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (body.session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        if s["device_id"] != body.device_id:
            raise HTTPException(400, "会话与设备不匹配")
        if s["status"] not in ("开闸中", "握手中"):
            raise HTTPException(409, "会话未开闸，拒下发")
        rules = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
        verdict = expiry_verdict(s, rules)
        if verdict["expired"]:
            # 到期后补下发与握手同听一种口径：拒，并留核读廊到期行
            conn.execute(
                "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                ("到期", body.session_id, f"到期拒下发·会话{body.session_id}·{verdict['policy']}", now_iso()),
            )
            rejected = True
        else:
            ver = (
                conn.execute(
                    "SELECT COALESCE(MAX(token_ver),0)+1 AS v FROM credentials WHERE device_id=?",
                    (body.device_id,),
                ).fetchone()["v"]
            )
            cur = conn.execute(
                "INSERT INTO credentials(device_id, session_id, ssid, token_ver, status, issued_at) VALUES (?,?,?,?,?,?)",
                (body.device_id, body.session_id, body.ssid, ver, "有效", now_iso()),
            )
            cid = cur.lastrowid
            conn.execute(
                "UPDATE join_sessions SET status='握手中', detail=? WHERE id=?",
                ("凭证已下发，待握手", body.session_id),
            )
            conn.execute(
                "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                ("凭证", cid, f"有效·v{ver}·{body.ssid}", now_iso()),
            )
            return row_dict(conn.execute("SELECT * FROM credentials WHERE id=?", (cid,)).fetchone())
    if rejected:
        raise HTTPException(409, "窗已到期，拒下发")
