"""配网栓·到期口径测试夹具。

- 每测试一个干净库（临时文件，NETBOND_DB 在导入 app 前指向它）。
- NETBOND_TEST_HOOKS=1 打开 simulate_fault 中途失败钩子。
- factory 提供入口链快捷操作：配网规窗秒 → 开闸 → 下发 → 握手推进 → 在线灯 → 核读廊。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="netbond-test-")
os.environ["NETBOND_DB"] = str(Path(_TMP) / "test.db")
os.environ["NETBOND_TEST_HOOKS"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # backend/

import pytest
from fastapi.testclient import TestClient

from app.main import app  # noqa: E402  (env 须先就位)
from app.db import connect  # noqa: E402

TABLES = (
    "handshake_steps",
    "verify_proj",
    "rollback_marks",
    "rotate_jobs",
    "credentials",
    "online_lamps",
    "join_sessions",
    "devices",
    "join_rules",
)


@pytest.fixture(autouse=True)
def fresh_db():
    conn = connect()
    try:
        for t in TABLES:
            conn.execute(f"DELETE FROM {t}")
        conn.execute(
            "INSERT INTO join_rules(id, window_sec, contend, rollback_default, rotate_policy, expiry_policy)"
            " VALUES (1, 120, '互斥拒开', '收回凭证', '旧证即废', '到期禁握')"
        )
        conn.commit()
    finally:
        conn.close()
    yield


@pytest.fixture
def client():
    # 钩子抛 RuntimeError 时应表现为 500，而不是在测试里炸出异常。
    # 以上下文方式持有同一个 TestClient/ASGI 门户，避免逐请求重建门户的
    # 额外时延——短窗边界用例（如 window_sec=2 连推两步）对请求耗时敏感。
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


class Factory:
    def __init__(self, client):
        self.c = client

    # --- 写入口 ---
    def device(self, name="设备", serial=None):
        serial = serial or f"NB-{uuid.uuid4().hex[:8]}"
        r = self.c.post("/api/待入网册", json={"name": name, "serial": serial})
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def set_rules(self, **kw):
        r = self.c.post("/api/配网规", json=kw)
        assert r.status_code == 200, r.text
        return r.json()

    def open_session(self, device_id, window_sec=None):
        body = {"device_id": device_id}
        if window_sec is not None:
            body["window_sec"] = window_sec
        r = self.c.post("/api/配网闸/开闸", json=body)
        assert r.status_code == 200, r.text
        return r.json()["id"]

    def issue(self, device_id, session_id, ssid="home-edge"):
        return self.c.post("/api/凭证匣/下发", json={"device_id": device_id, "session_id": session_id, "ssid": ssid})

    def advance(self, session_id, **kw):
        return self.c.post("/api/握手轨/推进一步", json={"session_id": session_id, "ok": True, **kw})

    # --- 读侧复核 ---
    def session(self, sid):
        r = self.c.get("/api/配网闸")
        assert r.status_code == 200
        for row in r.json():
            if row["id"] == sid:
                return row
        raise AssertionError(f"会话{sid}不存在")

    def verdict(self, sid):
        r = self.c.get(f"/api/配网闸/{sid}/到期判定")
        assert r.status_code == 200, r.text
        return r.json()

    def steps(self, sid):
        return [s for s in self.c.get("/api/握手轨").json() if s["session_id"] == sid]

    def projections(self, kind=None):
        rows = self.c.get("/api/核读廊").json()
        return [p for p in rows if kind is None or p["kind"] == kind]

    def device_row(self, did):
        for d in self.c.get("/api/待入网册").json():
            if d["id"] == did:
                return d
        raise AssertionError(f"设备{did}不存在")

    def lamp(self, did):
        for l in self.c.get("/api/在线灯").json():
            if l["device_id"] == did:
                return l["lamp"]
        return None

    def creds(self, sid):
        return [c for c in self.c.get("/api/凭证匣").json() if c["session_id"] == sid]


@pytest.fixture
def factory(client):
    return Factory(client)


def wait_expiry(seconds=3.0):
    """把窗长调短制造到期后，等它真正过期。"""
    time.sleep(seconds)
