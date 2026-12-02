"""脚本三：续窗后满步入网 与 禁握连推两步——同夹具、分开记账。

入口链全走：配网规窗秒 → 开闸 → 凭证匣下发 → 握手推进 → 到期 → 续窗 →
满三步 → 在线灯 → 核读廊到期行/窗投影 → 配网闸状态。
"""
from __future__ import annotations

from conftest import wait_expiry


def test_extend_arm_full_join_and_forbid_arm_two_steps_same_fixture(client, factory):
    d_ext = factory.device("续窗臂灯", "NB-A001")
    d_no = factory.device("禁握臂灯", "NB-A002")

    # ── 续窗臂：短窗开闸 → 下发 → 两步通过 → 等到期 → 第三步被拒 → 续窗 → 满步入网灯亮 ──
    factory.set_rules(expiry_policy="到期可续窗", window_sec=120)
    s_ext = factory.open_session(d_ext, window_sec=2)

    r = factory.issue(d_ext, s_ext)
    assert r.status_code == 200, r.text
    assert factory.session(s_ext)["status"] == "握手中"

    for _ in range(2):
        assert factory.advance(s_ext).status_code == 200
    assert factory.session(s_ext)["detail"] == "已至第2步"

    wait_expiry(3.0)  # 把窗长调短制造到期，等它过期
    assert factory.verdict(s_ext)["expired"] is True

    r = factory.advance(s_ext)  # 到期后第三步：拒
    assert r.status_code == 409, r.text
    assert factory.session(s_ext)["status"] == "握手中"  # 未被拒收污染
    assert factory.lamp(d_ext) in (None, "熄")

    r = client.post(f"/api/配网闸/{s_ext}/续窗", json={"add_sec": 600})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["window_sec"] == 602 and body["expired"] is False
    # 延展后核读廊窗投影同跳
    assert any(p["projection"] == "续窗·窗2s→602s" for p in factory.projections(kind="会话"))

    r = factory.advance(s_ext)  # 续窗后第三步：满步入网
    assert r.status_code == 200, r.text
    assert factory.session(s_ext)["status"] == "已入网"
    assert factory.device_row(d_ext)["join_state"] == "已入网"
    assert factory.lamp(d_ext) == "亮"  # 续窗满步后灯亮
    assert any(p["kind"] == "在线" and p["ref_id"] == d_ext for p in factory.projections())

    # 被拒的那一步不占步号：通过步仍是 1,2,3
    passed = sorted(
        (x for x in factory.steps(s_ext) if x["result"] == "通过"),
        key=lambda x: x["step_no"],
    )
    assert [x["step_no"] for x in passed] == [1, 2, 3]
    assert len([x for x in factory.steps(s_ext) if x["result"] == "到期拒收"]) == 1

    # ── 禁握臂：同夹具另一设备另一本账，到期后连推两步都须失败且不亮灯 ──
    factory.set_rules(expiry_policy="到期禁握")
    s_no = factory.open_session(d_no, window_sec=0)

    for _ in range(2):
        r = factory.advance(s_no)
        assert r.status_code == 409, r.text
    receipts = [x for x in factory.steps(s_no) if x["result"] == "到期拒收"]
    assert len(receipts) == 2  # 两步各留一笔拒收回执
    assert factory.session(s_no)["status"] != "已入网"
    assert factory.device_row(d_no)["join_state"] == "待入网"
    assert factory.lamp(d_no) in (None, "熄")  # 不亮灯
    assert not any(p["kind"] == "在线" and p["ref_id"] == d_no for p in factory.projections())

    # 分开记账：两臂互不沾账
    assert factory.session(s_ext)["status"] == "已入网"
    assert factory.lamp(d_ext) == "亮"
    expiry_rows = factory.projections(kind="到期")
    assert any(p["ref_id"] == s_ext and "到期可续窗" in p["projection"] for p in expiry_rows)
    assert sum(1 for p in expiry_rows if p["ref_id"] == s_no and "到期禁握" in p["projection"]) == 2
