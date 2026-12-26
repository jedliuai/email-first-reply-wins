import asyncio
import json
import socket
import threading
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from inquiry_agent import workers
from inquiry_agent.api import create_app
from inquiry_agent.auth import Auth
from inquiry_agent.mailbox import FetchResult, MailClient, TransientMailError
from inquiry_agent.settings import Config
from conftest import raw_email


def test_feishu_receipts_are_not_commands(monkeypatch):
    import lark_oapi as lark
    import lark_oapi.ws.client as ws
    from inquiry_agent.channels import feishu_listen

    stop = threading.Event()
    messages, connected, errors = [], [], []
    previous_loop = asyncio.get_event_loop_policy().get_event_loop()
    monkeypatch.setattr(ws, "loop", ws.loop)

    class LocalClient:
        def __init__(self, *args, event_handler, **kwargs):
            self.handler = event_handler
            self._conn = object()

        def start(self):
            ws.loop.run_until_complete(asyncio.sleep(0))
            for kind in ("im.message.message_read_v1", "im.message.receive_v1"):
                self.handler.do_without_validation(json.dumps({
                    "schema": "2.0", "header": {"event_type": kind},
                    "event": {"message": {"message_type": "text", "chat_id": "test",
                                           "content": json.dumps({"text": "帮助"})}},
                }).encode())
            stop.set()

        async def _disconnect(self):
            pass

    monkeypatch.setattr(lark.ws, "Client", LocalClient)
    try:
        feishu_listen("app", "secret", "feishu", stop, messages.append,
                      lambda: connected.append(True), errors.append)
    finally:
        asyncio.set_event_loop(previous_loop)
    assert connected and not errors
    assert [msg.text for msg in messages] == ["帮助"]


def test_external_checks(monkeypatch):
    cfg = Config(notify_channel="feishu", feishu_app_id="app", feishu_app_secret="secret",
                 feishu_domain="feishu", deepseek_api_key="key", deepseek_base_url="https://ai.example:8443")
    connect = MagicMock(side_effect=[socket.gaierror(-3, "DNS"), TimeoutError(), MagicMock(), MagicMock()])
    monkeypatch.setattr(socket, "create_connection", connect)
    assert workers.check_endpoints(cfg) == ["AI DNS 解析失败", "飞书 服务连接失败"]
    assert connect.call_args_list[0].args == (("ai.example", 8443),)
    assert workers.check_endpoints(cfg) == []
    cfg.update(paused=True, notify_channel="none")
    assert workers.check_endpoints(cfg) == []
    assert connect.call_count == 4


def test_failed_download_does_not_skip_a_uid(monkeypatch):
    client = MailClient({})
    conn = MagicMock()
    monkeypatch.setattr(client, "_imap", lambda: conn)
    conn.select.return_value = ("OK", [])
    conn.response.side_effect = lambda name: (name, [b"5" if name == "UIDVALIDITY" else b"104"])
    conn.uid.side_effect = [
        ("OK", [b"101 102 103"]), ("OK", [(b"x", b"mail")]), ("OK", [None]),
        ("OK", [b"102 103"]), ("NO", []), ("NO", []),
    ]
    assert client.fetch_new("INBOX", 100, 5).messages == [(101, b"mail")]
    with pytest.raises(TransientMailError, match="102"):
        client.fetch_new("INBOX", 101, 5)
    with pytest.raises(TransientMailError, match="查询"):
        client.fetch_new("INBOX", 101, 5)
    conn.response.side_effect = lambda name: (name, [None])
    with pytest.raises(TransientMailError, match="UIDVALIDITY"):
        client.fetch_new("INBOX", 101, 5)
    assert conn.logout.call_count == 4


def test_health_alarm_and_recovery(agent):
    sup = workers.Supervisor(agent)
    c = TestClient(create_app(agent, sup, Auth(agent.settings), None))
    st = sup.status["mail"] = workers.WorkerStatus("mail", "邮件监控")
    st.error("private server details")
    assert c.get("/api/health").status_code == 200
    st.failed_since -= 61
    st.error("still failing")
    r = c.get("/api/health")
    assert r.status_code == 503 and r.json()["degraded"] == ["mail"]
    assert "private" not in r.text and "failing" not in r.text
    agent.enqueue_chat("telegram", "keep")
    sup._report_health()
    sup._report_health()
    assert agent.db.scalar("SELECT count(*) FROM outbox") == 2
    st.ok()
    sup._report_health()
    assert c.get("/api/health").status_code == 200
    rows = agent.db.all("SELECT text,status FROM outbox ORDER BY id")
    assert rows[0] == {"text": "keep", "status": "pending"}
    assert rows[1]["status"] == "cancelled" and "告警" in rows[1]["text"]
    assert rows[2]["status"] == "pending" and "解除" in rows[2]["text"]
    st.heartbeat -= 1000
    assert "mail" in sup.problems()
    sup._disable("mail", "邮件监控", "已暂停")
    assert sup.problems() == {}


def test_failed_save_retries_without_skipping_and_logs_outage_once(agent, monkeypatch):
    agent.settings.update({"monitor_folders": ["INBOX"]})
    agent.db.run("INSERT INTO mailbox_state(folder,uidvalidity,last_uid) VALUES ('INBOX',5,100)")
    sup = workers.Supervisor(agent)
    client = MagicMock()
    monkeypatch.setattr(workers, "MailClient", lambda cfg: client)
    batch = [(i, raw_email(message_id=f"<{i}@example.com>")) for i in range(101, 104)]
    client.fetch_new.side_effect = [TransientMailError("DNS"), TransientMailError("DNS"),
                                    FetchResult(5, 103, batch), FetchResult(5, 103, batch[1:])]
    ingest = agent.ingest
    called = []

    def save(folder, validity, uid, raw):
        called.append(uid)
        if uid == 102 and called.count(102) == 1:
            raise OSError()
        return ingest(folder, validity, uid, raw)

    monkeypatch.setattr(agent, "ingest", save)
    stop = threading.Event()
    positions = []

    def wait(seconds):
        positions.append(agent.db.scalar("SELECT last_uid FROM mailbox_state"))
        if len(positions) == 4:
            stop.set()

    monkeypatch.setattr(stop, "wait", wait)
    sup._mail_loop(stop, workers.WorkerStatus("mail", "邮件监控"))
    assert positions == [100, 100, 101, 103]
    assert called == [101, 102, 102, 103]
    assert agent.db.scalar("SELECT count(*) FROM emails") == 3
    events = agent.db.all("SELECT level,detail FROM events WHERE source='mail' ORDER BY id")
    assert [e["level"] for e in events] == ["warning", "warning", "info"]
    assert "DNS" in events[0]["detail"] and "102" in events[1]["detail"]
