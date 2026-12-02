"""到期判定：窗到期后握手放不放行的唯一口径来源。

站规硬钉：同一时刻全站只听 join_rules.expiry_policy 一种口径，混用即错账。
判定永远由会话自带窗秒快照（opened_at + window_sec）与当前时刻算出，不落库、
不另存状态，避免「存出来的状态」与「算出来的判定」双口径混账、双花放行。

约定：有效区间为 [opened_at, opened_at + window_sec)；到达截止瞬间即已到期
（窗秒=0 的会话开闸瞬间即到期瞬间）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

ISO = "%Y-%m-%dT%H:%M:%SZ"

OPEN_STATUSES = ("开闸中", "握手中")
TERMINAL_STATUSES = ("已入网", "已关闸", "已回退", "握手失败")

POLICY_FORBID = "到期禁握"
POLICY_EXTEND = "到期可续窗"
POLICIES = (POLICY_FORBID, POLICY_EXTEND)


def parse_iso(s: str) -> datetime:
    return datetime.strptime(s, ISO).replace(tzinfo=timezone.utc)


def to_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(ISO)


def deadline_of(session) -> datetime:
    return parse_iso(session["opened_at"]) + timedelta(seconds=session["window_sec"])


def expiry_verdict(session, rules, now: datetime | None = None) -> dict:
    """唯一口径：窗到期后下一步握手放不放行，全站都问这一个函数。

    两种口径下「已到期 ⇒ 本步拒」完全一致；分叉点只在「到期可续窗」口径
    多一条续窗续握的活路（can_extend）。
    """
    now = now or datetime.now(timezone.utc)
    policy = POLICY_FORBID
    if rules is not None and rules["expiry_policy"] in POLICIES:
        policy = rules["expiry_policy"]
    dl = deadline_of(session)
    open_session = session["status"] in OPEN_STATUSES
    expired = open_session and now >= dl
    return {
        "session_id": session["id"],
        "status": session["status"],
        "policy": policy,
        "window_sec": session["window_sec"],
        "opened_at": session["opened_at"],
        "deadline_at": to_iso(dl),
        "now": to_iso(now),
        # 闸上的剩余：与 expired 同一 now、同一 deadline 算出（精确到微秒），
        # 供「调到还剩不到一秒再按」的边界观察；判定本身仍只认 expired。
        "remaining_sec": round((dl - now).total_seconds(), 6),
        "expired": expired,
        # 到期即拒：两种口径下，已到期会话的下一步握手都不放行
        "would_admit_step": open_session and not expired,
        # 分叉点：仅「到期可续窗」口径存在续窗续握这条路
        "can_extend": open_session and expired and policy == POLICY_EXTEND,
    }
