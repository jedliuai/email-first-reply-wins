"""Business logic shared by the background workers and the web API."""
from __future__ import annotations

import json
import os
import queue
import re
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import ai
from .channels import ChannelError, FeishuClient, IncomingMessage, TelegramClient
from .contacts import record_contacts
from .core import (CATEGORIES, HELP_TEXT, JUNK_CATEGORIES, build_notice, fallback_analysis, fmt_ticket, render_notice_text,
                   normalize_analysis, parse_command, should_notify)
from .db import Database, Jsonb
from .events import EventLog
from .mailbox import MailClient
from .mailparse import ReplySource, build_reply_message, is_own_auto_reply, parse_email_message, plan_recipients
from .settings import Config, SettingsStore

MAX_AI_ATTEMPTS = 6
AI_BACKOFF_MINUTES = [1, 2, 5, 10, 30, 60]
TICKET_STATUS = {
    "pending_review": "待审核",
    "sending": "发送中",
    "replied": "已回复",
    "skipped": "已跳过",
    "error": "发送失败",
}


def _safe_name(value: str) -> str:
    return re.sub(r"[^\w.-]+", "_", value, flags=re.UNICODE)[:60] or "folder"


class BindCodes:
    """Short-lived codes that link a Telegram/Feishu chat to this system."""

    def __init__(self) -> None:
        self._codes: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def new(self, channel: str) -> str:
        code = f"{secrets.randbelow(900000) + 100000}"
        with self._lock:
            self._codes[channel] = (code, time.time() + 600)
        return code

    def verify(self, channel: str, code: str) -> bool:
        with self._lock:
            saved = self._codes.get(channel)
            if saved and saved[0] == code and time.time() < saved[1]:
                del self._codes[channel]
                return True
        return False


