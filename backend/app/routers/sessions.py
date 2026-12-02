from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import fault_if, now_iso, row_dict
from app.services.expiry import OPEN_STATUSES, POLICY_EXTEND, expiry_verdict

router = APIRouter(tags=["配网闸"])


class OpenIn(BaseModel):
    device_id: int
    window_sec: int | None = None


class ExtendIn(BaseModel):
    add_sec: int
    simulate_fault: bool = False


def _get_rules(conn):
    return conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()


def _with_verdict(conn, row) -> dict:
    """列表/详情行附上唯一口径算出的到期判定，供读侧复核。"""
    d = row_dict(row)
    v = expiry_verdict(row, _get_rules(conn))
    d["expired"] = v["expired"]
    d["deadline_at"] = v["deadline_at"]
    return d


@router.get("/配网闸")
def list_sessions():
    with db() as conn:
        rows = conn.execute("SELECT * FROM join_sessions ORDER BY id DESC").fetchall()
        return [_with_verdict(conn, r) for r in rows]


@router.get("/配网闸/{session_id}/到期判定")
def get_verdict(session_id: int):
    """读侧复核口：到期后这一步握能不能过，只看这一处口径。"""
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        return expiry_verdict(s, _get_rules(conn))


@router.post("/配网闸/开闸")
def open_session(body: OpenIn):
    with db() as conn:
        d = conn.execute("SELECT * FROM devices WHERE id=?", (body.device_id,)).fetchone()
        if not d:
            raise HTTPException(404, "设备不存在")
        if d["join_state"] == "已撤":
            raise HTTPException(409, "已撤设备不可开闸")
        rules = _get_rules(conn)
        contend = rules["contend"] if rules else "互斥拒开"
        existing = conn.execute(
            "SELECT id FROM join_sessions WHERE device_id=? AND status IN ('开闸中','握手中')",
            (body.device_id,),
        ).fetchone()
        if existing and contend == "互斥拒开":
            raise HTTPException(409, "已有开闸会话，互斥拒开")
        # 窗秒快照随会话落库：之后在途改规不溯及本会话（在途改窗长另题）
        win = body.window_sec if body.window_sec is not None else (rules["window_sec"] if rules else 120)
        if win < 0:
            raise HTTPException(400, "窗秒不可为负")
        cur = conn.execute(
            "INSERT INTO join_sessions(device_id, status, window_sec, opened_at, detail) VALUES (?,?,?,?,?)",
            (body.device_id, "开闸中", win, now_iso(), "配网窗已开"),
        )
        sid = cur.lastrowid
        conn.execute(
            "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            ("会话", sid, f"开闸中·窗{win}s", now_iso()),
        )
        return _with_verdict(conn, conn.execute("SELECT * FROM join_sessions WHERE id=?", (sid,)).fetchone())


@router.post("/配网闸/{session_id}/续窗")
def extend_session(session_id: int, body: ExtendIn):
    """续窗：仅「到期可续窗」口径下、对已到期未收口会话延展窗秒快照。

    窗秒更新与核读廊窗投影同一事务同跳；中途失败整体回滚到判定前水位。
    """
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        rules = _get_rules(conn)
        verdict = expiry_verdict(s, rules)
        if verdict["policy"] != POLICY_EXTEND:
            raise HTTPException(409, "当前口径为到期禁握，禁续窗")
        if s["status"] not in OPEN_STATUSES:
            raise HTTPException(409, "会话已收口，禁续窗")
        if not verdict["expired"]:
            raise HTTPException(409, "会话未到期，无需续窗")
        if body.add_sec <= 0:
            raise HTTPException(400, "续窗秒数须为正")
        old = s["window_sec"]
        new = old + body.add_sec
        conn.execute(
            "UPDATE join_sessions SET window_sec=?, detail=? WHERE id=?",
            (new, f"续窗·窗{old}s→{new}s", session_id),
        )
        fault_if(body.simulate_fault, "模拟续窗中途失败")
        conn.execute(
            "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
            ("会话", session_id, f"续窗·窗{old}s→{new}s", now_iso()),
        )
        return _with_verdict(conn, conn.execute("SELECT * FROM join_sessions WHERE id=?", (session_id,)).fetchone())


@router.post("/配网闸/{session_id}/关闸")
def close_session(session_id: int, simulate_fault: bool = False):
    """关闸：到期脏态随关闸留痕（详情+核读廊），半截失败整体回滚。"""
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        if s["status"] in ("已关闸", "已回退"):
            raise HTTPException(409, "会话已收口")
        verdict = expiry_verdict(s, _get_rules(conn))
        detail = "已关闸·关闸时窗已到期" if verdict["expired"] else "已关闸"
        conn.execute(
            "UPDATE join_sessions SET status='已关闸', closed_at=?, detail=? WHERE id=?",
            (now_iso(), detail, session_id),
        )
        fault_if(simulate_fault, "模拟关闸中途失败")
        if verdict["expired"]:
            conn.execute(
                "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                ("会话", session_id, "已关闸·关闸时窗已到期·脏态留痕", now_iso()),
            )
        return _with_verdict(conn, conn.execute("SELECT * FROM join_sessions WHERE id=?", (session_id,)).fetchone())
