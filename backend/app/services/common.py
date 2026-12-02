from __future__ import annotations

import os
from datetime import datetime, timezone

from fastapi import HTTPException


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def row_dict(row) -> dict:
    return dict(row) if row is not None else {}


def fault_if(flag: bool, label: str) -> None:
    """测试钩子：模拟「中途失败」。须 NETBOND_TEST_HOOKS=1 才生效。

    在事务中段抛出，随 db() 整体回滚，用来核「回到判定前水位」。
    """
    if not flag:
        return
    if os.environ.get("NETBOND_TEST_HOOKS") != "1":
        raise HTTPException(400, "测试钩子未启用")
    raise RuntimeError(label)
