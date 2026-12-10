import pytest

from inquiry_agent import ai, service
from inquiry_agent.channels import IncomingMessage
from inquiry_agent.mailbox import FetchResult

from conftest import raw_email

INQUIRY = {
    "category": "inquiry", "is_new_customer_inquiry": True, "confidence": "high",
    "subject_zh": "询价", "body_zh": "请报价100kg扑热息痛", "key_points": ["数量：100 kg"], "summary_zh": "印度客户询价扑热息痛",
    "sender": {"name": "Raj Kumar", "title": "Purchase Manager", "country": "印度",
               "phones": [{"number": "+91 98765 43210", "country": "印度"}]},
    "company": {"name": "Pharma India Pvt Ltd", "type": "customer", "country": "印度",
                "main_products": ["Paracetamol", "Ibuprofen"], "description": "印度制剂厂"},
    "products": ["Paracetamol"],
    "other_contacts": [{"name": "Anna", "email": "anna@pharmaindia.in", "title": "QA"}],
}


def fake_ai(result):
    def _analyze(from_header, subject, body, cfg):
        return dict(result, sender=dict(result.get("sender") or {}), company=dict(result.get("company") or {})), \
            ai.Usage("deepseek-chat", 1000, 200, 300, 900)
    return _analyze


def run_one(agent):
    row = agent.claim_pending()
    assert row is not None
    return agent.analyze_email(row)


def test_inquiry_creates_contacts_company_ticket_and_notification(agent, monkeypatch):
    monkeypatch.setattr(ai, "analyze", fake_ai(INQUIRY))
    eid = agent.ingest("INBOX", 1, 10, raw_email(cc="Anna <anna@pharmaindia.in>, Boss <boss@ourco.com>, x@gmail.com"))
    assert eid
    assert run_one(agent) == "ticket"

    db = agent.db
    email = db.one("SELECT * FROM emails WHERE id=%s", (eid,))
    assert email["status"] == "done" and email["category"] == "inquiry" and email["is_inquiry"]
    assert "body_zh" not in email["analysis"] and email["analysis"]["key_points"] == ["数量：100 kg"]
    company = db.one("SELECT * FROM companies WHERE dedupe_key='domain:pharmaindia.in'")
    assert company["name"] == "Pharma India Pvt Ltd" and company["country"] == "印度"
    assert set(company["main_products"]) == {"Paracetamol", "Ibuprofen"}
    assert company["category"] == "customer" and company["email_count"] == 1

    contacts = {r["email"]: r for r in db.all("SELECT * FROM contacts")}
    raj = contacts["raj@pharmaindia.in"]
    assert raj["name"] == "Raj Kumar" and raj["phones"] == ["+91 98765 43210"] and raj["sent_count"] == 1
    assert raj["company_id"] == company["id"] and raj["category"] == "customer"
    assert contacts["anna@pharmaindia.in"]["company_id"] == company["id"]
    assert contacts["boss@ourco.com"]["category"] == "internal"
    assert contacts["x@gmail.com"]["company_id"] is None
    assert "sales@ourco.com" not in contacts  # our own account is never a contact
    roles = {(r["email"], r["role"]) for r in db.all(
        "SELECT c.email, ec.role FROM email_contacts ec JOIN contacts c ON c.id=ec.contact_id")}
    assert ("raj@pharmaindia.in", "from") in roles and ("anna@pharmaindia.in", "cc") in roles
    assert ("anna@pharmaindia.in", "signature") in roles

    ticket = db.one("SELECT * FROM tickets")
    assert ticket["ticket_no"] == 1 and ticket["status"] == "pending_review"
    out = db.one("SELECT * FROM outbox")
    assert out["channel"] == "telegram" and "新询盘 001" in out["text"]
    notice = out["payload"]["notice"]
    assert notice["no"] == "001" and notice["email"] == "raj@pharmaindia.in"

    # the outbox delivers the structured notice to channels that support it
    sent = []

    class Rich:
        def send_notice(self, chat_id, n, fallback):
            sent.append(("notice", n["no"], fallback))

        def send_message(self, chat_id, text):
            sent.append(("text", text))

    agent.client_for = lambda channel, cfg=None: Rich()
    assert agent.send_outbox_once() == 1
    assert sent == [("notice", "001", out["text"])]
    usage = db.one("SELECT * FROM ai_usage")
    # 300 cached*0.2 + 700 miss*2 + 200 out*3 per million
    assert float(usage["cost"]) == pytest.approx((300 * 0.2 + 700 * 2 + 200 * 3) / 1e6)


