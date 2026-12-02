from __future__ import annotations
from app.db import db, init_schema
from app.services.common import now_iso


def seed_if_empty() -> None:
    with db() as conn:
        init_schema(conn)
        n = conn.execute("SELECT COUNT(*) AS c FROM devices").fetchone()["c"]
        if n:
            return
        conn.execute(
            "INSERT INTO devices(name, serial, join_state, note) VALUES (?,?,?,?)",
            ("廊灯-A1", "NB-1001", "待入网", "客厅边缘灯"),
        )
        conn.execute(
            "INSERT INTO devices(name, serial, join_state, note) VALUES (?,?,?,?)",
            ("温感-B2", "NB-1002", "待入网", "过道温感"),
        )
        conn.execute(
            "INSERT INTO devices(name, serial, join_state, note) VALUES (?,?,?,?)",
            ("门锁-C3", "NB-1003", "已入网", "已配种子"),
        )
        did = conn.execute("SELECT id FROM devices WHERE serial='NB-1003'").fetchone()["id"]
        conn.execute(
            "INSERT INTO online_lamps(device_id, lamp, updated_at) VALUES (?,?,?)",
            (did, "亮", now_iso()),
        )
        conn.execute(
            "INSERT INTO credentials(device_id, session_id, ssid, token_ver, status, issued_at) VALUES (?,?,?,?,?,?)",
            (did, None, "home-edge", 1, "有效", now_iso()),
        )
        conn.execute(
            "INSERT INTO join_rules(id, window_sec, contend, rollback_default, rotate_policy, expiry_policy) VALUES (1,120,'互斥拒开','收回凭证','旧证即废','到期禁握')"
        )
