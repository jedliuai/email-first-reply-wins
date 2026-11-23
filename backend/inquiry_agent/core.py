from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Iterable

PHONE_COUNTRY_PREFIXES = {
    "+1": "美国/加拿大",
    "+7": "俄罗斯/哈萨克斯坦",
    "+20": "埃及",
    "+27": "南非",
    "+30": "希腊",
    "+31": "荷兰",
    "+32": "比利时",
    "+33": "法国",
    "+34": "西班牙",
    "+39": "意大利",
    "+40": "罗马尼亚",
    "+44": "英国",
    "+49": "德国",
    "+52": "墨西哥",
    "+55": "巴西",
    "+60": "马来西亚",
    "+62": "印度尼西亚",
    "+63": "菲律宾",
    "+65": "新加坡",
    "+66": "泰国",
    "+81": "日本",
    "+82": "韩国",
    "+84": "越南",
    "+86": "中国",
    "+90": "土耳其",
    "+91": "印度",
    "+92": "巴基斯坦",
    "+94": "斯里兰卡",
    "+98": "伊朗",
    "+212": "摩洛哥",
    "+213": "阿尔及利亚",
    "+216": "突尼斯",
    "+218": "利比亚",
    "+220": "冈比亚",
    "+221": "塞内加尔",
    "+225": "科特迪瓦",
    "+233": "加纳",
    "+234": "尼日利亚",
    "+237": "喀麦隆",
    "+254": "肯尼亚",
    "+255": "坦桑尼亚",
    "+256": "乌干达",
    "+260": "赞比亚",
    "+263": "津巴布韦",
    "+351": "葡萄牙",
    "+420": "捷克",
    "+966": "沙特阿拉伯",
    "+971": "阿联酋",
    "+972": "以色列",
    "+974": "卡塔尔",
    "+977": "尼泊尔",
    "+880": "孟加拉国",
    "+886": "中国台湾",
}


PHONE_RE = re.compile(r"(?<!\w)(?:\+|00)\d{1,4}[\d\s().-]{6,}\d")

# Email categories produced by the AI. "valuable" ones feed the contact DB.
CATEGORIES: dict[str, str] = {
    "inquiry": "新客户询盘",
    "customer": "客户往来",
    "forwarder": "货代物流",
    "supplier": "供应商",
    "service": "服务商",
    "other_business": "其他商务",
    "internal": "内部邮件",
    "notification": "系统通知",
    "marketing": "营销推广",
    "spam": "垃圾邮件",
    "scam": "诈骗钓鱼",
}
JUNK_CATEGORIES = {"notification", "marketing", "spam", "scam"}
# Contact / company categories (an inquiry sender is a potential customer).
CONTACT_CATEGORY = {
    "inquiry": "customer",
    "customer": "customer",
    "forwarder": "forwarder",
    "supplier": "supplier",
    "service": "service",
    "other_business": "other",
    "internal": "internal",
}
CONTACT_CATEGORIES = {
    "customer": "客户",
    "forwarder": "货代",
    "supplier": "供应商",
    "service": "服务商",
    "other": "其他",
    "internal": "内部",
}

FREE_MAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.co.in", "yahoo.co.uk", "yahoo.fr", "ymail.com",
    "hotmail.com", "hotmail.co.uk", "hotmail.fr", "outlook.com", "live.com", "msn.com", "aol.com",
    "icloud.com", "me.com", "mail.com", "gmx.com", "gmx.de", "web.de", "yandex.ru", "yandex.com",
    "mail.ru", "rediffmail.com", "protonmail.com", "proton.me", "zoho.com", "qq.com", "163.com",
    "126.com", "sina.com", "sohu.com", "foxmail.com", "aliyun.com", "139.com", "yeah.net",
    "naver.com", "daum.net", "hanmail.net", "libero.it", "orange.fr", "t-online.de", "bk.ru",
    "list.ru", "inbox.ru", "rambler.ru", "seznam.cz", "wp.pl", "o2.pl", "interia.pl", "abv.bg",
}


def extract_phone_candidates(text: str) -> list[str]:
    seen: set[str] = set()
    phones: list[str] = []
    for match in PHONE_RE.findall(text or ""):
        normalized = re.sub(r"\s+", " ", match.strip())
        if normalized.startswith("00"):
            normalized = "+" + normalized[2:]
        if normalized not in seen:
            seen.add(normalized)
            phones.append(normalized)
    return phones