def test_second_email_from_same_company_merges(agent, monkeypatch):
    monkeypatch.setattr(ai, "analyze", fake_ai(INQUIRY))
    agent.ingest("INBOX", 1, 10, raw_email())
    run_one(agent)
    second = dict(INQUIRY, category="customer", is_new_customer_inquiry=False,
                  company=dict(INQUIRY["company"], main_products=["Amoxicillin"]))
    monkeypatch.setattr(ai, "analyze", fake_ai(second))
    agent.ingest("INBOX", 1, 11, raw_email(message_id="<m2@pharmaindia.in>", sender="Raj <RAJ@pharmaindia.in>"))
    run_one(agent)
    assert agent.db.scalar("SELECT count(*) FROM companies") == 1
    company = agent.db.one("SELECT * FROM companies")
    assert company["email_count"] == 2 and "Amoxicillin" in company["main_products"]
    assert agent.db.scalar("SELECT sent_count FROM contacts WHERE lower(email)='raj@pharmaindia.in'") == 2
    assert agent.db.scalar("SELECT count(*) FROM tickets") == 1  # customer follow-up is not a new inquiry


def test_scam_is_recorded_but_not_cleaned_into_contacts(agent, monkeypatch):
    monkeypatch.setattr(ai, "analyze", fake_ai({"category": "scam", "confidence": "high", "junk_reason": "改账户诈骗"}))
    agent.ingest("INBOX", 1, 10, raw_email(sender="CEO <ceo@evil.biz>", subject="Urgent bank change"))
    assert run_one(agent) == "scam"
    assert agent.db.scalar("SELECT count(*) FROM contacts") == 0
    assert agent.db.scalar("SELECT count(*) FROM companies") == 0
    assert agent.db.scalar("SELECT count(*) FROM tickets") == 0
    assert agent.db.scalar("SELECT is_valuable FROM emails") is False


def test_thread_follow_up_does_not_create_new_ticket(agent, monkeypatch):
    monkeypatch.setattr(ai, "analyze", fake_ai(INQUIRY))
    agent.ingest("INBOX", 1, 10, raw_email())
    run_one(agent)
    eid = agent.ingest("INBOX", 1, 11, raw_email(message_id="<m2@x>", references="<m1@pharmaindia.in>"))
    assert agent.db.scalar("SELECT thread_ticket_id FROM emails WHERE id=%s", (eid,)) is not None
    run_one(agent)
    assert agent.db.scalar("SELECT count(*) FROM tickets") == 1


def test_duplicate_and_own_reply_are_skipped(agent):
    agent.ingest("INBOX", 1, 10, raw_email())
    dup = agent.ingest("垃圾邮件", 7, 3, raw_email())
    own = agent.ingest("INBOX", 1, 12, raw_email(sender="sales@ourco.com", message_id="<r@ourco.com>",
                                                  body="Dear friend,\nGood day!\nGlad to receive your email, and I will contact you soon.\nBest Regards!\nJed\n"))
    rows = {r["id"]: r for r in agent.db.all("SELECT id, status, skip_reason FROM emails")}
    assert rows[dup]["skip_reason"] == "duplicate"
    assert rows[own]["skip_reason"] == "own_auto_reply"
    assert agent.ingest("INBOX", 1, 10, raw_email()) is None  # same UID twice


def test_ai_failure_retries_then_falls_back(agent, monkeypatch):
    def boom(*a, **k):
        raise ai.AIError("HTTP 500", ai.Usage("deepseek-chat"))
    monkeypatch.setattr(ai, "analyze", boom)
    eid = agent.ingest("INBOX", 1, 10, raw_email())
    assert run_one(agent) == "retry"
    assert agent.db.scalar("SELECT status FROM emails WHERE id=%s", (eid,)) == "pending"
    agent.db.run("UPDATE emails SET attempts=%s, next_attempt_at=now() WHERE id=%s", (service.MAX_AI_ATTEMPTS - 1, eid))
    assert run_one(agent) == "ticket"  # keyword fallback still flags "quote"
    row = agent.db.one("SELECT * FROM emails WHERE id=%s", (eid,))
    assert row["used_fallback"] and row["status"] == "done"
    assert agent.db.scalar("SELECT count(*) FROM contacts") == 0  # no cleaning from guesses
    assert agent.db.scalar("SELECT count(*) FROM ai_usage WHERE NOT ok") == 2


