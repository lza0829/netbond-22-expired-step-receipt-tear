"""脚本六：边界这一步的时刻口径——按下瞬间单一口径，三下分开留。

题面钉死：
- ① 按下有剩余、回执落库时窗走到零：听按下 → 必须完成且步号加一，
  回执上的钟晚于截止也不改口；
- ② 按下时已经为零：听同一种按下时刻 → 到期拒收、step_no=0、步号不动；
- ③ 窗内剩余充足：正常完成又加步号，作对照，不套边界。

另核：连着两下同一口径、半截掐掉整体回滚、两台各记各的步号、
改窗/重启不翻旧账、收口与同设备连开两笔不混入这三下。

时刻锚通过 monkeypatch 冻结 ``handshake.capture_press_at`` 做确定性构造；
生产代码仍在请求入口取真实时钟，测试钩子不进 API 表面。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db import connect as db_connect
from app.routers.handshake import StepIn, advance as advance_route
from app.services.expiry import parse_iso, to_iso
import app.routers.handshake as handshake_mod


def _deadline(sid, factory):
    return parse_iso(factory.verdict(sid)["deadline_at"])


def _freeze_press(monkeypatch, moment):
    monkeypatch.setattr(handshake_mod, "capture_press_at", lambda: moment)


def _step_rows(factory, sid):
    return sorted((x for x in factory.steps(sid)), key=lambda x: x["id"])


def _window_rows(factory, sid):
    return [p for p in factory.projections(kind="窗") if p["ref_id"] == sid]


# ── 三下分开留 ──────────────────────────────────────────────────────────────


def test_case1_press_with_remaining_admits_even_if_receipt_clock_past_zero(client, factory, monkeypatch):
    """① 按下时还剩 0.5s（边界带内），回执钟被拨到截止之后：仍按按下算完成、加步号。"""
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("边界一·按下有剩余", "NB-B601")
    s = factory.open_session(d, window_sec=2)
    deadline = _deadline(s, factory)

    _freeze_press(monkeypatch, deadline - timedelta(milliseconds=500))
    receipt_stamp = to_iso(deadline + timedelta(seconds=1))  # 回执上另写的钟晚于零
    monkeypatch.setattr(handshake_mod, "now_iso", lambda: receipt_stamp)

    r = factory.advance(s)
    assert r.status_code == 200, r.text
    row = r.json()

    # 回执与步号同跳：完成 + 步号 1，没有半进半出
    assert row["step_no"] == 1
    assert row["result"] == "通过"
    assert row["detail"].startswith("边界·") and "按下瞬间" in row["detail"]
    assert row["boundary"]["kind"] == "boundary_admitted"
    assert row["boundary"]["remaining_at_press"] == pytest.approx(0.5, abs=1e-6)

    # 落库的那一笔不改口：at 是晚于截止的另写钟，步号/结果仍按按下口径
    saved = [x for x in _step_rows(factory, s) if x["id"] == row["id"]]
    assert len(saved) == 1
    assert saved[0]["step_no"] == 1 and saved[0]["result"] == "通过"
    assert saved[0]["at"] == receipt_stamp

    # 会话水位随这一步前进
    sess = factory.session(s)
    assert sess["status"] == "握手中" and sess["detail"] == "已至第1步"

    # 廊上的窗读数与回执同一种时刻：步1·通过（不是「到期·步1·拒绝」那种拆账）
    wins = _window_rows(factory, s)
    assert len(wins) == 1
    assert "步1" in wins[0]["projection"] and "通过" in wins[0]["projection"]
    assert "按下瞬间" in wins[0]["projection"]


def test_case2_already_zero_at_press_rejects_and_keeps_step_number(client, factory, monkeypatch):
    """② 按下时窗已到零：409 + 到期拒收 step_no=0，步号不动，留拒握到期行。"""
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("边界二·按下已零", "NB-B602")
    s = factory.open_session(d, window_sec=0)
    deadline = _deadline(s, factory)
    assert factory.verdict(s)["expired"] is True

    _freeze_press(monkeypatch, deadline + timedelta(seconds=3))

    r = factory.advance(s)
    assert r.status_code == 409, r.text

    rows = _step_rows(factory, s)
    assert len(rows) == 1
    receipt = rows[0]
    assert receipt["step_no"] == 0          # 不占步号、步号不动
    assert receipt["result"] == "到期拒收"
    assert "到期禁握" in receipt["detail"]  # 站规口径字样不丢
    assert "边界" in receipt["detail"] and "按下瞬间" in receipt["detail"]

    assert factory.session(s)["status"] == "开闸中"  # 拒收不污染会话状态

    expiry_rows = [p for p in factory.projections(kind="到期") if p["ref_id"] == s]
    assert len(expiry_rows) == 1 and "到期拒握" in expiry_rows[0]["projection"]

    wins = _window_rows(factory, s)
    assert len(wins) == 1
    assert "步0" in wins[0]["projection"] and "到期拒收" in wins[0]["projection"]


def test_case3_ample_remaining_is_plain_control_without_boundary_marker(client, factory, monkeypatch):
    """③ 剩余充足：正常完成又加步号，不打边界钉记、不进廊窗读数，作对照。"""
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("边界三·充足对照", "NB-B603")
    s = factory.open_session(d, window_sec=600)
    deadline = _deadline(s, factory)
    _freeze_press(monkeypatch, parse_iso(factory.verdict(s)["opened_at"]) + timedelta(seconds=5))

    r = factory.advance(s)
    assert r.status_code == 200, r.text
    row = r.json()
    assert row["step_no"] == 1 and row["result"] == "通过"
    assert row["detail"] == "" and "boundary" not in row

    assert _window_rows(factory, s) == []
    assert [x["step_no"] for x in _step_rows(factory, s)] == [1]
    assert factory.session(s)["detail"] == "已至第1步"


def test_three_cases_are_kept_as_three_distinct_records(client, factory, monkeypatch):
    """同一场夹具里三下各记各的：①通过占1号带边界钉、②拒收0号、③普通通过1号无钉。"""
    factory.set_rules(expiry_policy="到期禁握")
    da, db_, dc = (
        factory.device("三合甲", "NB-B611"),
        factory.device("三合乙", "NB-B612"),
        factory.device("三合丙", "NB-B613"),
    )
    sa = factory.open_session(da, window_sec=2)
    sb = factory.open_session(db_, window_sec=0)
    sc = factory.open_session(dc, window_sec=600)

    da_dl = _deadline(sa, factory)
    _freeze_press(monkeypatch, da_dl - timedelta(milliseconds=300))
    ra = factory.advance(sa)
    assert ra.status_code == 200 and ra.json()["step_no"] == 1

    # 换时刻锚：乙按下时已零
    _freeze_press(monkeypatch, _deadline(sb, factory) + timedelta(seconds=1))
    rb = factory.advance(sb)
    assert rb.status_code == 409

    _freeze_press(monkeypatch, _deadline(sc, factory) - timedelta(seconds=500))
    rc = factory.advance(sc)
    assert rc.status_code == 200 and rc.json()["step_no"] == 1

    a_rows, b_rows, c_rows = _step_rows(factory, sa), _step_rows(factory, sb), _step_rows(factory, sc)
    assert [(x["step_no"], x["result"]) for x in a_rows] == [(1, "通过")]
    assert "边界" in a_rows[0]["detail"]
    assert [(x["step_no"], x["result"]) for x in b_rows] == [(0, "到期拒收")]
    assert [(x["step_no"], x["result"]) for x in c_rows] == [(1, "通过")]
    assert c_rows[0]["detail"] == ""

    # 廊窗只从两枚边界回执投影：甲一枚（步1通过）、乙一枚（步0拒收），丙没有
    win_all = {(p["ref_id"], p["projection"]) for p in factory.projections(kind="窗")}
    assert any(ref == sa and "步1" in txt for ref, txt in win_all)
    assert any(ref == sb and "步0" in txt for ref, txt in win_all)
    assert not any(ref == sc for ref, _ in win_all)


# ── 连着两下：同一种时刻口径，不许奇偶交替 ─────────────────────────────────


def test_consecutive_boundary_presses_share_one_moment_basis(client, factory, monkeypatch):
    factory.set_rules(expiry_policy="到期禁握")

    # 序列甲：第一下按下尚余 0.4s（放行，步1），第二下按下已过零 0.2s（拒收，步0）
    d = factory.device("连边界·跨零", "NB-B621")
    s = factory.open_session(d, window_sec=2)
    dl = _deadline(s, factory)
    clock = {"now": dl - timedelta(milliseconds=400)}
    monkeypatch.setattr(handshake_mod, "capture_press_at", lambda: clock["now"])

    r1 = factory.advance(s)
    assert r1.status_code == 200, r1.text
    assert (r1.json()["step_no"], r1.json()["result"]) == (1, "通过")

    clock["now"] = dl + timedelta(milliseconds=200)
    r2 = factory.advance(s)
    assert r2.status_code == 409, r2.text

    rows = _step_rows(factory, s)
    assert [(x["step_no"], x["result"]) for x in rows] == [(1, "通过"), (0, "到期拒收")]
    # 不存在两行同一步号却回执相反的拆账
    nos = [x["step_no"] for x in rows if x["result"] == "通过"]
    assert nos == [1]
    assert len(_window_rows(factory, s)) == 2

    # 序列乙：两下都在边界带内（余 0.9s / 0.2s）→ 两下都按按下口径完成，步号 1、2
    d2 = factory.device("连边界·双内", "NB-B622")
    s2 = factory.open_session(d2, window_sec=2)
    dl2 = _deadline(s2, factory)
    seq = iter([dl2 - timedelta(milliseconds=900), dl2 - timedelta(milliseconds=200)])
    monkeypatch.setattr(handshake_mod, "capture_press_at", lambda: next(seq))

    assert factory.advance(s2).status_code == 200
    assert factory.advance(s2).status_code == 200
    rows2 = _step_rows(factory, s2)
    assert [(x["step_no"], x["result"]) for x in rows2] == [(1, "通过"), (2, "通过")]
    assert all("边界" in x["detail"] for x in rows2)
    assert factory.session(s2)["detail"] == "已至第2步"


# ── 半截掐掉：回执已写、步号未动 → 整体回到按下前 ─────────────────────────


def test_boundary_step_midway_kill_rolls_back_to_before_press(client, factory, monkeypatch):
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("掐断·边界", "NB-B631")
    s = factory.open_session(d, window_sec=2)
    dl = _deadline(s, factory)
    clock = {"now": dl - timedelta(milliseconds=500)}
    monkeypatch.setattr(handshake_mod, "capture_press_at", lambda: clock["now"])

    before_session = factory.session(s)
    r = factory.advance(s, simulate_fault=True)  # 回执已插、状态未改时炸
    assert r.status_code == 500, r.text

    assert _step_rows(factory, s) == []
    # 开闸会话投影（kind=会话）本来就在；推进可能产生的到期/窗/在线痕迹必须全退
    assert [
        p for p in factory.projections()
        if p.get("ref_id") == s and p["kind"] in ("到期", "窗", "在线")
    ] == []
    after = factory.session(s)
    assert after["status"] == before_session["status"] == "开闸中"
    assert after["detail"] == before_session["detail"] == "配网窗已开"

    # 钩子复位（不再带 simulate_fault）且时刻回到充足：同一请求确定性成功
    clock["now"] = _deadline(s, factory) - timedelta(seconds=100)
    r = factory.advance(s)
    assert r.status_code == 200, r.text
    rows = _step_rows(factory, s)
    assert [x["step_no"] for x in rows] == [1] and rows[0]["result"] == "通过"


# ── 两台计时互相隔离；做完边界步再改长窗，旧账不改口 ────────────────────────


def test_two_timing_machines_isolated_and_window_extend_keeps_record(client, factory, monkeypatch):
    factory.set_rules(expiry_policy="到期禁握")
    dx, dy = factory.device("甲台", "NB-B641"), factory.device("乙台", "NB-B642")
    sx = factory.open_session(dx, window_sec=2)
    sy = factory.open_session(dy, window_sec=1)
    dlx, dly = _deadline(sx, factory), _deadline(sy, factory)

    seq = iter([dlx - timedelta(milliseconds=500), dly - timedelta(milliseconds=300)])
    monkeypatch.setattr(handshake_mod, "capture_press_at", lambda: next(seq))
    assert factory.advance(sx).status_code == 200
    assert factory.advance(sy).status_code == 200

    x_row = _step_rows(factory, sx)[0]
    y_row = _step_rows(factory, sy)[0]
    assert (x_row["step_no"], x_row["result"]) == (1, "通过")
    assert (y_row["step_no"], y_row["result"]) == (1, "通过")  # 各记各的，不合成一步

    x_snapshot = dict(x_row)
    x_session_snapshot = factory.session(sx)

    # 乙台把自己的剩余再调到边界，推它自己的第二步；甲台已记下的边界步不动
    monkeypatch.setattr(
        handshake_mod, "capture_press_at",
        lambda: dly - timedelta(milliseconds=150),
    )
    assert factory.advance(sy).status_code == 200
    assert [x["step_no"] for x in _step_rows(factory, sy)] == [1, 2]
    assert dict(_step_rows(factory, sx)[0]) == x_snapshot
    assert factory.session(sx)["detail"] == x_session_snapshot["detail"] == "已至第1步"

    # 甲台边界步做完后，时间走过截止 → 切续窗口径并把窗改长：旧回执不改口
    conn = db_connect()
    try:
        stale_opened = to_iso(datetime.now(timezone.utc) - timedelta(seconds=100))
        conn.execute("UPDATE join_sessions SET opened_at=? WHERE id=?", (stale_opened, sx))
        conn.commit()
    finally:
        conn.close()
    factory.set_rules(expiry_policy="到期可续窗")
    r = client.post(f"/api/配网闸/{sx}/续窗", json={"add_sec": 600})
    assert r.status_code == 200, r.text
    assert r.json()["window_sec"] == 602  # 会话快照 2s + 600，改长不溯及旧记法
    assert any(p["projection"] == "续窗·窗2s→602s" for p in factory.projections(kind="会话"))

    x_after = _step_rows(factory, sx)[0]
    assert dict(x_after) == x_snapshot  # 已记下的边界步一字不改
    wins = _window_rows(factory, sx)
    assert len(wins) == 1 and "步1" in wins[0]["projection"] and "通过" in wins[0]["projection"]
    assert factory.verdict(sx)["expired"] is False


# ── 两台同时按下：步号各记各的（线程直调路由，短事务） ─────────────────────


def test_concurrent_two_machines_keep_separate_step_sequences(client, factory):
    dx, dy = factory.device("并发甲", "NB-B651"), factory.device("并发乙", "NB-B652")
    sx = factory.open_session(dx, window_sec=600)
    sy = factory.open_session(dy, window_sec=600)

    def push_three(sid):
        out = []
        for _ in range(3):
            row = advance_route(StepIn(session_id=sid, ok=True))
            out.append((sid, row["step_no"], row["result"]))
        return out

    with ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(push_three, sx), pool.submit(push_three, sy)]
        results = [f.result() for f in futs]

    for out in results:
        assert [no for _, no, res in out] == [1, 2, 3]
        assert all(res == "通过" for _, _, res in out)

    assert [x["step_no"] for x in _step_rows(factory, sx)] == [1, 2, 3]
    assert [x["step_no"] for x in _step_rows(factory, sy)] == [1, 2, 3]
    assert factory.session(sx)["status"] == "已入网" and factory.session(sy)["status"] == "已入网"


# ── 重启只读复核 + 题面声明不写入这三下的两条旁路 ──────────────────────────


def test_restart_reads_records_without_rewriting_step_numbers(client, factory):
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("重启复核", "NB-B661")
    s = factory.open_session(d, window_sec=600)
    assert factory.advance(s).status_code == 200
    before_steps = factory.steps(s)
    before_proj = factory.projections()

    # 模拟进程重新起来：新的 TestClient / 新连接读同一库，启动期不补按、不改步号
    with TestClient(app, raise_server_exceptions=False) as restarted:
        assert restarted.get("/api/健康").status_code == 200
        got_steps = [x for x in restarted.get("/api/握手轨").json() if x["session_id"] == s]
        got_proj = restarted.get("/api/核读廊").json()
        assert got_steps == before_steps
        assert got_proj == before_proj


def test_closed_gate_and_duplicate_open_are_kept_out_of_the_three(client, factory):
    factory.set_rules(expiry_policy="到期禁握")

    # 旁路一：关闸之后再按——收口会话 409 且不产生新回执
    d = factory.device("旁路·关闸", "NB-B671")
    s = factory.open_session(d, window_sec=0)
    assert factory.advance(s).status_code == 409
    assert client.post(f"/api/配网闸/{s}/关闸").status_code == 200

    before = len(factory.steps(s))
    assert factory.advance(s).status_code == 409
    assert len(factory.steps(s)) == before

    # 关闸后再发凭证：收口会话同样拒下发、不留凭证（题面声明的旁路，不进三下）
    ri = factory.issue(d, s)
    assert ri.status_code == 409, ri.text
    assert factory.creds(s) == []

    # 旁路二：同一台在首个会话仍开着时连开两笔——互斥拒开，第二笔 409，
    # 不写入边界三下（与题面声明一致）
    d2 = factory.device("旁路·连开两笔", "NB-B672")
    r1 = client.post("/api/配网闸/开闸", json={"device_id": d2, "window_sec": 600})
    assert r1.status_code == 200, r1.text
    r2 = client.post("/api/配网闸/开闸", json={"device_id": d2, "window_sec": 600})
    assert r2.status_code == 409, r2.text
    assert "互斥" in r2.json()["detail"]
