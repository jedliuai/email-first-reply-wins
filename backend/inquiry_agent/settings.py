"""Runtime settings stored in PostgreSQL and edited from the web UI."""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from typing import Any, Callable

from .db import Database, Jsonb

MASK = "••••••••"

DEFAULT_REPLY_TEMPLATE = """Dear friend,
Good day!
Glad to receive your email, and I will contact you soon.
Best Regards!
Jed
"""

DEFAULT_COMPANY_PROFILE = "一家外贸医药原料/制剂公司（API、中间体、制剂出口）"


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    group: str
    type: str = "str"  # str | int | float | bool | list | text | select
    default: Any = ""
    secret: bool = False
    help: str = ""
    options: list[dict[str, str]] = field(default_factory=list)
    env: str | None = None  # legacy .env name used to seed the first start


FIELDS: list[Field] = [
    # --- 邮箱
    Field("email_account", "邮箱账号", "mail", env="EMAIL_ACCOUNT", help="被监控的公共邮箱地址，也作为回复的发件人"),
    Field("email_password", "邮箱密码 / 授权码", "mail", secret=True, env="EMAIL_PASSWORD"),
    Field("imap_host", "IMAP 服务器", "mail", env="IMAP_HOST"),
    Field("imap_port", "IMAP 端口", "mail", "int", 993, env="IMAP_PORT"),
    Field("smtp_host", "SMTP 服务器", "mail", env="SMTP_HOST"),
    Field("smtp_port", "SMTP 端口", "mail", "int", 465, env="SMTP_PORT"),
    Field("smtp_security", "SMTP 加密方式", "mail", "select", "ssl",
          options=[{"value": "ssl", "label": "SSL（常用 465）"}, {"value": "starttls", "label": "STARTTLS（常用 587）"}]),
    Field("monitor_folders", "监控的文件夹", "mail", "list", ["INBOX", "垃圾邮件"], env="MONITOR_FOLDERS",
          help="多个文件夹用逗号分隔；可点「测试 IMAP」查看服务器上的文件夹名"),
    Field("poll_interval_seconds", "检查新邮件间隔（秒）", "mail", "int", 20, env="POLL_INTERVAL_SECONDS"),
    Field("imap_timeout_seconds", "IMAP 超时（秒）", "mail", "int", 30, env="IMAP_TIMEOUT_SECONDS"),
    Field("sent_folder", "回复后存入的「已发送」文件夹", "mail", help="留空则不保存。填写后自动回复也会出现在邮箱客户端的已发送里"),
    Field("internal_domains", "公司内部域名", "mail", "list", [],
          help="这些域名的联系人归为「内部」，不计入客户库。留空时自动使用邮箱账号的域名"),
    # --- 通知渠道
    Field("notify_channel", "通知与审核渠道", "notify", "select", "telegram",
          options=[{"value": "telegram", "label": "Telegram"}, {"value": "feishu", "label": "飞书"},
                   {"value": "both", "label": "Telegram + 飞书"}, {"value": "none", "label": "不推送（只在网页审核）"}]),
    Field("notify_uncertain", "拿不准的邮件也推送审核", "notify", "bool", True,
          help="AI 置信度为 low/uncertain 时也推送，宁可多推不漏推"),
    Field("telegram_bot_token", "Telegram Bot Token", "telegram", secret=True, env="TELEGRAM_BOT_TOKEN"),
    Field("telegram_chat_id", "Telegram Chat ID", "telegram", env="TELEGRAM_CHAT_ID",
          help="可手动填写，或在网页生成绑定码后发给机器人自动绑定"),
    Field("telegram_proxy", "Telegram 代理", "telegram",
          help="可选。例如 http://192.168.1.2:7890 或 socks5h://192.168.1.2:7891"),
    Field("feishu_domain", "飞书版本", "feishu", "select", "feishu",
          options=[{"value": "feishu", "label": "飞书（国内）"}, {"value": "lark", "label": "Lark（国际版）"}]),
    Field("feishu_app_id", "飞书 App ID", "feishu"),
    Field("feishu_app_secret", "飞书 App Secret", "feishu", secret=True),
    Field("feishu_chat_id", "飞书会话 Chat ID", "feishu", help="建议在网页生成绑定码后发给机器人自动绑定"),
    # --- AI
    Field("deepseek_api_key", "DeepSeek API Key", "ai", secret=True, env="DEEPSEEK_API_KEY"),
    Field("deepseek_base_url", "API 地址", "ai", default="https://api.deepseek.com", env="DEEPSEEK_BASE_URL"),
    Field("deepseek_model", "模型", "ai", default="deepseek-chat", env="DEEPSEEK_MODEL"),
    Field("max_email_chars", "单封邮件最多发给 AI 的字数", "ai", "int", 12000, env="MAX_EMAIL_CHARS"),
    Field("analyzer_concurrency", "AI 并发分析数", "ai", "int", 2, help="1-4，邮件多时调大"),
    Field("company_profile", "公司简介（给 AI 的背景）", "ai", "text", DEFAULT_COMPANY_PROFILE),
    Field("price_input_cache_hit", "输入单价·缓存命中（元/百万 tokens）", "ai", "float", 0.2),
    Field("price_input_cache_miss", "输入单价·未命中（元/百万 tokens）", "ai", "float", 2.0),
    Field("price_output", "输出单价（元/百万 tokens）", "ai", "float", 3.0),
    # --- 回复
    Field("reply_template", "自动回复正文", "reply", "text", DEFAULT_REPLY_TEMPLATE),
    Field("reply_extra_recipients", "额外抄送", "reply", "list", [], env="REPLY_EXTRA_RECIPIENT",
          help="每次回复都额外抄送的邮箱"),
    Field("dry_run", "演练模式（不真正发信）", "reply", "bool", False, env="DRY_RUN"),
    # --- 数据保留
    Field("raw_email_retention_days", "原始邮件文件保留天数", "data", "int", 180, env="RAW_EMAIL_RETENTION_DAYS"),
    Field("junk_email_retention_days", "垃圾/诈骗邮件记录保留天数", "data", "int", 90,
          help="有价值的邮件记录和联系人永久保留"),
    Field("event_retention_days", "运行日志保留天数", "data", "int", 30),
]