def test_ai_outage_fallback_does_not_push_non_inquiries(agent, monkeypatch):
    def boom(*a, **k):
        raise ai.AIError("HTTP 500", ai.Usage("deepseek-chat"))
    monkeypatch.setattr(ai, "analyze", boom)
    eid = agent.ingest("INBOX", 1, 10, raw_email(subject="Hello", body="Happy new year to your team"))
    agent.db.run("UPDATE emails SET attempts=%s WHERE id=%s", (service.MAX_AI_ATTEMPTS - 1, eid))
    run_one(agent)
    assert agent.db.scalar("SELECT count(*) FROM tickets") == 0
    assert agent.db.scalar("SELECT count(*) FROM outbox") == 0


class FakeMail:
    sent = []

    def __init__(self, cfg):
        pass

    def send(self, message):
        FakeMail.sent.append(message)

    def append_sent(self, folder, message):
        pass


def test_approve_sends_once_and_reports(agent, monkeypatch):
    monkeypatch.setattr(ai, "analyze", fake_ai(INQUIRY))
    monkeypatch.setattr(service, "MailClient", FakeMail)
    FakeMail.sent = []
    agent.ingest("INBOX", 1, 10, raw_email(cc="anna@pharmaindia.in"))
    run_one(agent)
    ok, msg = agent.approve(1, "web")
    assert ok and "已回复" in msg
    assert FakeMail.sent[0]["To"] == "raj@pharmaindia.in"
    assert "boss@ourco.com" in FakeMail.sent[0]["Cc"]
    ok2, msg2 = agent.approve(1, "web")
    assert not ok2 and "已回复" in msg2 and len(FakeMail.sent) == 1
    assert agent.skip(1, "web")[0] is False
    assert agent.approve(99, "web") == (False, "编号 099 不存在")


def test_chat_commands_bind_and_approve(agent, monkeypatch):
    monkeypatch.setattr(ai, "analyze", fake_ai(INQUIRY))
    monkeypatch.setattr(service, "MailClient", FakeMail)
    FakeMail.sent = []
    agent.ingest("INBOX", 1, 10, raw_email())
    run_one(agent)
    # stranger chat is ignored
    agent.handle_message(IncomingMessage("telegram", "999", "001"))
    assert FakeMail.sent == []
    # bind a new chat, then approve from it
    code = agent.bind_codes.new("telegram")
    agent.handle_message(IncomingMessage("telegram", "777", f"绑定 {code}"))
    assert agent.cfg.telegram_chat_id == "777"
    agent.handle_message(IncomingMessage("telegram", "777", "第1个先等等"))
    assert FakeMail.sent == []
    agent.handle_message(IncomingMessage("telegram", "777", "1"))
    assert len(FakeMail.sent) == 1
    texts = [r["text"] for r in agent.db.all("SELECT text FROM outbox ORDER BY id")]
    assert any("绑定成功" in t for t in texts) and any("已回复所有人" in t for t in texts)


def test_mail_poller_baseline_then_new_mail(agent, monkeypatch):
    from inquiry_agent import workers

    calls = []

    class FakeClient:
        def __init__(self, cfg):
            pass

        def fetch_new(self, folder, last_uid, uidvalidity):
            calls.append((folder, last_uid, uidvalidity))
            if last_uid is None:
                return FetchResult(5, 100, [])
            return FetchResult(5, 101, [(101, raw_email(message_id=f"<{folder}@x>"))])

    monkeypatch.setattr(workers, "MailClient", FakeClient)
    agent.settings.update({"monitor_folders": ["INBOX"]})
    sup = workers.Supervisor(agent)
    import threading

    stop = threading.Event()
    st = workers.WorkerStatus("mail", "邮件监控")
    orig_wait = stop.wait
    rounds = {"n": 0}

    def wait(t=None):
        rounds["n"] += 1
        if rounds["n"] >= 2:
            stop.set()
        return stop.is_set()

    stop.wait = wait  # type: ignore[method-assign]
    sup._mail_loop(stop, st)
    assert calls[0] == ("INBOX", None, None)
    assert calls[1] == ("INBOX", 100, 5)
    assert agent.db.scalar("SELECT last_uid FROM mailbox_state WHERE folder='INBOX'") == 101
    assert agent.db.scalar("SELECT count(*) FROM emails") == 1
