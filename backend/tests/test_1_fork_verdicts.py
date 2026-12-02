"""脚本一：到期放行分叉断言。

同一「窗已到期且会话仍未入网」条件下，两臂对「下一步握手是否放行」与
「是否可标已入网」须相反可核；核读廊到期行与握手回执都要能翻出来。
"""
from __future__ import annotations


def test_same_expired_condition_two_arms_opposite_and_auditable(client, factory):
    d_forbid = factory.device("禁握臂灯", "NB-F001")
    d_extend = factory.device("续窗臂灯", "NB-F002")

    # ── 臂一：到期禁握 ─────────────────────────────────────────────
    factory.set_rules(expiry_policy="到期禁握")
    s1 = factory.open_session(d_forbid, window_sec=0)  # 窗秒=0：开闸即到期

    r = factory.advance(s1)
    assert r.status_code == 409, r.text  # 到期后下一步握手不放行

    v1 = factory.verdict(s1)
    assert v1["expired"] is True
    assert v1["would_admit_step"] is False
    assert v1["can_extend"] is False  # 禁握臂没有续窗活路

    # 续窗路在禁握口径下必须不存在
    r = client.post(f"/api/配网闸/{s1}/续窗", json={"add_sec": 600})
    assert r.status_code == 409, r.text

    # 到期后补下发同听一种口径：拒
    r = factory.issue(d_forbid, s1)
    assert r.status_code == 409, r.text
    assert factory.creds(s1) == []

    # 永不可标已入网，灯永不亮
    assert factory.session(s1)["status"] != "已入网"
    assert factory.device_row(d_forbid)["join_state"] == "待入网"
    assert factory.lamp(d_forbid) in (None, "熄")

    # 读侧可复核：握手回执 + 核读廊到期行（拒握与拒下发各一行）
    receipts = [s for s in factory.steps(s1) if s["result"] == "到期拒收"]
    assert len(receipts) == 1 and receipts[0]["step_no"] == 0
    assert "到期禁握" in receipts[0]["detail"]
    expiry_rows = factory.projections(kind="到期")
    assert any(p["ref_id"] == s1 and "到期拒握" in p["projection"] for p in expiry_rows)
    assert any(p["ref_id"] == s1 and "到期拒下发" in p["projection"] for p in expiry_rows)

    # ── 臂二：到期可续窗（同一初始条件）─────────────────────────────
    factory.set_rules(expiry_policy="到期可续窗")
    s2 = factory.open_session(d_extend, window_sec=0)

    r = factory.advance(s2)
    assert r.status_code == 409, r.text  # 到期当下同样拒：单一口径，不许双花

    v2 = factory.verdict(s2)
    assert v2["expired"] is True
    assert v2["would_admit_step"] is False
    assert v2["can_extend"] is True  # 分叉点：与臂一相反

    # 延展续窗后再握：放行
    r = client.post(f"/api/配网闸/{s2}/续窗", json={"add_sec": 600})
    assert r.status_code == 200, r.text
    v2b = factory.verdict(s2)
    assert v2b["expired"] is False and v2b["would_admit_step"] is True

    # 到期后补下发：续窗后放行（与臂一相反）
    r = factory.issue(d_extend, s2)
    assert r.status_code == 200, r.text

    for _ in range(3):
        r = factory.advance(s2)
        assert r.status_code == 200, r.text

    # 可标已入网、灯亮：与臂一相反可核
    assert factory.session(s2)["status"] == "已入网"
    assert factory.device_row(d_extend)["join_state"] == "已入网"
    assert factory.lamp(d_extend) == "亮"

    # 两臂账目各自独立：臂一仍是拒收一笔，臂二回执+满步各归各会话
    assert factory.session(s1)["status"] != "已入网"
    assert factory.lamp(d_forbid) in (None, "熄")
    passed = [s for s in factory.steps(s2) if s["result"] == "通过"]
    assert [s["step_no"] for s in sorted(passed, key=lambda x: x["step_no"])] == [1, 2, 3]


def test_forbid_arm_expired_session_stays_dead_forever(client, factory):
    """禁握臂：到期后连推多少步都拒，且永不入网、永不亮灯。"""
    factory.set_rules(expiry_policy="到期禁握")
    d = factory.device("禁握常拒", "NB-F010")
    s = factory.open_session(d, window_sec=0)
    for _ in range(3):
        assert factory.advance(s).status_code == 409
    assert len([x for x in factory.steps(s) if x["result"] == "到期拒收"]) == 3
    assert factory.session(s)["status"] == "开闸中"  # 未被污染成别的终态
    assert factory.device_row(d)["join_state"] == "待入网"
    assert factory.lamp(d) in (None, "熄")