def phone_country_hint(phone: str) -> str:
    compact = re.sub(r"[^+\d]", "", phone or "")
    if compact.startswith("00"):
        compact = "+" + compact[2:]
    for prefix in sorted(PHONE_COUNTRY_PREFIXES, key=len, reverse=True):
        if compact.startswith(prefix):
            return PHONE_COUNTRY_PREFIXES[prefix]
    return ""


def normalize_phones(items: Any, source_text: str = "") -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    known: set[str] = set()
    for item in items or []:
        if isinstance(item, dict):
            number = str(item.get("number") or "").strip()
            country = str(item.get("country") or "").strip()
        else:
            number, country = str(item).strip(), ""
        if number and number not in known:
            known.add(number)
            out.append({"number": number, "country": country or phone_country_hint(number)})
    for number in extract_phone_candidates(source_text):
        if number not in known:
            known.add(number)
            out.append({"number": number, "country": phone_country_hint(number)})
    return out


def email_domain(addr: str) -> str:
    return addr.rsplit("@", 1)[-1].lower().strip() if addr and "@" in addr else ""


def is_free_mail(domain: str) -> bool:
    return domain in FREE_MAIL_DOMAINS


# ---------------------------------------------------------------- chat commands
@dataclass
class Command:
    action: str  # approve | skip | bind | help | unknown
    numbers: list[int]
    code: str = ""


_SEP = r"[\s,，、;；/]+"
_NUM_TOKEN = r"(?:#|＃|编号[:：]?\s*|no\.?\s*)?(\d{1,6})"
_NUMBERS_ONLY_RE = re.compile(rf"^\s*{_NUM_TOKEN}(?:{_SEP}{_NUM_TOKEN})*\s*$", re.I)
_NUM_RE = re.compile(r"\d{1,6}")
_SKIP_RE = re.compile(r"^\s*(?:跳过|忽略|不回复|不要回复|skip|/skip)\s*[:：]?\s*(.+)$", re.I)
_BIND_RE = re.compile(r"^\s*(?:/start\s+|/bind\s+|绑定\s*[:：]?\s*)(\d{6})\s*$", re.I)
_HELP_RE = re.compile(r"^\s*(?:/help|/start|help|帮助|\?|？)\s*$", re.I)


def parse_command(text: str) -> Command:
    """Parse a chat message.

    Only a message made of ticket numbers approves a reply, so ordinary chat
    such as "第2个先放着" never sends mail by accident.
    """
    text = (text or "").strip()
    if m := _BIND_RE.match(text):
        return Command("bind", [], m.group(1))
    if _HELP_RE.match(text):
        return Command("help", [])
    if m := _SKIP_RE.match(text):
        rest = m.group(1)
        if _NUMBERS_ONLY_RE.match(rest):
            return Command("skip", _dedupe(int(n) for n in _NUM_RE.findall(rest)))
        return Command("unknown", [])
    if _NUMBERS_ONLY_RE.match(text):
        return Command("approve", _dedupe(int(n) for n in _NUM_RE.findall(text)))
    return Command("unknown", [])


def _dedupe(nums: Iterable[int]) -> list[int]:
    out: list[int] = []
    for n in nums:
        if n not in out:
            out.append(n)
    return out


HELP_TEXT = (
    "可用指令：\n"
    "• 回复编号即可自动回复，例如：001 或 1 3 5\n"
    "• 跳过某个询盘：跳过 001\n"
    "• 绑定本会话：绑定 123456（绑定码在网页「设置」里生成）"
)


def fmt_ticket(no: int) -> str:
    return f"{int(no):03d}"


