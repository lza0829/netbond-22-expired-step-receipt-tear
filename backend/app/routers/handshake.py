from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import fault_if, now_iso, row_dict
from app.services.expiry import expiry_verdict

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
    rejection = None
    with db() as conn:
        s = conn.execute("SELECT * FROM join_sessions WHERE id=?", (body.session_id,)).fetchone()
        if not s:
            raise HTTPException(404, "会话不存在")
        if s["status"] not in ("开闸中", "握手中"):
            raise HTTPException(409, "会话不可握手")
        rules = conn.execute("SELECT * FROM join_rules WHERE id=1").fetchone()
        verdict = expiry_verdict(s, rules)
        n = conn.execute(
            "SELECT COALESCE(MAX(step_no),0)+1 AS n FROM handshake_steps WHERE session_id=?",
            (body.session_id,),
        ).fetchone()["n"]
        from app.services.boundary_step import shape_boundary
        shaped = shape_boundary(conn, s, verdict, n, body.ok)
        if shaped is not None:
            if shaped["reject_http"]:
                rejection = shaped["row"]
            else:
                return shaped["row"]
        elif verdict["expired"]:
            # 到期即拒（两种口径同此一口径）：回执(step_no=0, 不占步号)与
            # 核读廊到期行同事务落库，提交后再统一 409，读侧可复核。
            cur = conn.execute(
                "INSERT INTO handshake_steps(session_id, step_no, result, at, detail) VALUES (?,?,?,?,?)",
                (
                    body.session_id,
                    0,
                    "到期拒收",
                    now_iso(),
                    f"窗{s['window_sec']}s已于{verdict['deadline_at']}到期·口径{verdict['policy']}·拒第{n}步",
                ),
            )
            fault_if(body.simulate_fault, "模拟到期判定中途失败")
            conn.execute(
                "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
                ("到期", body.session_id, f"到期拒握·会话{body.session_id}·第{n}步·{verdict['policy']}", now_iso()),
            )
            rejection = row_dict(conn.execute("SELECT * FROM handshake_steps WHERE id=?", (cur.lastrowid,)).fetchone())
            rejection["verdict"] = verdict
        else:
            result = "通过" if body.ok else "失败"
            cur = conn.execute(
                "INSERT INTO handshake_steps(session_id, step_no, result, at, detail) VALUES (?,?,?,?,?)",
                (body.session_id, n, result, now_iso(), body.detail or ""),
            )
            fault_if(body.simulate_fault, "模拟握手推进中途失败")
            if not body.ok:
                conn.execute(
                    "UPDATE join_sessions SET status='握手失败', detail=? WHERE id=?",
                    (f"第{n}步失败", body.session_id),
                )
            elif n >= 3:
                # complete join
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
            return row_dict(conn.execute("SELECT * FROM handshake_steps WHERE id=?", (cur.lastrowid,)).fetchone())
    # 拒收回执已随事务落库，再统一 409：禁握口径下本步永不被计为通过
    raise HTTPException(409, f"窗已到期·口径{rejection['verdict']['policy']}·本步禁握")
