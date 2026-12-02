"""脚本五：配网规窗秒改动 与 到期判定的隔离。

- 到期后改配网规窗长：不溯及已开会话（会话自带窗秒快照说了算）。
- 空闲无会话时改窗秒：不得误伤他设备到期判定与账。
- 在途改窗长（已开会话被新规追溯）另题，不在本题断言范围。
"""
from __future__ import annotations


def test_rule_window_change_after_expiry_does_not_revive(client, factory):
    factory.set_rules(expiry_policy="到期禁握", window_sec=120)
    d1 = factory.device("改规甲", "NB-R001")
    d2 = factory.device("改规乙", "NB-R002")

    s1 = factory.open_session(d1, window_sec=0)  # 已到期
    assert factory.verdict(s1)["expired"] is True

    # 到期后改配网规窗长：旧会话不复活（快照口径）
    factory.set_rules(window_sec=9999)
    v = factory.verdict(s1)
    assert v["expired"] is True
    assert v["window_sec"] == 0
    assert factory.advance(s1).status_code == 409

    # 新开会话才吃新窗长
    s2 = factory.open_session(d2)
    assert factory.session(s2)["window_sec"] == 9999
    assert factory.verdict(s2)["expired"] is False
    assert factory.advance(s2).status_code == 200


def test_idle_window_change_no_collateral(client, factory):
    """空闲无会话时改窗秒：他设备到期判定、账、灯分毫不动。"""
    d1 = factory.device("空闲甲", "NB-R010")
    d2 = factory.device("空闲乙", "NB-R011")

    # 甲先经历一段「到期→关闸」，随后全场空闲无会话
    s1 = factory.open_session(d1, window_sec=0)
    assert factory.advance(s1).status_code == 409
    assert client.post(f"/api/配网闸/{s1}/关闸").status_code == 200
    before_s1 = factory.session(s1)
    before_devices = client.get("/api/待入网册").json()
    before_proj = factory.projections()

    # 空闲中反复改窗秒
    factory.set_rules(window_sec=1)
    factory.set_rules(window_sec=3600)

    # 甲的历史会话与他设备账分毫未动
    assert factory.session(s1) == before_s1
    assert client.get("/api/待入网册").json() == before_devices
    assert factory.projections() == before_proj
    assert factory.lamp(d1) in (None, "熄")

    # 乙此时开闸吃新窗长，正常推进，不背甲的到期
    s2 = factory.open_session(d2)
    assert factory.session(s2)["window_sec"] == 3600
    assert factory.verdict(s2)["expired"] is False
    assert factory.advance(s2).status_code == 200
    assert factory.device_row(d1)["join_state"] == "待入网"


def test_expiry_policy_validation(client, factory):
    """口径只留两个合法值，混入口径直接拒。"""
    r = client.post("/api/配网规", json={"expiry_policy": "看心情"})
    assert r.status_code == 400, r.text
    r = client.post("/api/配网规", json={"window_sec": -5})
    assert r.status_code == 400, r.text
    rules = client.get("/api/配网规").json()
    assert rules["expiry_policy"] == "到期禁握"  # 默认口径未被污染
    assert rules["window_sec"] == 120
