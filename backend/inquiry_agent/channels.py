"""Chat channels: Telegram (long polling) and Feishu/Lark (websocket events)."""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import requests

from .core import render_notice_feishu, render_notice_telegram

log = logging.getLogger(__name__)


@dataclass
class IncomingMessage:
    channel: str  # telegram | feishu
    chat_id: str
    text: str
    sender: str = ""


class ChannelError(RuntimeError):
    pass


# ---------------------------------------------------------------- Telegram
class TelegramClient:
    def __init__(self, token: str, proxy: str = ""):
        if not token:
            raise ChannelError("未配置 Telegram Bot Token")
        self.base = f"https://api.telegram.org/bot{token}"
        self.session = requests.Session()
        if proxy:
            self.session.proxies = {"http": proxy, "https": proxy}

    def _call(self, method: str, params: dict[str, Any] | None = None, http_timeout: int = 30) -> Any:
        try:
            resp = self.session.post(f"{self.base}/{method}", json=params or {}, timeout=http_timeout)
        except requests.RequestException as exc:
            raise ChannelError(f"连接 Telegram 失败：{type(exc).__name__}") from exc
        try:
            data = resp.json()
        except ValueError as exc:
            raise ChannelError(f"Telegram HTTP {resp.status_code}") from exc
        if not data.get("ok"):
            err = ChannelError(f"Telegram 错误 {data.get('error_code')}: {data.get('description')}")
            err.code = data.get("error_code")  # type: ignore[attr-defined]
            raise err
        return data.get("result")

    def get_me(self) -> dict:
        return self._call("getMe")

    def send_message(self, chat_id: str, text: str) -> None:
        if not chat_id:
            raise ChannelError("未绑定 Telegram 会话（Chat ID 为空）")
        # Telegram caps messages at 4096 chars.
        for i in range(0, len(text), 4000):
            self._call("sendMessage", {"chat_id": chat_id, "text": text[i : i + 4000], "disable_web_page_preview": True})

    def send_notice(self, chat_id: str, notice: dict, fallback_text: str) -> None:
        if not chat_id:
            raise ChannelError("未绑定 Telegram 会话（Chat ID 为空）")
        html_text = render_notice_telegram(notice)
        if len(html_text) > 4000:
            return self.send_message(chat_id, fallback_text)
        self._call("sendMessage", {"chat_id": chat_id, "text": html_text, "parse_mode": "HTML",
                                   "disable_web_page_preview": True})

    def get_updates(self, offset: int | None, timeout: int = 10) -> list[dict]:
        params: dict[str, Any] = {"timeout": timeout, "allowed_updates": ["message"]}
        if offset is not None:
            params["offset"] = offset
        return self._call("getUpdates", params, http_timeout=timeout + 10) or []


def telegram_listen(token: str, proxy: str, stop: threading.Event, on_message: Callable[[IncomingMessage], None],
                    on_ok: Callable[[], None], on_error: Callable[[str], None]) -> None:
    client = TelegramClient(token, proxy)
    offset: int | None = None
    backoff = 5
    while not stop.is_set():
        try:
            updates = client.get_updates(offset)
            if stop.is_set():
                return  # leave these updates unconfirmed for the next listener
            on_ok()
            backoff = 5
            for upd in updates:
                offset = int(upd["update_id"]) + 1
                msg = upd.get("message") or {}
                text = msg.get("text") or ""
                chat_id = str((msg.get("chat") or {}).get("id", ""))
                if text and chat_id:
                    sender = (msg.get("from") or {}).get("username") or (msg.get("from") or {}).get("first_name") or ""
                    on_message(IncomingMessage("telegram", chat_id, text, sender))
        except ChannelError as exc:
            if getattr(exc, "code", None) == 409:
                on_error("另一个程序正在使用同一个 Telegram Bot（409 冲突），60 秒后重试")
                stop.wait(60)
            else:
                on_error(str(exc))
                stop.wait(backoff)
                backoff = min(backoff * 2, 120)


# ---------------------------------------------------------------- Feishu / Lark
FEISHU_HOSTS = {"feishu": "https://open.feishu.cn", "lark": "https://open.larksuite.com"}


