"""脚本四：刚好到期瞬间 与 到期×关闸交错半截。

约定钉死：有效区间 [开闸时刻, 开闸时刻+窗秒)，到达截止瞬间即已到期。
到期与关闸半截脏态，须能从握手回执与配网闸状态同屏翻出。
"""
from __future__ import annotations


def test_handshake_exactly_at_expiry_moment(client, factory):
    """刚好到期瞬间握手：窗秒=0 的会话开闸瞬间即到期瞬间，本步即拒。"""
    factory.set_rules(expiry_policy="到期禁握")
    d1 = factory.device("瞬间甲", "NB-M001")
    d2 = factory.device("瞬间乙", "NB-M002")

    s1 = factory.open_session(d1, window_sec=0)
    v = factory.verdict(s1)
    assert v["deadline_at"] == v["opened_at"]  # 截止瞬间=开闸瞬间
    assert v["expired"] is True
    assert factory.advance(s1).status_code == 409

    # 对照：窗内（未达截止瞬间）同设备群正常放行
    s2 = factory.open_session(d2, window_sec=600)
    assert factory.verdict(s2)["expired"] is False
    assert factory.advance(s2).status_code == 200


def test_expiry_and_close_interleaved_dirty_state_same_screen(client, factory):
    """到期×关闸交错：脏态从握手回执+配网闸状态+核读廊同屏翻出。"""
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("交错关闸", "NB-M010")
    s = factory.open_session(d, window_sec=0)

    # 到期后推一步被拒（留回执），随即关闸（到期脏态留痕）
    assert factory.advance(s).status_code == 409
    r = client.post(f"/api/配网闸/{s}/关闸")
    assert r.status_code == 200, r.text

    row = factory.session(s)
    assert row["status"] == "已关闸"
    assert "到期" in (row["detail"] or "")  # 配网闸状态屏上的脏态标记

    # 同屏翻出：握手回执（到期拒收）+ 核读廊（关闸到期脏态行）
    assert any(x["result"] == "到期拒收" for x in factory.steps(s))
    assert any(
        p["kind"] == "会话" and p["ref_id"] == s and "到期" in p["projection"]
        for p in factory.projections()
    )

    # 收口后再推：仍拒（会话不可握手），且不再产生新回执
    before = len(factory.steps(s))
    assert factory.advance(s).status_code == 409
    assert len(factory.steps(s)) == before


def test_close_midway_failure_rolls_back(client, factory):
    """到期×关闸半截失败：整体回滚，关闸前水位可同屏翻回。"""
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("关闸半截", "NB-M011")
    s = factory.open_session(d, window_sec=0)

    r = client.post(f"/api/配网闸/{s}/关闸?simulate_fault=true")
    assert r.status_code == 500, r.text

    row = factory.session(s)
    assert row["status"] == "开闸中"  # 半截关闸已回滚
    assert row["closed_at"] is None
    assert not any(
        p["kind"] == "会话" and p["ref_id"] == s and "到期" in p["projection"]
        for p in factory.projections()
    )

    # 复位后关闸成功且脏态留痕
    r = client.post(f"/api/配网闸/{s}/关闸")
    assert r.status_code == 200
    assert "到期" in factory.session(s)["detail"]
