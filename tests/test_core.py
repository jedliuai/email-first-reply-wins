from inquiry_agent.core import (build_notice, build_notification_text, extract_phone_candidates, normalize_analysis,
                                normalize_phones, parse_command, phone_country_hint, render_notice_feishu,
                                render_notice_telegram, should_notify)
from inquiry_agent.mailbox import imap_utf7_decode, imap_utf7_encode
from inquiry_agent.mailparse import ReplySource, build_reply_message, is_own_auto_reply, parse_email_message
from inquiry_agent.settings import MASK, FIELD_MAP, coerce

from conftest import raw_email


def test_parse_command_only_pure_numbers_approve():
    assert parse_command("001").action == "approve"
    assert parse_command("#1，#3 5").numbers == [1, 3, 5]
    assert parse_command("编号：12").numbers == [12]
    # ordinary chat never approves
    assert parse_command("第2个先放着").action == "unknown"
    assert parse_command("+86 138 0000 0000").action == "unknown"
    assert parse_command("跳过 002").action == "skip"
    assert parse_command("跳过 002").numbers == [2]
    assert parse_command("跳过这个").action == "unknown"
    assert parse_command("绑定 123456").code == "123456"
    assert parse_command("/start 654321").action == "bind"
    assert parse_command("帮助").action == "help"


def test_phones_and_country():
    phones = extract_phone_candidates("Call +91 98765 43210 or 0086-21-5555-6666")
    assert phones[0] == "+91 98765 43210"
    assert phone_country_hint("+91 98765") == "印度"
    assert phone_country_hint("0086 21") == "中国"


def test_normalize_analysis_fixes_inconsistent_ai_output():
    a = normalize_analysis({"category": "SPAM", "is_new_customer_inquiry": True, "confidence": "weird"}, "")
    assert a["category"] == "spam"
    assert a["is_new_customer_inquiry"] is False
    assert a["is_valuable"] is False
    assert a["confidence"] == "uncertain"
    b = normalize_analysis({"category": "nonsense", "is_new_customer_inquiry": True}, "tel +44 20 1234 5678")
    assert b["category"] == "inquiry" and b["is_valuable"]
    assert b["sender"]["phones"][0]["country"] == "英国"


def test_should_notify():
    assert should_notify({"category": "inquiry", "confidence": "high"})
    assert not should_notify({"category": "supplier", "confidence": "high"})
    assert should_notify({"category": "customer", "confidence": "uncertain"})
    assert not should_notify({"category": "customer", "confidence": "uncertain"}, notify_uncertain=False)
    assert not should_notify({"category": "scam", "confidence": "low"})


def test_notification_text_is_short_and_structured():
    analysis = {"confidence": "high", "subject_zh": "印度客户询购扑热息痛 5 吨", "summary_zh": "印度药企要扑热息痛报价",
                "key_points": ["产品：扑热息痛（Paracetamol）", "数量：5 吨"],
                "sender": {"name": "Raj", "phones": [{"number": "+91 1234 5678", "country": "印度"}]},
                "company": {"name": "X Pharma", "country": "印度"}}
    text = build_notification_text(7, "Raj Kumar <raj@x.in>", analysis, "INBOX")
    assert "新询盘 007" in text and "• 数量：5 吨" in text and "跳过 007" in text
    assert text.count("raj@x.in") == 1          # the address appears once
    assert "+91 1234 5678" in text and "（印度）" in text and "X Pharma（印度）" in text
    assert "INBOX" not in text                  # only unusual folders are mentioned
    assert "垃圾邮件" in build_notification_text(7, "raj@x.in", analysis, "垃圾邮件")


def test_same_phone_in_two_formats_is_listed_once():
    phones = normalize_phones([{"number": "0092-21-34320524"}, {"number": "+92-21-34320524"}],
                              "tel +92 21 3432 0524 / 0092-300-2233586")
    assert [p["number"] for p in phones] == ["0092-21-34320524", "+92-300-2233586"]


def test_rich_renderers_escape_and_structure():
    n = build_notice(3, "A <b>", "a@x.com", {"confidence": "uncertain", "subject_zh": "要 *货* <script>",
                                             "key_points": ["产品：A&B"]}, "垃圾邮件")
    card = render_notice_feishu(n)
    assert card["header"]["template"] == "orange" and "新询盘 003" in card["header"]["title"]["content"]
    body = str(card["elements"])
    assert "**需求**" in body and "跳过 003" in body and "在「垃圾邮件」文件夹" in body
    assert "A ＜b＞" in body and "<b>" not in body  # sender text cannot inject card markup
    tg = render_notice_telegram(n)
    assert "&lt;script&gt;" in tg and "A&amp;B" in tg and "<b>新询盘 003</b>" in tg


def test_utf7_roundtrip():
    assert imap_utf7_encode("垃圾邮件") == "&V4NXPpCuTvY-"
    assert imap_utf7_decode("&V4NXPpCuTvY-") == "垃圾邮件"
    assert imap_utf7_decode("A&-B") == "A&B"


def test_parse_and_reply_all():
    p = parse_email_message(raw_email(cc="Anna <anna@pharmaindia.in>", to="sales@ourco.com, other@vendor.cn",
                                      references="<a@x> <b@x>"), "INBOX", "5")
    assert p.from_email == "raj@pharmaindia.in" and p.from_name == "Raj Kumar"
    assert p.references == ["<a@x>", "<b@x>"]
    src = ReplySource(p.sender, p.from_email, p.to, p.cc, p.subject, p.message_id, p.references, p.body)
    msg = build_reply_message(src, "sales@ourco.com", ["boss@ourco.com"], "Hello")
    assert msg["To"] == "raj@pharmaindia.in"
    assert msg["Cc"] == "anna@pharmaindia.in, other@vendor.cn, boss@ourco.com"
    assert msg["Subject"] == "Re: Need quotation"
    assert msg["References"] == "<a@x> <b@x> <m1@pharmaindia.in>"
    assert msg.get_content().startswith("Hello")


def test_own_auto_reply_detection():
    assert is_own_auto_reply("Sales@ourco.com", "Hi\nDear friend,\nThanks", "sales@ourco.com", "Dear friend,\nThanks")
    assert not is_own_auto_reply("raj@x.in", "Dear friend,\nThanks", "sales@ourco.com", "Dear friend,\nThanks")


def test_telegram_client_sends_long_poll_params(monkeypatch):
    from inquiry_agent.channels import TelegramClient

    calls = []

    class Resp:
        status_code = 200

        def json(self):
            return {"ok": True, "result": [{"update_id": 1}]}

    client = TelegramClient("123:abc", proxy="socks5h://127.0.0.1:1080")
    assert client.session.proxies["https"] == "socks5h://127.0.0.1:1080"
    monkeypatch.setattr(client.session, "post", lambda url, json, timeout: calls.append((url, json, timeout)) or Resp())
    assert client.get_updates(5) == [{"update_id": 1}]
    url, payload, timeout = calls[0]
    assert url.endswith("/getUpdates") and payload["timeout"] == 10 and payload["offset"] == 5 and timeout == 20
    client.send_message("42", "hi")
    assert calls[1][1] == {"chat_id": "42", "text": "hi", "disable_web_page_preview": True}


def test_settings_coerce():
    assert coerce(FIELD_MAP["monitor_folders"], "INBOX，垃圾邮件; Spam") == ["INBOX", "垃圾邮件", "Spam"]
    assert coerce(FIELD_MAP["dry_run"], "yes") is True
    assert coerce(FIELD_MAP["notify_channel"], "bogus") == "telegram"
    assert MASK
