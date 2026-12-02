"""边界步：按下瞬间单一口径（站规硬钉，脚本六）。

题面钉死的三种边界痕迹「三下分开留」，同一步不得半进半出：

* ``boundary_admitted``（三下之一）：按下瞬间窗内尚有剩余（落在不足 1 秒的
  边界带），回执落库前后窗走到零。按选定的**按下瞬间**时刻口径 → 本步与普通
  通过步同一条原子路径记账：``step_no`` 取本会话下一号、回执 ``result`` 随
  设备上报（默认 ``通过``），会话状态/灯/核读投影同事务同跳；即使回执
  ``at`` 晚于截止瞬间，也只按按下锚判定、不改口。
* ``expired_at_press``（三下之二）：按下瞬间剩余已 ``<= 0``（窗先到零再按）
  → 到期拒收：回执 ``step_no=0, result=到期拒收``，不占步号、步号不动，
  事务提交后统一 HTTP 409。
* ``ample``（三下之三，对照）：按下时剩余充足 → 普通推进，不打边界标记、
  不套边界特例。

三处（闸上到期判定 / 廊上窗读数 / 这一步回执）共用路由在请求入口捕获的
同一个时刻锚 ``press_at``。本模块不做奇偶交替、不另存状态、不读第二只钟；
回执上的落库时间只是「另写的钟」，不参与判定。
"""
from __future__ import annotations

from datetime import datetime, timezone

from app.services.expiry import deadline_of, expiry_verdict, to_iso

# 选定的唯一时刻口径：以握手请求「按下」的瞬间为准。
MOMENT_PRESS = "按下瞬间"

# 「闸上把剩余调到还剩不到一秒」的边界带宽度（秒）。
# 仅用于给「按下时仍有剩余」的步打边界钉记；是否放行只看剩余是否 > 0
# （有效区间 [opened_at, opened_at + window_sec)，到达截止即到期）。
EDGE_BAND_SECONDS = 1.0

KIND_EXPIRED = "expired_at_press"
KIND_EDGE_ADMITTED = "boundary_admitted"
KIND_AMPLE = "ample"


def capture_press_at() -> datetime:
    """请求入口的按下时刻：本请求唯一的时刻锚，后续判定一律用它。"""
    return datetime.now(timezone.utc)


def remaining_at(session, now: datetime) -> float:
    """距窗截止瞬间的剩余秒数（精确到微秒，到期后为负）。"""
    return (deadline_of(session) - now).total_seconds()


def classify_press(session, rules, now: datetime | None = None) -> dict:
    """按按下瞬间这一种时刻读完闸上的窗，给出本步分类与唯一判定。

    返回的 ``verdict`` 与 ``expiry_verdict`` 同函数同 ``now`` 口径；路由、
    回执钉记、廊上窗读数都只认这一份结果，避免三处各读各的钟。
    """
    moment = now or capture_press_at()
    verdict = expiry_verdict(session, rules, now=moment)
    remaining = remaining_at(session, moment)

    # 判定与 expiry_verdict 的 expired 同一时刻、同一比较（now >= deadline）。
    if verdict["expired"] or remaining <= 0:
        kind = KIND_EXPIRED
    elif remaining <= EDGE_BAND_SECONDS:
        kind = KIND_EDGE_ADMITTED
    else:
        kind = KIND_AMPLE

    return {
        "basis": MOMENT_PRESS,
        "press_at": to_iso(moment),
        "deadline_at": verdict["deadline_at"],
        "remaining_at_press": round(remaining, 6),
        "kind": kind,
        "verdict": verdict,
    }


def boundary_marker(d: dict, next_no: int, body_detail: str | None = None) -> str:
    """边界放行步的回执 detail：把按下时刻的账钉在回执上，供廊上窗读数复核。"""
    marker = (
        f"边界·按{MOMENT_PRESS}口径·按下剩余{d['remaining_at_press']:.3f}s"
        f"·截止{d['deadline_at']}·第{next_no}步回执与步号同跳"
    )
    return f"{marker}｜{body_detail}" if body_detail else marker


def rejection_detail(d: dict, next_no: int) -> str:
    """到期拒收回执 detail：保留站规口径字样，并钉住按下时刻的剩余账。"""
    v = d["verdict"]
    return (
        f"窗{v['window_sec']}s已于{v['deadline_at']}到期"
        f"·按{MOMENT_PRESS}口径按下剩余{d['remaining_at_press']:.3f}s"
        f"·口径{v['policy']}·拒第{next_no}步·边界不占步号"
    )


def window_reading(step) -> str:
    """廊上的窗读数：从边界回执投影出与回执/步号同一种时刻的读法。

    入参为 handshake_steps 行（sqlite3.Row 或 dict 均可）；读数只陈述该
    回执在按下口径下的步号与结果，不再另起一套到期判定、不另存状态。
    """
    return f"廊窗·{MOMENT_PRESS}口径·步{step['step_no']}·回执{step['result']}"
