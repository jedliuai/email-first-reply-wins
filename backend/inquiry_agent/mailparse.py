"""Parse raw RFC822 mail and build reply-all messages."""
from __future__ import annotations

import email
import html
import re
from dataclasses import dataclass, field
from datetime import datetime
from email.header import decode_header, make_header
from email.message import EmailMessage, Message
from email.utils import getaddresses, make_msgid, parseaddr, parsedate_to_datetime
from typing import Iterable

MESSAGE_ID_RE = re.compile(r"<[^<>@\s]+@[^<>\s]+>")
MAX_BODY_CHARS = 200_000


@dataclass
class ParsedEmail:
    folder: str
    uid: str
    sender: str
    from_name: str
    from_email: str
    to: list[str]
    cc: list[str]
    reply_to: str
    subject: str
    body: str
    message_id: str
    references: list[str]
    sent_at: datetime | None
    attachments: list[str] = field(default_factory=list)
    raw_bytes: bytes = b""


def decode_mime_header(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return str(value)


def _addresses(values: Iterable[str | None]) -> list[str]:
    addrs: list[str] = []
    seen: set[str] = set()
    decoded = [decode_mime_header(v) for v in values if v]
    for _name, addr in getaddresses(decoded):
        addr = addr.strip()
        if addr and "@" in addr and addr.lower() not in seen:
            seen.add(addr.lower())
            addrs.append(addr)
    return addrs


def extract_message_ids(value: str) -> list[str]:
    ids: list[str] = []
    for match in MESSAGE_ID_RE.findall(value or ""):
        if match not in ids:
            ids.append(match)
    return ids


def _decode_part(part: Message) -> str:
    payload = part.get_payload(decode=True) or b""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def html_to_text(raw: str) -> str:
    text = re.sub(r"(?is)<(script|style|head).*?>.*?</\1>", " ", raw)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|tr|li|h[1-6])>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def _extract_text(message: Message) -> tuple[str, list[str]]:
    plain: list[str] = []
    html_parts: list[str] = []
    attachments: list[str] = []
    parts = message.walk() if message.is_multipart() else [message]
    for part in parts:
        if part.is_multipart():
            continue
        disp = str(part.get("Content-Disposition", "")).lower()
        filename = part.get_filename()
        if "attachment" in disp or (filename and not part.get_content_type().startswith("text/")):
            if filename:
                attachments.append(decode_mime_header(filename))
            continue
        ctype = part.get_content_type()
        if ctype == "text/plain":
            plain.append(_decode_part(part))
        elif ctype == "text/html":
            html_parts.append(_decode_part(part))
    if any(p.strip() for p in plain):
        body = "\n".join(p.strip() for p in plain if p.strip())
    elif html_parts:
        body = "\n".join(html_to_text(h) for h in html_parts)
    else:
        body = ""
    return body[:MAX_BODY_CHARS], attachments


def parse_email_message(raw_bytes: bytes, folder: str, uid: str) -> ParsedEmail:
    msg = email.message_from_bytes(raw_bytes)
    subject = sanitize_header_value(decode_mime_header(msg.get("Subject")))
    sender = decode_mime_header(msg.get("From"))
    from_name, from_email = parseaddr(sender)
    message_id = (msg.get("Message-ID") or "").strip() or f"<missing-{folder}-{uid}@local>"
    references = extract_message_ids(" ".join((msg.get("References") or "", msg.get("In-Reply-To") or "")))
    try:
        sent_at = parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else None
    except Exception:
        sent_at = None
    body, attachments = _extract_text(msg)
    return ParsedEmail(
        folder=folder,
        uid=str(uid),
        sender=sender,
        from_name=from_name.strip(),
        from_email=from_email.strip(),
        to=_addresses(msg.get_all("To", [])),
        cc=_addresses(msg.get_all("Cc", [])),
        reply_to=(_addresses(msg.get_all("Reply-To", [])) or [""])[0],
        subject=subject,
        body=body,
        message_id=message_id,
        references=references,
        sent_at=sent_at,
        attachments=attachments,
        raw_bytes=raw_bytes,
    )


def split_recipients(value: str | list[str]) -> list[str]:
    if isinstance(value, list):
        value = ",".join(value)
    normalized = (value or "").replace(";", ",")
    return [addr for _name, addr in getaddresses([normalized]) if addr]


def sanitize_header_value(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def is_own_auto_reply(from_email: str, body: str, account_email: str, template: str) -> bool:
    if (from_email or "").lower() != (account_email or "").lower():
        return False
    return bool(template.strip()) and template.strip() in (body or "")


@dataclass
class ReplySource:
    """The fields of a received email needed to build a reply."""

    from_header: str
    from_email: str
    to: list[str]
    cc: list[str]
    subject: str
    message_id: str
    references: list[str]
    body: str


def plan_recipients(src: ReplySource, account_email: str, extra: list[str]) -> tuple[list[str], list[str]]:
    account_lower = account_email.lower()
    seen: set[str] = set()
    to_addrs: list[str] = []
    cc_addrs: list[str] = []

    def add_once(target: list[str], addr: str) -> None:
        clean = (addr or "").strip()
        if clean and clean.lower() not in seen:
            seen.add(clean.lower())
            target.append(clean)

    # Reply-all always addresses the original sender, even when it is our own
    # account (self-sent test messages rely on it).
    add_once(to_addrs, src.from_email)
    for addr in src.cc:
        add_once(cc_addrs, addr)
    for addr in src.to:
        if addr.lower() != account_lower:
            add_once(cc_addrs, addr)
    for addr in extra:
        add_once(cc_addrs, addr)
    return to_addrs, cc_addrs


def build_reply_message(src: ReplySource, account_email: str, extra: list[str], template: str) -> EmailMessage:
    to_addrs, cc_addrs = plan_recipients(src, account_email, extra)
    reply = EmailMessage()
    reply["From"] = account_email
    reply["To"] = ", ".join(to_addrs)
    if cc_addrs:
        reply["Cc"] = ", ".join(cc_addrs)
    subject = sanitize_header_value(src.subject)
    reply["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    reply["Message-ID"] = make_msgid(domain=account_email.split("@")[-1])
    reply["In-Reply-To"] = src.message_id
    reply["References"] = " ".join([*src.references, src.message_id]).strip()
    reply["Date"] = email.utils.formatdate(localtime=True)
    quoted = "\n".join(f"> {line}" if line else ">" for line in src.body.splitlines())
    body = (
        f"{template.rstrip()}\n\n----- Original Message -----\n"
        f"From: {sanitize_header_value(src.from_header)}\nSubject: {subject}\n\n{quoted}\n"
    )
    reply.set_content(body)
    return reply
