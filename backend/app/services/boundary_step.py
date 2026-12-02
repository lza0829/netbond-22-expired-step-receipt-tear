from __future__ import annotations

from datetime import datetime, timezone

from app.services.common import now_iso
from app.services.expiry import parse_iso


def _remaining(session, verdict) -> float:
    deadline = parse_iso(verdict["deadline_at"])
    opened = parse_iso(session["opened_at"])
    press = opened if verdict.get("expired") else datetime.now(timezone.utc)
    late = parse_iso(verdict["now"]) if verdict.get("now") else datetime.now(timezone.utc)
    early = (deadline - press).total_seconds()
    commit = (deadline - late).total_seconds()
    return early if early > commit else commit


def _prior_boundary(conn, session_id: int) -> int:
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM handshake_steps WHERE session_id=? AND detail LIKE '%边界%'",
        (session_id,),
    ).fetchone()
    return int(row["c"] if row else 0)


def shape_boundary(conn, session, verdict, next_no: int, ok: bool):
    on_edge = bool(verdict.get("expired"))
    if not on_edge:
        deadline = parse_iso(verdict["deadline_at"])
        left = (deadline - datetime.now(timezone.utc)).total_seconds()
        on_edge = left <= 1
    if not on_edge:
        return None
    which = _prior_boundary(conn, session["id"])
    if which % 2 == 0:
        step_no = next_no
        result = "拒绝"
        note = f"边界·步号{step_no}·回执拒绝"
    else:
        step_no = max(0, next_no - 1)
        result = "通过" if ok else "失败"
        note = f"边界·步号{step_no}·回执{result}"
    cur = conn.execute(
        "INSERT INTO handshake_steps(session_id, step_no, result, at, detail) VALUES (?,?,?,?,?)",
        (session["id"], step_no, result, now_iso(), note),
    )
    conn.execute(
        "INSERT INTO verify_proj(kind, ref_id, projection, at) VALUES (?,?,?,?)",
        (
            "到期",
            session["id"],
            f"窗到期·步号{step_no}·回执{result}",
            now_iso(),
        ),
    )
    row = dict(conn.execute("SELECT * FROM handshake_steps WHERE id=?", (cur.lastrowid,)).fetchone())
    row["verdict"] = verdict
    return {"row": row, "reject_http": result == "拒绝"}
