"""脚本二：到期与握手交错半截。

到期判定与握手推进若中途失败，必须回到到期判定前水位：
无回执、无核读廊到期行、会话状态分毫未动；钩子复位后行为确定。
"""
from __future__ import annotations


def test_expiry_rejection_midway_failure_rolls_back(client, factory):
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("交错甲", "NB-I001")
    s = factory.open_session(d, window_sec=0)  # 已到期

    before_steps = factory.steps(s)
    before_proj = factory.projections()
    before_session = factory.session(s)

    # 到期判定半截失败（回执已写、到期行未写时炸）
    r = factory.advance(s, simulate_fault=True)
    assert r.status_code == 500, r.text

    # 回到到期判定前水位：三处同屏翻回，分毫未动
    assert factory.steps(s) == before_steps
    assert factory.projections() == before_proj
    assert factory.session(s) == before_session
    assert factory.session(s)["status"] == "开闸中"

    # 钩子复位后同一请求得到确定性拒收：回执+到期行各一
    r = factory.advance(s)
    assert r.status_code == 409
    assert len([x for x in factory.steps(s) if x["result"] == "到期拒收"]) == 1
    assert len([p for p in factory.projections(kind="到期") if p["ref_id"] == s]) == 1


def test_successful_step_midway_failure_rolls_back(client, factory):
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("交错乙", "NB-I002")
    s = factory.open_session(d, window_sec=600)  # 窗内

    # 握手推进半截失败（步已插、状态未改时炸）
    r = factory.advance(s, simulate_fault=True)
    assert r.status_code == 500, r.text

    # 回到判定前水位：无步、状态未前进
    assert factory.steps(s) == []
    assert factory.session(s)["status"] == "开闸中"

    # 复位后正常推进
    r = factory.advance(s)
    assert r.status_code == 200
    assert factory.session(s)["status"] == "握手中"
    assert [x["step_no"] for x in factory.steps(s)] == [1]


def test_extend_midway_failure_rolls_back_to_pre_verdict(client, factory):
    """半截续窗失败须退回到期判定前水位：窗秒快照不动、仍到期、无投影。"""
    factory.set_rules(expiry_policy="到期可续窗")
    d = factory.device("交错丙", "NB-I003")
    s = factory.open_session(d, window_sec=0)

    before = factory.session(s)
    r = client.post(f"/api/配网闸/{s}/续窗", json={"add_sec": 600, "simulate_fault": True})
    assert r.status_code == 500, r.text

    after = factory.session(s)
    assert after["window_sec"] == before["window_sec"] == 0
    assert after["detail"] == before["detail"]
    assert factory.verdict(s)["expired"] is True
    assert not any("续窗" in p["projection"] for p in factory.projections())

    # 复位后续窗成功，窗投影同跳
    r = client.post(f"/api/配网闸/{s}/续窗", json={"add_sec": 600})
    assert r.status_code == 200
    assert r.json()["window_sec"] == 600
    assert factory.verdict(s)["expired"] is False
    assert any(p["projection"] == "续窗·窗0s→600s" for p in factory.projections(kind="会话"))


def test_hooks_disabled_without_env(client, factory, monkeypatch):
    """钩子未启用时 simulate_fault 不得生效（防误触）。"""
    monkeypatch.setenv("NETBOND_TEST_HOOKS", "0")
    d = factory.device("交错丁", "NB-I004")
    s = factory.open_session(d, window_sec=600)
    r = factory.advance(s, simulate_fault=True)
    assert r.status_code == 400, r.text
    assert factory.steps(s) == []
    assert factory.session(s)["status"] == "开闸中"
