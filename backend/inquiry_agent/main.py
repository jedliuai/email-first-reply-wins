"""Entry point: migrate DB, seed settings, start workers and the web server."""
from __future__ import annotations

import logging
import os
import sys
import time
from contextlib import asynccontextmanager
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

import uvicorn

from . import __version__
from .api import create_app
from .auth import Auth
from .db import Database
from .service import Agent
from .settings import SettingsStore
from .workers import Supervisor

log = logging.getLogger("inquiry_agent")


def setup_logging(log_dir: str) -> None:
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(name)s %(message)s")
    file_handler = TimedRotatingFileHandler(Path(log_dir) / "inquiry-agent.log", when="midnight", backupCount=14,
                                            encoding="utf-8")
    file_handler.setFormatter(fmt)
    stream = logging.StreamHandler(sys.stdout)
    stream.setFormatter(fmt)
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers = [file_handler, stream]
    for noisy in ("httpx", "urllib3", "Lark"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def connect_db(dsn: str) -> Database:
    db = Database(dsn)
    for attempt in range(1, 31):
        try:
            db.open(wait_seconds=10)
            return db
        except Exception as exc:
            log.warning("Waiting for database (%s/30): %s", attempt, exc)
            time.sleep(2)
    raise SystemExit("Cannot connect to PostgreSQL")


def build():
    data_dir = os.getenv("DATA_DIR", "data")
    setup_logging(os.getenv("LOG_DIR", "logs"))
    dsn = os.getenv("DATABASE_URL", "postgresql://inquiry:inquiry@localhost:5432/inquiry")
    db = connect_db(dsn)
    applied = db.migrate()
    if applied:
        log.info("Applied migrations: %s", applied)
    settings = SettingsStore(db)
    seeded = settings.seed_from_env()
    agent = Agent(db, settings, data_dir)
    if seeded:
        agent.events.info("system", f"已从环境变量导入初始配置：{', '.join(seeded)}")
    auth = Auth(settings)
    if auth.setup_required and os.getenv("ADMIN_PASSWORD"):
        auth.set_password(os.environ["ADMIN_PASSWORD"])
    supervisor = Supervisor(agent)
    app = create_app(agent, supervisor, auth, os.getenv("STATIC_DIR", "static"))

    @asynccontextmanager
    async def lifespan(_app):
        agent.events.info("system", f"询盘助手 v{__version__} 已启动")
        supervisor.start()
        yield
        supervisor.stop()
        db.close()

    app.router.lifespan_context = lifespan
    return app


def main() -> None:
    app = build()
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")), log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
