from fastapi.testclient import TestClient

from inquiry_agent import ai
from inquiry_agent.api import create_app
from inquiry_agent.auth import Auth
from inquiry_agent.settings import MASK
from inquiry_agent.workers import Supervisor

from conftest import raw_email
from test_pipeline import INQUIRY, fake_ai, run_one


def make_client(agent):
    auth = Auth(agent.settings)
    app = create_app(agent, Supervisor(agent), auth, None)
    return TestClient(app)


def test_auth_flow_and_protection(agent):
    c = make_client(agent)
    assert c.get("/api/status").status_code == 401
    assert c.get("/api/auth/me").json()["setup_required"] is True
    assert c.post("/api/auth/setup", json={"password": "short"}).status_code == 400
    assert c.post("/api/auth/setup", json={"password": "longenough1"}).status_code == 200
    assert c.get("/api/status").status_code == 200  # cookie set by setup
    c.cookies.clear()
    assert c.post("/api/auth/login", json={"password": "wrong-pass"}).status_code == 401
    assert c.post("/api/auth/login", json={"password": "longenough1"}).status_code == 200
    assert c.post("/api/auth/setup", json={"password": "another123"}).status_code == 400


def login(c):
    c.post("/api/auth/setup", json={"password": "longenough1"})


def test_settings_masks_secrets_and_keeps_them(agent):
    c = make_client(agent)
    login(c)
    data = c.get("/api/settings").json()
    assert data["values"]["email_password"] == MASK
    assert data["values"]["deepseek_api_key"] == MASK
    r = c.put("/api/settings", json={"values": {"email_password": MASK, "poll_interval_seconds": "45"}})
    assert r.json()["changed"] == ["poll_interval_seconds"]
    assert agent.cfg.email_password == "pw"
    assert agent.cfg.poll_interval_seconds == 45


def test_lists_detail_and_export(agent, monkeypatch):
    monkeypatch.setattr(ai, "analyze", fake_ai(INQUIRY))
    agent.ingest("INBOX", 1, 10, raw_email(cc="anna@pharmaindia.in"))
    run_one(agent)
    c = make_client(agent)
    login(c)

    status = c.get("/api/status").json()
    assert status["totals"]["pending_tickets"] == 1 and status["today"]["inquiries"] == 1

    tickets = c.get("/api/tickets?status=open").json()
    assert tickets["total"] == 1 and tickets["items"][0]["country"] == "印度"
    detail = c.get("/api/tickets/1").json()
    assert detail["preview"]["to"] == ["raj@pharmaindia.in"]
    assert "boss@ourco.com" in detail["preview"]["cc"]

    emails = c.get("/api/emails?category=valuable").json()
    assert emails["total"] == 1 and emails["items"][0]["ticket_no"] == 1

    contacts = c.get("/api/contacts?q=pharma").json()
    assert {i["email"] for i in contacts["items"]} == {"raj@pharmaindia.in", "anna@pharmaindia.in"}
    raj = next(i for i in contacts["items"] if i["email"] == "raj@pharmaindia.in")
    cdetail = c.get(f"/api/contacts/{raj['id']}").json()
    assert [p["email"] for p in cdetail["cc_contacts"]] == ["anna@pharmaindia.in"]

    companies = c.get("/api/companies?q=paracetamol").json()
    assert companies["total"] == 1 and companies["items"][0]["contact_count"] == 2
    cid = companies["items"][0]["id"]
    assert c.patch(f"/api/companies/{cid}", json={"notes": "老客户介绍"}).status_code == 200
    assert c.get("/api/companies?q=老客户").json()["total"] == 1

    csv_resp = c.get("/api/export/contacts?format=csv")
    assert csv_resp.status_code == 200 and "raj@pharmaindia.in" in csv_resp.content.decode("utf-8-sig")
    xlsx = c.get("/api/export/companies?format=xlsx")
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"

    assert c.get("/api/stats/daily").status_code == 200
    ai_stats = c.get("/api/stats/ai").json()
    assert ai_stats["month"]["calls"] == 1
    assert c.get("/api/events").json()["total"] >= 1
    assert c.post("/api/bind/telegram").json()["code"].isdigit()
