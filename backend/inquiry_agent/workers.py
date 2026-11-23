"""Background workers and the supervisor that (re)starts them on config changes."""
from __future__ import annotations

import logging
import queue
import threading
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable

from .channels import feishu_listen, telegram_listen
from .mailbox import MailAuthError, MailClient, TransientMailError
from .service import Agent

log = logging.getLogger(__name__)

# Settings that require restarting the workers when they change.
RELOAD_KEYS = {
    "email_account", "email_password", "imap_host", "imap_port", "monitor_folders", "imap_timeout_seconds",
    "notify_channel", "telegram_bot_token", "telegram_proxy", "feishu_domain", "feishu_app_id", "feishu_app_secret",
    "analyzer_concurrency", "paused",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class WorkerStatus:
    name: str
    label: str
    state: str = "stopped"  # running | idle | paused | error | stopped | disabled
    detail: str = ""
    last_ok_at: str | None = None
    last_error: str | None = None
    last_error_at: str | None = None
    counters: dict[str, int] = field(default_factory=dict)

    def ok(self, detail: str | None = None, state: str = "running") -> None:
        self.state = state
        self.last_ok_at = _now()
        if detail is not None:
            self.detail = detail

    def error(self, message: str) -> None:
        self.state = "error"
        self.last_error = message[:500]
        self.last_error_at = _now()

    def bump(self, key: str, n: int = 1) -> None:
        self.counters[key] = self.counters.get(key, 0) + n


class Supervisor:
    def __init__(self, agent: Agent):
        self.agent = agent
        self.status: dict[str, WorkerStatus] = {}
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._reload_pending = threading.Event()
        agent.settings.on_change(self._on_settings_change)

    # ---------------------------------------------------------------- lifecycle
    def _on_settings_change(self, keys: set[str]) -> None:
        if keys & RELOAD_KEYS:
            self.request_reload()

    def request_reload(self) -> None:
        if self._reload_pending.is_set():
            return
        self._reload_pending.set()
        threading.Thread(target=self._reload, name="reload", daemon=True).start()

    def _reload(self) -> None:
        time.sleep(1)  # coalesce bursts of setting writes
        with self._lock:
            self._reload_pending.clear()
            self._stop_locked()
            self._start_locked()
        self.agent.events.info("system", "配置已更新，后台任务已重启")

    def start(self) -> None:
        with self._lock:
            reset = self.agent.reset_stuck()
            if reset:
                log.info("Reset %s emails stuck in analyzing", reset)
            self._start_locked()

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

    def _stop_locked(self) -> None:
        self._stop.set()
        for t in self._threads:
            t.join(timeout=3)
        self._threads = []
        for st in self.status.values():
            if st.state != "disabled":
                st.state = "stopped"

    def _spawn(self, name: str, label: str, fn: Callable[[threading.Event, WorkerStatus], None], stop: threading.Event) -> None:
        st = self.status.get(name) or WorkerStatus(name, label)
        st.label, st.state, st.detail = label, "running", ""
        self.status[name] = st

        def runner() -> None:
            while not stop.is_set():
                try:
                    fn(stop, st)
                    return
                except Exception as exc:  # crash guard: log, back off, restart the loop
                    st.error(f"{type(exc).__name__}: {exc}")
                    self.agent.events.error(name, f"{label}异常，30 秒后自动重启", traceback.format_exc())
                    stop.wait(30)

        t = threading.Thread(target=runner, name=name, daemon=True)
        t.start()
        self._threads.append(t)

    def _disable(self, name: str, label: str, reason: str) -> None:
        st = self.status.get(name) or WorkerStatus(name, label)
        st.label, st.state, st.detail = label, "disabled", reason
        self.status[name] = st

    def _start_locked(self) -> None:
        self._stop = stop = threading.Event()
        cfg = self.agent.cfg
        for name in [n for n in self.status if n.startswith("analyzer-")]:
            del self.status[name]
        paused = bool(cfg.get("paused"))
        mail_ready = all(cfg.get(k) for k in ("imap_host", "email_account", "email_password"))
        if paused:
            self._disable("mail", "邮件监控", "已暂停")
            self._disable("analyzer-1", "AI 分析", "已暂停")
        elif not mail_ready:
            self._disable("mail", "邮件监控", "请先在设置里填写邮箱信息")
            self._disable("analyzer-1", "AI 分析", "等待邮箱配置")
        else:
            self._spawn("mail", "邮件监控", self._mail_loop, stop)
            n = max(1, min(4, int(cfg.analyzer_concurrency or 1)))
            for i in range(1, n + 1):
                self._spawn(f"analyzer-{i}", f"AI 分析 {i}" if n > 1 else "AI 分析", self._analyzer_loop, stop)
        self._spawn("notifier", "消息推送", self._notifier_loop, stop)
        self._spawn("commands", "指令处理", self._command_loop, stop)
        self._spawn("cleanup", "数据清理", self._cleanup_loop, stop)

        channels = cfg.channels()
        if "telegram" in channels and cfg.telegram_bot_token:
            self._spawn("telegram", "Telegram 监听", self._telegram_loop, stop)
        else:
            self._disable("telegram", "Telegram 监听", "未启用" if "telegram" not in channels else "未填写 Bot Token")
        if "feishu" in channels and cfg.feishu_app_id and cfg.feishu_app_secret:
            self._spawn("feishu", "飞书监听", self._feishu_loop, stop)
        else:
            self._disable("feishu", "飞书监听", "未启用" if "feishu" not in channels else "未填写 App ID / Secret")

    def snapshot(self) -> list[dict]:
        order = ["mail", "analyzer", "notifier", "telegram", "feishu", "commands", "cleanup"]

        def key(st: WorkerStatus) -> tuple[int, str]:
            base = st.name.split("-")[0]
            return (order.index(base) if base in order else 99, st.name)

        return [vars(st).copy() for st in sorted(self.status.values(), key=key)]

    # ---------------------------------------------------------------- loops
    def _mail_loop(self, stop: threading.Event, st: WorkerStatus) -> None:
        agent = self.agent
        while not stop.is_set():
            cfg = agent.cfg
            client = MailClient(cfg)
            more = False
            errors = []
            auth_failed = False
            for folder in cfg.monitor_folders:
                if stop.is_set():
                    return
                state = agent.db.one("SELECT * FROM mailbox_state WHERE folder=%s", (folder,))
                try:
                    res = client.fetch_new(
                        folder,
                        state["last_uid"] if state else None,
                        state["uidvalidity"] if state else None,
                    )
                except TransientMailError as exc:
                    errors.append(f"{folder}: 网络波动 {exc}")
                    continue
                except MailAuthError as exc:
                    auth_failed = True
                    errors.append(f"{folder}: {exc}")
                    break
                except Exception as exc:
                    errors.append(f"{folder}: {exc}")
                    continue
                if state is None or state["uidvalidity"] != res.uidvalidity:
                    agent.db.run(
                        """INSERT INTO mailbox_state(folder, uidvalidity, last_uid) VALUES (%s,%s,%s)
                           ON CONFLICT (folder) DO UPDATE SET uidvalidity=EXCLUDED.uidvalidity, last_uid=EXCLUDED.last_uid, updated_at=now()""",
                        (folder, res.uidvalidity, res.baseline_uid),
                    )
                    agent.events.info("mail", f"开始监控「{folder}」，只处理之后收到的新邮件（起始 UID {res.baseline_uid}）")
                    continue
                last = state["last_uid"]
                for uid, raw in res.messages:
                    try:
                        if agent.ingest(folder, res.uidvalidity, uid, raw):
                            st.bump("received")
                    except Exception as exc:
                        agent.events.error("mail", f"保存邮件失败 {folder} UID {uid}", repr(exc))
                    last = max(last, uid)
                if last != state["last_uid"]:
                    agent.db.run("UPDATE mailbox_state SET last_uid=%s, updated_at=now() WHERE folder=%s", (last, folder))
                if res.messages and last < res.baseline_uid:
                    more = True
            if auth_failed:
                # Back off so a wrong password does not get the mailbox locked.
                st.error("邮箱登录失败，请在「设置 → 邮箱」检查账号和密码（10 分钟后自动重试，保存设置会立即重试）")
                agent.events.error("mail", "邮箱登录失败，请检查账号和密码", "\n".join(errors))
                stop.wait(600)
                continue
            if errors:
                st.error("；".join(errors))
                if any("网络波动" not in e for e in errors):
                    agent.events.warning("mail", "检查邮件出错", "\n".join(errors))
            else:
                st.ok(f"监控 {', '.join(cfg.monitor_folders)}，每 {cfg.poll_interval_seconds} 秒检查")
            if not more:
                stop.wait(max(5, int(cfg.poll_interval_seconds)))

    def _analyzer_loop(self, stop: threading.Event, st: WorkerStatus) -> None:
        agent = self.agent
        while not stop.is_set():
            row = agent.claim_pending()
            if not row:
                st.ok("空闲，等待新邮件", state="idle")
                stop.wait(3)
                continue
            st.ok(f"分析邮件 #{row['id']}：{row['subject'][:40]}")
            try:
                outcome = agent.analyze_email(row)
            except Exception:
                agent.db.run(
                    "UPDATE emails SET status='pending', next_attempt_at = now() + interval '5 minutes', last_error=%s WHERE id=%s",
                    (traceback.format_exc()[-500:], row["id"]),
                )
                raise
            if outcome == "no_key":
                st.error("未配置 DeepSeek API Key，邮件在排队等待")
                stop.wait(30)
            elif outcome == "retry":
                st.bump("retries")
            else:
                st.bump("analyzed")
                if outcome == "ticket":
                    st.bump("tickets")

    def _notifier_loop(self, stop: threading.Event, st: WorkerStatus) -> None:
        while not stop.is_set():
            n = self.agent.send_outbox_once()
            pending = self.agent.db.scalar("SELECT count(*) FROM outbox WHERE status='pending'")
            failing = self.agent.db.one(
                "SELECT last_error FROM outbox WHERE status='pending' AND attempts > 0 ORDER BY id DESC LIMIT 1"
            )
            if failing:
                st.error(f"{pending} 条消息待发送：{failing['last_error']}")
            else:
                st.ok("空闲" if not pending else f"{pending} 条待发送", state="idle" if not pending else "running")
            if n:
                st.bump("attempted", n)
            stop.wait(2 if n else 3)

    def _command_loop(self, stop: threading.Event, st: WorkerStatus) -> None:
        st.ok("等待指令", state="idle")
        while not stop.is_set():
            try:
                msg = self.agent.inbox.get(timeout=1)
            except queue.Empty:
                continue
            st.ok(f"处理 {msg.channel} 指令", state="running")
            try:
                self.agent.handle_message(msg)
                st.bump("handled")
            finally:
                st.ok("等待指令", state="idle")

    def _listener_callbacks(self, st: WorkerStatus, label: str):
        def on_ok() -> None:
            if st.state != "running":
                st.ok(f"{label}已连接")
            else:
                st.last_ok_at = _now()

        def on_error(message: str) -> None:
            st.error(message)

        def on_message(msg) -> None:
            st.bump("messages")
            self.agent.inbox.put(msg)

        return on_message, on_ok, on_error

    def _telegram_loop(self, stop: threading.Event, st: WorkerStatus) -> None:
        cfg = self.agent.cfg
        on_message, on_ok, on_error = self._listener_callbacks(st, "Telegram ")
        telegram_listen(cfg.telegram_bot_token, cfg.telegram_proxy, stop, on_message, on_ok, on_error)

    def _feishu_loop(self, stop: threading.Event, st: WorkerStatus) -> None:
        cfg = self.agent.cfg
        on_message, on_ok, on_error = self._listener_callbacks(st, "飞书长连接")
        while not stop.is_set():
            feishu_listen(cfg.feishu_app_id, cfg.feishu_app_secret, cfg.feishu_domain, stop, on_message, on_ok, on_error)
            stop.wait(15)

    def _cleanup_loop(self, stop: threading.Event, st: WorkerStatus) -> None:
        st.ok("等待下次清理", state="idle")
        if stop.wait(120):
            return
        while not stop.is_set():
            result = self.agent.cleanup()
            if any(result.values()):
                self.agent.events.info(
                    "cleanup",
                    f"清理完成：原始邮件文件 {result['raw_files']}，垃圾邮件记录 {result['junk_emails']}，"
                    f"日志 {result['events']}，已发消息 {result['outbox']}",
                )
            st.ok(f"上次清理 {datetime.now():%m-%d %H:%M}", state="idle")
            stop.wait(6 * 3600)