def build_notification_text(ticket_no: int, sender: str, analysis: dict[str, Any], folder: str = "") -> str:
    phone_lines = []
    for phone in (analysis.get("sender") or {}).get("phones") or []:
        number = phone.get("number", "") if isinstance(phone, dict) else str(phone)
        country = (phone.get("country", "") if isinstance(phone, dict) else "") or phone_country_hint(number) or "未知"
        phone_lines.append(f"- {number}（{country}）")
    if not phone_lines:
        phone_lines = ["- 未识别到电话"]
    company = analysis.get("company") or {}
    products = analysis.get("products") or company.get("main_products") or []
    no = fmt_ticket(ticket_no)
    lines = [
        "📩 新客户询盘待审核",
        f"编号：{no}",
        f"识别置信度：{analysis.get('confidence') or 'unknown'}" + (f"　文件夹：{folder}" if folder else ""),
        "",
        f"邮件标题：{(analysis.get('subject_zh') or '').strip() or '（无标题）'}",
        "",
        f"邮件正文：\n{(analysis.get('body_zh') or '').strip() or '（无正文）'}",
        "",
        f"发件人邮箱：{sender}",
    ]
    if company.get("name") or company.get("country"):
        lines.append(f"公司：{company.get('name') or '未知'}（{company.get('country') or '国家未知'}）")
    if products:
        lines.append(f"产品：{', '.join(str(p) for p in products[:5])}")
    lines += [
        "",
        "电话：",
        *phone_lines,
        "",
        f"一句话总结：{(analysis.get('summary_zh') or '').strip() or '（无总结）'}",
        "",
        f"回复 {no} 即自动回复所有人；回复「跳过 {no}」则不处理。没有你的确认，我不会发送任何邮件。",
    ]
    return "\n".join(lines)


def coerce_analysis_json(text: str) -> dict[str, Any]:
    """Parse LLM output even if it is wrapped in Markdown fences."""
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        raw = raw[start : end + 1]
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("analysis is not a JSON object")
    return data


_LIKELY_INQUIRY_RE = re.compile(
    r"\b(inquiry|enquiry|quote|quotation|price|buy|purchase|rfq|order|supply|distributor|import|coa|dmf|sample)\b", re.I
)


def fallback_analysis(subject: str, body: str) -> dict[str, Any]:
    """Conservative result used when the AI keeps failing."""
    text = f"{subject}\n{body}"
    likely = bool(_LIKELY_INQUIRY_RE.search(text))
    return {
        "category": "inquiry" if likely else "other_business",
        "is_new_customer_inquiry": likely,
        "confidence": "uncertain",
        "subject_zh": subject,
        "body_zh": body[:1800] + ("…" if len(body) > 1800 else ""),
        "summary_zh": "AI 分析失败，按关键词判断：" + ("疑似询盘，请人工审核" if likely else "未发现询盘关键词"),
        "sender": {},
        "company": {},
        "products": [],
        "other_contacts": [],
    }


def normalize_analysis(data: dict[str, Any], source_text: str) -> dict[str, Any]:
    """Make an AI result safe to use: known category, consistent flags, phones."""
    category = str(data.get("category") or "").strip().lower()
    if category not in CATEGORIES:
        category = "inquiry" if data.get("is_new_customer_inquiry") else "other_business"
    confidence = str(data.get("confidence") or "uncertain").strip().lower()
    if confidence not in {"high", "medium", "low", "uncertain"}:
        confidence = "uncertain"
    data["category"] = category
    data["confidence"] = confidence
    data["is_new_customer_inquiry"] = bool(data.get("is_new_customer_inquiry")) and category == "inquiry"
    data["is_valuable"] = category not in JUNK_CATEGORIES
    sender = data.get("sender") if isinstance(data.get("sender"), dict) else {}
    sender["phones"] = normalize_phones(sender.get("phones") or data.get("phones") or [], source_text)
    data["sender"] = sender
    data.pop("phones", None)
    company = data.get("company") if isinstance(data.get("company"), dict) else {}
    company["main_products"] = [str(p).strip() for p in (company.get("main_products") or []) if str(p).strip()][:20]
    data["company"] = company
    data["products"] = [str(p).strip() for p in (data.get("products") or []) if str(p).strip()][:20]
    data["other_contacts"] = [c for c in (data.get("other_contacts") or []) if isinstance(c, dict)][:20]
    return data


def should_notify(analysis: dict[str, Any], notify_uncertain: bool = True) -> bool:
    if analysis.get("is_new_customer_inquiry") or analysis.get("category") == "inquiry":
        return True
    if notify_uncertain and analysis.get("confidence") in {"low", "uncertain"}:
        return analysis.get("category") not in JUNK_CATEGORIES | {"internal"}
    return False
