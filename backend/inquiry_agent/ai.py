"""DeepSeek (OpenAI-compatible) email analysis with usage accounting."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import requests

from .core import coerce_analysis_json

SYSTEM_PROMPT = """
你是{company_profile}的邮件分析助手。对每封收到的邮件完成三件事：分类、中文翻译摘要、抽取发件方的联系人与公司信息。
只输出一个 JSON 对象，不要 Markdown，不要解释。字段：
{{
  "category": "inquiry|customer|forwarder|supplier|service|other_business|internal|notification|marketing|spam|scam",
  "is_new_customer_inquiry": true/false,
  "confidence": "high|medium|low|uncertain",
  "junk_reason": "category 为 notification/marketing/spam/scam 时一句话说明原因，否则空字符串",
  "language": "原文语言，例如 English",
  "subject_zh": "中文标题",
  "body_zh": "中文正文；很长时压缩，保留产品、数量、规格、目的国、联系方式",
  "summary_zh": "一句话总结：XX国家的XX公司想要XX；产品很多时只列1-2种",
  "sender": {{"name": "", "title": "职位", "company": "", "country": "国家中文名", "website": "", "address": "", "phones": [{{"number": "原始号码", "country": "国家中文名"}}]}},
  "company": {{"name": "发件方公司名", "type": "customer|forwarder|supplier|service|other", "country": "国家中文名", "website": "", "main_products": ["该公司主营或关注的产品，英文原名"], "description": "一句话介绍该公司业务"}},
  "products": ["本邮件涉及的产品，英文原名"],
  "other_contacts": [{{"name": "", "email": "", "phone": "", "title": "", "company": ""}}]
}}
分类说明：
- inquiry：新客户询价、采购需求、找供应商、要报价/样品/COA/DMF/GMP/注册资料。
- customer：已有客户往来，如订单跟进、付款、发货、投诉、复购。
- forwarder：货代、物流、清关、船公司、快递（包括他们的业务推介）。
- supplier：供应商推销原料/中间体/包材/设备，或采购往来。
- service：认证注册、检测、展会、咨询、软件等有针对性的服务商来信。
- other_business：其他可能有价值的商务往来。
- internal：公司内部同事之间的邮件。
- notification：系统通知、自动回执、订阅资讯、退信。
- marketing：群发广告、SEO/建站/推广等无针对性的推销模板。
- spam：垃圾邮件。
- scam：诈骗、钓鱼、冒充付款或要求改收款账户、虚假中奖、可疑链接或附件。
规则：
- is_new_customer_inquiry 只在 category=inquiry 时可能为 true。拿不准是否询盘时 confidence 用 uncertain。
- 只根据邮件内容填写，不要编造；没有的信息留空字符串或空数组。国家可根据电话区号、域名后缀、签名地址推断。
- other_contacts 只填签名或正文中出现的其他人（不是发件人本人），没有就空数组。
- category 为 spam/scam/marketing/notification 时，sender、company、other_contacts 可以留空。
""".strip()


@dataclass
class Usage:
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    latency_ms: int = 0

    def cost(self, price_hit: float, price_miss: float, price_out: float) -> float:
        miss = max(0, self.prompt_tokens - self.cache_hit_tokens)
        return (self.cache_hit_tokens * price_hit + miss * price_miss + self.completion_tokens * price_out) / 1_000_000


class AIError(RuntimeError):
    def __init__(self, message: str, usage: Usage | None = None):
        super().__init__(message)
        self.usage = usage


def build_messages(from_header: str, subject: str, body: str, company_profile: str, max_chars: int) -> list[dict[str, str]]:
    user = f"请分析下面这封邮件。\n\n发件人：{from_header}\n标题：{subject}\n正文：\n{body[:max_chars]}"
    return [
        {"role": "system", "content": SYSTEM_PROMPT.format(company_profile=company_profile or "一家外贸公司")},
        {"role": "user", "content": user},
    ]


def chat_url(base_url: str) -> str:
    clean = (base_url or "https://api.deepseek.com").rstrip("/")
    return clean if clean.endswith("/chat/completions") else f"{clean}/chat/completions"


def call_deepseek(
    messages: list[dict[str, str]],
    api_key: str,
    base_url: str,
    model: str,
    timeout: int = 120,
    json_mode: bool = True,
    max_tokens: int | None = None,
) -> tuple[str, Usage]:
    if not api_key:
        raise AIError("未配置 DeepSeek API Key")
    payload: dict[str, Any] = {"model": model or "deepseek-chat", "messages": messages, "temperature": 0.1}
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    if max_tokens:
        payload["max_tokens"] = max_tokens
    usage = Usage(model=payload["model"])
    started = time.monotonic()
    try:
        resp = requests.post(
            chat_url(base_url),
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json=payload,
            timeout=timeout,
        )
    except requests.RequestException as exc:
        usage.latency_ms = int((time.monotonic() - started) * 1000)
        raise AIError(f"请求失败：{exc}", usage) from exc
    usage.latency_ms = int((time.monotonic() - started) * 1000)
    if resp.status_code != 200:
        raise AIError(f"HTTP {resp.status_code}: {resp.text[:300]}", usage)
    data = resp.json()
    u = data.get("usage") or {}
    usage.prompt_tokens = int(u.get("prompt_tokens") or 0)
    usage.completion_tokens = int(u.get("completion_tokens") or 0)
    usage.cache_hit_tokens = int(u.get("prompt_cache_hit_tokens") or 0)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise AIError(f"返回格式异常：{str(data)[:300]}", usage) from exc
    return content, usage


def analyze(from_header: str, subject: str, body: str, cfg: dict) -> tuple[dict[str, Any], Usage]:
    messages = build_messages(from_header, subject, body, cfg.get("company_profile", ""), int(cfg.get("max_email_chars") or 12000))
    content, usage = call_deepseek(
        messages,
        api_key=cfg.get("deepseek_api_key", ""),
        base_url=cfg.get("deepseek_base_url", ""),
        model=cfg.get("deepseek_model", ""),
    )
    try:
        return coerce_analysis_json(content), usage
    except ValueError as exc:
        raise AIError(f"返回的不是合法 JSON：{content[:200]}", usage) from exc