FIELD_MAP = {f.key: f for f in FIELDS}
GROUPS = [
    {"key": "mail", "label": "邮箱"},
    {"key": "notify", "label": "通知渠道"},
    {"key": "telegram", "label": "Telegram"},
    {"key": "feishu", "label": "飞书"},
    {"key": "ai", "label": "AI 分析"},
    {"key": "reply", "label": "自动回复"},
    {"key": "data", "label": "数据保留"},
]

# Keys used internally, never shown in the settings form.
INTERNAL_KEYS = {"admin_password_hash", "session_secret", "paused"}


def coerce(f: Field, value: Any) -> Any:
    if value is None:
        return f.default
    if f.type == "int":
        return int(str(value).strip() or f.default)
    if f.type == "float":
        return float(str(value).strip() or f.default)
    if f.type == "bool":
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}
    if f.type == "list":
        if isinstance(value, list):
            items = value
        else:
            items = str(value).replace(";", ",").replace("，", ",").replace("\n", ",").split(",")
        return [str(x).strip() for x in items if str(x).strip()]
    if f.type == "select":
        allowed = {o["value"] for o in f.options}
        v = str(value).strip()
        return v if v in allowed else f.default
    if f.type == "text":
        return str(value)
    return str(value).strip()


class Config(dict):
    """Snapshot of all settings; attribute access for convenience."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError as exc:
            raise AttributeError(name) from exc

    @property
    def own_domain(self) -> str:
        return self.get("email_account", "").split("@")[-1].lower() if "@" in self.get("email_account", "") else ""

    @property
    def internal_domain_set(self) -> set[str]:
        domains = {d.lower().lstrip("@") for d in self.get("internal_domains") or []}
        if not domains and self.own_domain:
            domains.add(self.own_domain)
        return domains

    def channels(self) -> list[str]:
        ch = self.get("notify_channel", "none")
        return {"telegram": ["telegram"], "feishu": ["feishu"], "both": ["telegram", "feishu"]}.get(ch, [])


class SettingsStore:
    def __init__(self, db: Database):
        self.db = db
        self._lock = threading.RLock()
        self._cache: Config | None = None
        self._listeners: list[Callable[[set[str]], None]] = []

    def on_change(self, fn: Callable[[set[str]], None]) -> None:
        self._listeners.append(fn)

    def seed_from_env(self) -> list[str]:
        """First start: copy values from legacy env vars that are not in the DB yet."""
        existing = {r["key"] for r in self.db.all("SELECT key FROM settings")}
        seeded = []
        for f in FIELDS:
            if f.env and f.key not in existing and os.getenv(f.env, "").strip():
                self._write(f.key, coerce(f, os.getenv(f.env)))
                seeded.append(f.key)
        self._cache = None
        return seeded

    def _write(self, key: str, value: Any) -> None:
        self.db.run(
            "INSERT INTO settings(key, value, updated_at) VALUES (%s, %s, now()) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()",
            (key, Jsonb(value)),
        )

    def get(self) -> Config:
        with self._lock:
            if self._cache is None:
                stored = {r["key"]: r["value"] for r in self.db.all("SELECT key, value FROM settings")}
                cfg = Config()
                for f in FIELDS:
                    cfg[f.key] = coerce(f, stored[f.key]) if f.key in stored else f.default
                for k in INTERNAL_KEYS:
                    if k in stored:
                        cfg[k] = stored[k]
                self._cache = cfg
            return Config(self._cache)

    def get_internal(self, key: str, default: Any = None) -> Any:
        return self.get().get(key, default)

    def set_internal(self, key: str, value: Any) -> None:
        with self._lock:
            self._write(key, value)
            self._cache = None
        self._notify({key})

    def merged(self, incoming: dict[str, Any]) -> Config:
        """Current config with unsaved form values applied (used by 'test' buttons)."""
        cfg = self.get()
        for key, value in (incoming or {}).items():
            f = FIELD_MAP.get(key)
            if not f or (f.secret and (value in (None, "", MASK))):
                continue
            cfg[key] = coerce(f, value)
        return cfg

    def update(self, incoming: dict[str, Any]) -> set[str]:
        changed: set[str] = set()
        with self._lock:
            current = self.get()
            for key, value in incoming.items():
                f = FIELD_MAP.get(key)
                if not f:
                    continue
                if f.secret and value == MASK:
                    continue
                new = coerce(f, value)
                if current.get(key) != new:
                    self._write(key, new)
                    changed.add(key)
            self._cache = None
        if changed:
            self._notify(changed)
        return changed

    def _notify(self, keys: set[str]) -> None:
        for fn in self._listeners:
            try:
                fn(keys)
            except Exception:  # pragma: no cover - listeners log their own errors
                pass

    def public_view(self) -> dict[str, Any]:
        cfg = self.get()
        values = {}
        for f in FIELDS:
            v = cfg.get(f.key)
            values[f.key] = (MASK if v else "") if f.secret else v
        return {
            "groups": GROUPS,
            "fields": [
                {"key": f.key, "label": f.label, "group": f.group, "type": f.type, "secret": f.secret,
                 "help": f.help, "options": f.options, "default": None if f.secret else f.default}
                for f in FIELDS
            ],
            "values": values,
        }
