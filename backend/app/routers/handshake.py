from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import db
from app.services.boundary_step import (
    KIND_EDGE_ADMITTED,
    KIND_EXPIRED,
    MOMENT_PRESS,
    boundary_marker,
    capture_press_at,
    classify_press,
    rejection_detail,
)
from app.services.common import fault_if, now_iso, row_dict

router = APIRouter(tags=["握手轨"])


class StepIn(BaseModel):
    session_id: int
    ok: bool = True
    detail: str | None = None
    simulate_fault: bool = False


@router.get("/握手轨")
def list_steps():
    with db() as conn:
        return [row_dict(r) for r in conn.execute("SELECT * FROM handshake_steps ORDER BY id DESC").fetchall()]


@router.post("/握手轨/推进一步")
def advance(body: StepIn):
    # 按下瞬间：本请求唯一的时刻锚。闸上判定、边界分类、回执记账都按这一种
    # 时刻读完；回执落库的 at 只是「另写的钟」，即使晚于窗走到零也不改判。
    press_at = capture_press_at()
    rejection = None
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (body.session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        if s["status"] not in ("开闸中", "握手中"):
            # 已关闸/已入网/已回退/失败：收口会话不再产生任何新回执
            raise HTTPException(409, "会话不可握手")

        rules = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
        decision = classify_press(s, rules, now=press_at)
        verdict = decision["verdict"]
        # 步号只按本会话真实回执序列推进；到期拒收回执一律 step_no=0 不占号。
        n = conn.execute(
            "SELECT COALESCE(MAX(step_no),0)+1 AS n FROM handshake_steps WHERE session_id=?",
            (body.session_id,),
        ).fetchone()["n"]

        if decision["kind"] == KIND_EXPIRED:
            # 三下之二：按下时窗已经为零（窗先到零再按）→ 到期拒收。
            # 回执(step_no=0, 不占步号、步号不动)与核读廊到期行同事务落库，
            # with 块正常退出提交后，再统一返回 409，读侧可复核。
            cur = conn.execute(
                "INSERT INTO handshake_steps(session_id, step_no, result, at, detail) VALUES (?,?,?,?,?)",
                (
                    body.session_id,
                    0,
                    "到期拒收",
                    now_iso(),
                    rejection_detail(decision, n),
                ),
            )
            fault_if(body.simulate_fault, "模拟到期判定中途失败")
            conn.execute(
                "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                (
                    "到期",
                    body.session_id,
                    f"到期拒握·会话{body.session_id}·第{n}步·{verdict['policy']}",
                    now_iso(),
                ),
            )
            rejection = row_dict(
                conn.execute("SELECT * FROM handshake_steps WHERE id=?", (cur.lastrowid,)).fetchone()
            )
            rejection["verdict"] = verdict
            rejection["moment_basis"] = MOMENT_PRESS
        else:
            # 三下之一（按下有剩余、落在 <1s 边界带，落库时窗可能已走到零）
            # 与三下之三（剩余充足对照）走同一条原子通过路径：
            # 回执上的 step_no 就是本步号，步号、回执、会话状态同事务同跳，
            # 同一步不半进半出；边界步只多一枚按下时刻钉记。
            result = "通过" if body.ok else "失败"
            if decision["kind"] == KIND_EDGE_ADMITTED:
                receipt_detail = boundary_marker(decision, n, body.detail)
            else:
                receipt_detail = body.detail or ""

            cur = conn.execute(
                "INSERT INTO handshake_steps(session_id, step_no, result, at, detail) VALUES (?,?,?,?,?)",
                (body.session_id, n, result, now_iso(), receipt_detail),
            )
            fault_if(body.simulate_fault, "模拟握手推进中途失败")

            if not body.ok:
                conn.execute(
                    "UPDATE join_sessions SET status='握手失败', detail=? WHERE id=?",
                    (f"第{n}步失败", body.session_id),
                )
            elif n >= 3:
                # 满三步：完成入网，灯亮、核读廊留在线投影
                conn.execute(
                    "UPDATE join_sessions SET status='已入网', closed_at=?, detail=? WHERE id=?",
                    (now_iso(), "握手满三步", body.session_id),
                )
                conn.execute(
                    "UPDATE devices SET join_state='已入网' WHERE id=?",
                    (s["device_id"],),
                )
                lamp = conn.execute(
                    "SELECT id FROM online_lamps WHERE device_id=?", (s["device_id"],)
                ).fetchone()
                if lamp:
                    conn.execute(
                        "UPDATE online_lamps SET lamp='亮', updated_at=? WHERE device_id=?",
                        (now_iso(), s["device_id"]),
                    )
                else:
                    conn.execute(
                        "INSERT INTO online_lamps(device_id, lamp, updated_at) VALUES (?,?,?)",
                        (s["device_id"], "亮", now_iso()),
                    )
                conn.execute(
                    "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                    ("在线", s["device_id"], "亮·握手满步", now_iso()),
                )
            else:
                conn.execute(
                    "UPDATE join_sessions SET status='握手中', detail=? WHERE id=?",
                    (f"已至第{n}步", body.session_id),
                )

            row = row_dict(
                conn.execute("SELECT * FROM handshake_steps WHERE id=?", (cur.lastrowid,)).fetchone()
            )
            if decision["kind"] == KIND_EDGE_ADMITTED:
                row["boundary"] = {
                    "basis": decision["basis"],
                    "press_at": decision["press_at"],
                    "deadline_at": decision["deadline_at"],
                    "remaining_at_press": decision["remaining_at_press"],
                    "kind": decision["kind"],
                }
            return row

    # 拒收回执已随事务提交，再统一 409：两种口径下已到期会话的本步都不放行
    raise HTTPException(
        409,
        f"窗已到期·口径{rejection['verdict']['policy']}·本步禁握",
    )
