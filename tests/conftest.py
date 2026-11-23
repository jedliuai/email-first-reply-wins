import os

import pytest

from inquiry_agent.db import Database
from inquiry_agent.service import Agent
from inquiry_agent.settings import SettingsStore

TEST_DSN = os.getenv("TEST_DATABASE_URL", "postgresql://test:test@127.0.0.1:56543/test")


@pytest.fixture
def db():
    database = Database(TEST_DSN, max_size=4)
    try:
        database.open(wait_seconds=5)
    except Exception:
        pytest.skip("PostgreSQL test database not reachable (set TEST_DATABASE_URL)")
    with database.tx() as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
    database.migrate()
    yield database
    database.close()


@pytest.fixture
def agent(db, tmp_path):
    settings = SettingsStore(db)
    settings.update({
        "email_account": "sales@ourco.com",
        "email_password": "pw",
        "imap_host": "imap.example.com",
        "smtp_host": "smtp.example.com",
        "deepseek_api_key": "sk-test",
        "notify_channel": "telegram",
        "telegram_bot_token": "123:abc",
        "telegram_chat_id": "42",
        "reply_extra_recipients": "boss@ourco.com",
    })
    return Agent(db, settings, str(tmp_path))


def raw_email(subject="Need quotation", body="Please quote 100kg Paracetamol. Tel +91 98765 43210",
              sender="Raj Kumar <raj@pharmaindia.in>", to="sales@ourco.com", cc="", message_id="<m1@pharmaindia.in>",
              references="") -> bytes:
    headers = [f"From: {sender}", f"To: {to}", f"Subject: {subject}", f"Message-ID: {message_id}",
               "Date: Mon, 23 Nov 2026 10:00:00 +0800"]
    if cc:
        headers.append(f"Cc: {cc}")
    if references:
        headers.append(f"References: {references}")
        headers.append(f"In-Reply-To: {references.split()[-1]}")
    return ("\r\n".join(headers) + "\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n" + body).encode()