class FeishuClient:
    def __init__(self, app_id: str, app_secret: str, domain: str = "feishu"):
        if not app_id or not app_secret:
            raise ChannelError("未配置飞书 App ID / App Secret")
        self.app_id = app_id
        self.app_secret = app_secret
        self.host = FEISHU_HOSTS.get(domain, FEISHU_HOSTS["feishu"])
        self._token = ""
        self._token_exp = 0.0
        self._lock = threading.Lock()

    def _tenant_token(self) -> str:
        with self._lock:
            if self._token and time.time() < self._token_exp - 120:
                return self._token
            try:
                resp = requests.post(
                    f"{self.host}/open-apis/auth/v3/tenant_access_token/internal",
                    json={"app_id": self.app_id, "app_secret": self.app_secret},
                    timeout=20,
                )
                data = resp.json()
            except (requests.RequestException, ValueError) as exc:
                raise ChannelError(f"连接飞书失败：{type(exc).__name__}") from exc
            if data.get("code") != 0:
                raise ChannelError(f"飞书鉴权失败：{data.get('msg')}（code {data.get('code')}）")
            self._token = data["tenant_access_token"]
            self._token_exp = time.time() + int(data.get("expire", 7200))
            return self._token

    def check(self) -> None:
        self._tenant_token()

    def send_message(self, chat_id: str, text: str) -> None:
        self._send(chat_id, "text", {"text": text})

    def send_notice(self, chat_id: str, notice: dict, fallback_text: str) -> None:
        try:
            self._send(chat_id, "interactive", render_notice_feishu(notice))
        except ChannelError as exc:
            if "code" not in str(exc):  # network problem: let the outbox retry
                raise
            log.warning("飞书卡片被拒绝，改发纯文本：%s", exc)
            self.send_message(chat_id, fallback_text)

    def _send(self, chat_id: str, msg_type: str, content: dict) -> None:
        if not chat_id:
            raise ChannelError("未绑定飞书会话（Chat ID 为空）")
        token = self._tenant_token()
        try:
            resp = requests.post(
                f"{self.host}/open-apis/im/v1/messages",
                params={"receive_id_type": "chat_id"},
                headers={"Authorization": f"Bearer {token}"},
                json={"receive_id": chat_id, "msg_type": msg_type, "content": json.dumps(content, ensure_ascii=False)},
                timeout=20,
            )
            data = resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise ChannelError(f"连接飞书失败：{type(exc).__name__}") from exc
        if data.get("code") != 0:
            raise ChannelError(f"飞书发送失败：{data.get('msg')}（code {data.get('code')}）")


def _feishu_text(content: str) -> str:
    try:
        data = json.loads(content or "{}")
    except ValueError:
        return ""
    text = data.get("text") or ""
    # Strip @mentions such as "@_user_1" in group chats.
    return " ".join(t for t in text.split() if not t.startswith("@_user")).strip()


def feishu_listen(app_id: str, app_secret: str, domain: str, stop: threading.Event,
                  on_message: Callable[[IncomingMessage], None], on_ok: Callable[[], None],
                  on_error: Callable[[str], None]) -> None:
    """Receive bot messages over Feishu's long connection (no public URL needed)."""
    import lark_oapi as lark
    import lark_oapi.ws.client as ws_client

    def handle(data: Any) -> None:
        try:
            msg = data.event.message
            if msg.message_type != "text":
                return
            sender = data.event.sender.sender_id.open_id if data.event.sender and data.event.sender.sender_id else ""
            on_message(IncomingMessage("feishu", msg.chat_id, _feishu_text(msg.content), sender))
        except Exception:
            log.exception("Failed handling Feishu message")

    builder = lark.EventDispatcherHandler.builder("", "").register_p2_im_message_receive_v1(handle)
    # Some installations subscribe to read receipts. Acknowledge them without
    # treating them as review commands or making the SDK retry each event.
    if hasattr(builder, "register_p2_im_message_message_read_v1"):
        builder.register_p2_im_message_message_read_v1(lambda _event: None)
    handler = builder.build()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    # lark-oapi keeps one module-level loop; point it at this thread's loop.
    ws_client.loop = loop
    client = lark.ws.Client(
        app_id, app_secret, event_handler=handler, log_level=lark.LogLevel.WARNING,
        domain=FEISHU_HOSTS.get(domain, FEISHU_HOSTS["feishu"]),
    )

    async def watchdog() -> None:
        # The SDK can retry internally for hours without returning from start().
        disconnected = 0
        while not stop.is_set():
            if client._conn is not None:
                on_ok()
                disconnected = 0
            else:
                disconnected += 1
                if disconnected >= 15:
                    on_error("飞书长连接已断开，正在重连")
            await asyncio.sleep(1)
        loop.stop()

    loop.create_task(watchdog())
    try:
        client.start()
    except RuntimeError:
        # loop.stop() from the watchdog ends run_until_complete this way.
        if not stop.is_set():
            raise
    finally:
        try:
            for task in asyncio.all_tasks(loop):
                task.cancel()
            loop.run_until_complete(client._disconnect())
        except Exception:
            pass
        loop.close()
        if not stop.is_set():
            on_error("飞书长连接意外断开")