class Agent:
    def __init__(self, db: Database, settings: SettingsStore, data_dir: str):
        self.db = db
        self.settings = settings
        self.events = EventLog(db)
        self.data_dir = Path(data_dir)
        self.raw_dir = self.data_dir / "raw"
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.inbox: "queue.Queue[IncomingMessage]" = queue.Queue()
        self.bind_codes = BindCodes()
        self.started_at = datetime.now(timezone.utc)

    @property
    def cfg(self) -> Config:
        return self.settings.get()

    # ================================================================ ingest
    def ingest(self, folder: str, uidvalidity: int, uid: int, raw: bytes) -> int | None:
        parsed = parse_email_message(raw, folder, str(uid))
        cfg = self.cfg
        now = datetime.now()
        rel = Path(f"{now:%Y}") / f"{now:%m}" / f"{_safe_name(folder)}_{uidvalidity}_{uid}.eml"
        path = self.raw_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)

        status, skip_reason = "pending", None
        if is_own_auto_reply(parsed.from_email, parsed.body, cfg.email_account, cfg.reply_template):
            status, skip_reason = "skipped", "own_auto_reply"
        with self.db.tx() as conn:
            if status == "pending" and not parsed.message_id.startswith("<missing-"):
                dup = conn.execute("SELECT 1 FROM emails WHERE message_id = %s LIMIT 1", (parsed.message_id,)).fetchone()
                if dup:
                    status, skip_reason = "skipped", "duplicate"
            thread_ticket = None
            if parsed.references:
                row = conn.execute(
                    "SELECT t.id FROM tickets t JOIN emails e ON e.id = t.email_id WHERE e.message_id = ANY(%s) LIMIT 1",
                    (parsed.references,),
                ).fetchone()
                thread_ticket = row["id"] if row else None
            row = conn.execute(
                """
                INSERT INTO emails(folder, uidvalidity, uid, message_id, references_ids, from_name, from_email, to_emails,
                                   cc_emails, reply_to, subject, sent_at, body_text, attachments, raw_path, size_bytes,
                                   status, skip_reason, thread_ticket_id)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (folder, uidvalidity, uid) DO NOTHING
                RETURNING id
                """,
                (folder, uidvalidity, uid, parsed.message_id, parsed.references, parsed.from_name, parsed.from_email,
                 parsed.to, parsed.cc, parsed.reply_to, parsed.subject, parsed.sent_at, parsed.body.replace("\x00", ""),
                 parsed.attachments, str(rel), len(raw), status, skip_reason, thread_ticket),
            ).fetchone()
        return row["id"] if row else None

    # ================================================================ analysis
    def reset_stuck(self) -> int:
        return self.db.run("UPDATE emails SET status = 'pending' WHERE status = 'analyzing'")

    def claim_pending(self) -> dict | None:
        with self.db.tx() as conn:
            row = conn.execute(
                """
                SELECT * FROM emails WHERE status = 'pending' AND next_attempt_at <= now()
                ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED
                """
            ).fetchone()
            if row:
                conn.execute("UPDATE emails SET status = 'analyzing', attempts = attempts + 1 WHERE id = %s", (row["id"],))
                row["attempts"] += 1
            return row

    def _record_usage(self, email_id: int | None, usage: ai.Usage | None, ok: bool, error: str | None, cfg: Config) -> None:
        if usage is None:
            return
        cost = usage.cost(cfg.price_input_cache_hit, cfg.price_input_cache_miss, cfg.price_output)
        self.db.run(
            """INSERT INTO ai_usage(email_id, model, ok, prompt_tokens, completion_tokens, cache_hit_tokens, cost,
                                    latency_ms, error) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (email_id, usage.model, ok, usage.prompt_tokens, usage.completion_tokens, usage.cache_hit_tokens, cost,
             usage.latency_ms, (error or "")[:500] or None),
        )

    def analyze_email(self, row: dict) -> str:
        """Analyze one claimed email. Returns a short outcome label."""
        cfg = self.cfg
        if not cfg.deepseek_api_key:
            self.db.run(
                "UPDATE emails SET status='pending', attempts = attempts - 1, next_attempt_at = now() + interval '60 seconds', "
                "last_error = '未配置 DeepSeek API Key' WHERE id = %s",
                (row["id"],),
            )
            return "no_key"
        from_header = f"{row['from_name']} <{row['from_email']}>".strip()
        used_fallback = False
        try:
            data, usage = ai.analyze(from_header, row["subject"], row["body_text"], cfg)
            self._record_usage(row["id"], usage, True, None, cfg)
        except ai.AIError as exc:
            self._record_usage(row["id"], exc.usage, False, str(exc), cfg)
            if row["attempts"] < MAX_AI_ATTEMPTS:
                delay = AI_BACKOFF_MINUTES[min(row["attempts"] - 1, len(AI_BACKOFF_MINUTES) - 1)]
                self.db.run(
                    "UPDATE emails SET status='pending', next_attempt_at = now() + make_interval(mins => %s), "
                    "last_error = %s WHERE id = %s",
                    (delay, str(exc)[:500], row["id"]),
                )
                self.events.warning("ai", f"邮件 #{row['id']} 分析失败，{delay} 分钟后重试（第 {row['attempts']} 次）", str(exc))
                return "retry"
            self.events.error("ai", f"邮件 #{row['id']} 多次分析失败，改用关键词判断", str(exc))
            data, used_fallback = fallback_analysis(row["subject"], row["body_text"]), True

        analysis = normalize_analysis(data, f"{row['subject']}\n{row['body_text']}")
        cfg_internal = cfg.internal_domain_set
        outcome = analysis["category"]
        with self.db.tx() as conn:
            conn.execute(
                """UPDATE emails SET status='done', category=%s, is_valuable=%s, is_inquiry=%s, confidence=%s,
                          subject_zh=%s, summary_zh=%s, analysis=%s, used_fallback=%s, analyzed_at=now(), last_error=NULL
                   WHERE id=%s""",
                (analysis["category"], analysis["is_valuable"], analysis["is_new_customer_inquiry"], analysis["confidence"],
                 str(analysis.get("subject_zh") or "")[:500], str(analysis.get("summary_zh") or "")[:1000],
                 Jsonb(analysis), used_fallback, row["id"]),
            )
            if analysis["is_valuable"] and not used_fallback:
                record_contacts(conn, row, analysis, own_account=cfg.email_account, internal_domains=cfg_internal)
            # When the AI is down we only push mail whose keywords clearly look like
            # an inquiry, so an outage never floods the chat with every email.
            notify = analysis["is_new_customer_inquiry"] if used_fallback else should_notify(analysis, cfg.notify_uncertain)
            if row.get("thread_ticket_id") is None and notify:
                ticket = conn.execute(
                    "INSERT INTO tickets(email_id) VALUES (%s) ON CONFLICT (email_id) DO NOTHING RETURNING id, ticket_no",
                    (row["id"],),
                ).fetchone()
                if ticket:
                    notice = build_notice(ticket["ticket_no"], row.get("from_name") or "", row.get("from_email") or "",
                                          analysis, row["folder"])
                    text = render_notice_text(notice)
                    for channel in cfg.channels():
                        conn.execute("INSERT INTO outbox(channel, text, ticket_id, payload) VALUES (%s,%s,%s,%s)",
                                     (channel, text, ticket["id"], Jsonb({"notice": notice})))
                    outcome = "ticket"
                    self.events.info("ticket", f"新询盘 {fmt_ticket(ticket['ticket_no'])}：{row['subject'][:80]}")
        return outcome

    def reanalyze(self, email_id: int) -> bool:
        return self.db.run(
            "UPDATE emails SET status='pending', attempts=0, next_attempt_at=now(), last_error=NULL "
            "WHERE id=%s AND status IN ('done','failed','skipped')",
            (email_id,),
        ) > 0

    # ================================================================ tickets & replies
    def _reply_source(self, email: dict) -> ReplySource:
        return ReplySource(
            from_header=f"{email['from_name']} <{email['from_email']}>".strip(),
            from_email=email["from_email"],
            to=list(email["to_emails"] or []),
            cc=list(email["cc_emails"] or []),
            subject=email["subject"],
            message_id=email["message_id"],
            references=list(email["references_ids"] or []),
            body=email["body_text"],
        )

    def reply_preview(self, ticket_no: int) -> dict | None:
        row = self.db.one(
            "SELECT e.* FROM tickets t JOIN emails e ON e.id = t.email_id WHERE t.ticket_no = %s", (ticket_no,)
        )
        if not row:
            return None
        cfg = self.cfg
        to, cc = plan_recipients(self._reply_source(row), cfg.email_account, cfg.reply_extra_recipients)
        subject = row["subject"] if row["subject"].lower().startswith("re:") else f"Re: {row['subject']}"
        return {"to": to, "cc": cc, "subject": subject, "body": cfg.reply_template, "dry_run": cfg.dry_run}

    def approve(self, ticket_no: int, via: str) -> tuple[bool, str]:
        no = fmt_ticket(ticket_no)
        with self.db.tx() as conn:
            t = conn.execute(
                """UPDATE tickets SET status='sending', decided_at=now(), decided_via=%s, last_error=NULL
                   WHERE ticket_no=%s AND status IN ('pending_review','error') RETURNING id, email_id""",
                (via, ticket_no),
            ).fetchone()
            if not t:
                cur = conn.execute("SELECT status FROM tickets WHERE ticket_no=%s", (ticket_no,)).fetchone()
                if not cur:
                    return False, f"编号 {no} 不存在"
                return False, f"编号 {no} 当前状态是「{TICKET_STATUS.get(cur['status'], cur['status'])}」，未重复发送"
            email = conn.execute("SELECT * FROM emails WHERE id=%s", (t["email_id"],)).fetchone()
        cfg = self.cfg
        try:
            message = build_reply_message(self._reply_source(email), cfg.email_account, cfg.reply_extra_recipients,
                                          cfg.reply_template)
            mail = MailClient(cfg)
            if cfg.dry_run:
                self.events.info("reply", f"演练模式：编号 {no} 未真正发送（收件人 {message['To']}）")
            else:
                mail.send(message)
                if cfg.sent_folder:
                    try:
                        mail.append_sent(cfg.sent_folder, message)
                    except Exception as exc:
                        self.events.warning("reply", f"编号 {no} 已发送，但存入「{cfg.sent_folder}」失败", str(exc))
            self.db.run(
                "UPDATE tickets SET status='replied', replied_at=now(), reply_to=%s, reply_cc=%s WHERE id=%s",
                (message["To"], message.get("Cc", ""), t["id"]),
            )
            self.events.info("reply", f"编号 {no} 已回复（{via}）→ {message['To']}")
            suffix = "（演练模式，未真正发送）" if cfg.dry_run else ""
            cc = message.get("Cc", "")
            return True, f"✅ 编号 {no} 已回复所有人{suffix}" + (f"\n抄送：{cc}" if cc else "")
        except Exception as exc:
            self.db.run("UPDATE tickets SET status='error', last_error=%s WHERE id=%s", (str(exc)[:500], t["id"]))
            self.events.error("reply", f"编号 {no} 回复失败", repr(exc))
            return False, f"❌ 编号 {no} 回复失败：{exc}\n处理好后再次回复 {no} 即可重试。"

    def skip(self, ticket_no: int, via: str) -> tuple[bool, str]:
        no = fmt_ticket(ticket_no)
        n = self.db.run(
            "UPDATE tickets SET status='skipped', decided_at=now(), decided_via=%s "
            "WHERE ticket_no=%s AND status IN ('pending_review','error')",
            (via, ticket_no),
        )
        if n:
            self.events.info("ticket", f"编号 {no} 已跳过（{via}）")
            return True, f"编号 {no} 已跳过"
        return False, f"编号 {no} 不存在或已处理"

    # ================================================================ chat
    def enqueue_chat(self, channel: str, text: str) -> None:
        self.db.run("INSERT INTO outbox(channel, text) VALUES (%s, %s)", (channel, text))

    def handle_message(self, msg: IncomingMessage) -> None:
        cmd = parse_command(msg.text)
        key = "telegram_chat_id" if msg.channel == "telegram" else "feishu_chat_id"
        if cmd.action == "bind":
            if self.bind_codes.verify(msg.channel, cmd.code):
                self.settings.update({key: msg.chat_id})
                self.events.info("channel", f"{'Telegram' if msg.channel == 'telegram' else '飞书'} 会话已绑定：{msg.chat_id}")
                self.enqueue_chat(msg.channel, "✅ 绑定成功，之后的询盘会推送到这里。\n\n" + HELP_TEXT)
            else:
                self._direct_reply(msg, "绑定码无效或已过期，请在网页「设置」里重新生成。")
            return
        if str(self.cfg.get(key) or "") != msg.chat_id:
            return  # not our chat
        if cmd.action == "help":
            self.enqueue_chat(msg.channel, HELP_TEXT)
        elif cmd.action in {"approve", "skip"}:
            fn = self.approve if cmd.action == "approve" else self.skip
            lines = [fn(n, msg.channel)[1] for n in cmd.numbers]
            self.enqueue_chat(msg.channel, "\n".join(lines))
        elif re.search(r"\d", msg.text):
            self.enqueue_chat(msg.channel, "没看懂这条指令。\n" + HELP_TEXT)

    def _direct_reply(self, msg: IncomingMessage, text: str) -> None:
        """Reply to a chat that is not bound yet (bind failures)."""
        try:
            self.client_for(msg.channel).send_message(msg.chat_id, text)
        except Exception:
            pass

    def client_for(self, channel: str, cfg: Config | None = None):
        cfg = cfg or self.cfg
        if channel == "telegram":
            return TelegramClient(cfg.telegram_bot_token, cfg.telegram_proxy)
        return FeishuClient(cfg.feishu_app_id, cfg.feishu_app_secret, cfg.feishu_domain)

    def send_outbox_once(self) -> int:
        """Deliver due outbox messages. Returns how many were attempted."""
        with self.db.tx() as conn:
            rows = list(conn.execute(
                "SELECT * FROM outbox WHERE status='pending' AND next_attempt_at <= now() ORDER BY id LIMIT 10 FOR UPDATE SKIP LOCKED"
            ))
            if rows:
                conn.execute(
                    "UPDATE outbox SET next_attempt_at = now() + interval '5 minutes' WHERE id = ANY(%s)",
                    ([r["id"] for r in rows],),
                )
        cfg = self.cfg
        clients: dict[str, Any] = {}
        for row in rows:
            channel = row["channel"]
            chat_id = cfg.telegram_chat_id if channel == "telegram" else cfg.feishu_chat_id
            if channel not in cfg.channels():
                self.db.run("UPDATE outbox SET status='cancelled', last_error='渠道已停用' WHERE id=%s", (row["id"],))
                continue
            try:
                if channel not in clients:
                    clients[channel] = self.client_for(channel, cfg)
                notice = (row.get("payload") or {}).get("notice")
                if notice:
                    clients[channel].send_notice(chat_id, notice, row["text"])
                else:
                    clients[channel].send_message(chat_id, row["text"])
                self.db.run("UPDATE outbox SET status='sent', sent_at=now(), attempts=attempts+1, last_error=NULL WHERE id=%s",
                            (row["id"],))
            except Exception as exc:
                attempts = row["attempts"] + 1
                delay = min(30 * 2 ** (attempts - 1), 1800)
                final = attempts >= 60
                self.db.run(
                    "UPDATE outbox SET attempts=%s, last_error=%s, status=%s, next_attempt_at = now() + make_interval(secs => %s) WHERE id=%s",
                    (attempts, str(exc)[:500], "failed" if final else "pending", delay, row["id"]),
                )
                if attempts in (1, 5) or final:
                    self.events.warning("notify", f"{channel} 消息发送失败（第 {attempts} 次）", str(exc))
        return len(rows)

    # ================================================================ maintenance
    def cleanup(self) -> dict[str, int]:
        cfg = self.cfg
        result = {"raw_files": 0, "junk_emails": 0, "events": 0, "outbox": 0}
        if cfg.raw_email_retention_days > 0:
            cutoff = time.time() - cfg.raw_email_retention_days * 86400
            for path in self.raw_dir.rglob("*.eml"):
                try:
                    if path.stat().st_mtime < cutoff:
                        path.unlink()
                        result["raw_files"] += 1
                except OSError:
                    continue
        if cfg.junk_email_retention_days > 0:
            result["junk_emails"] = self.db.run(
                """DELETE FROM emails e WHERE received_at < now() - make_interval(days => %s)
                   AND (category = ANY(%s) OR status = 'skipped')
                   AND NOT EXISTS (SELECT 1 FROM tickets t WHERE t.email_id = e.id)""",
                (cfg.junk_email_retention_days, list(JUNK_CATEGORIES)),
            )
        if cfg.event_retention_days > 0:
            result["events"] = self.db.run("DELETE FROM events WHERE ts < now() - make_interval(days => %s)",
                                           (cfg.event_retention_days,))
        result["outbox"] = self.db.run("DELETE FROM outbox WHERE status <> 'pending' AND created_at < now() - interval '30 days'")
        return result
