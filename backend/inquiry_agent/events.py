"""Operational event log shown on the web UI (stored in PostgreSQL)."""
from __future__ import annotations

import logging

from .db import Database

log = logging.getLogger("inquiry_agent")


class EventLog:
    def __init__(self, db: Database):
        self.db = db

    def add(self, level: str, source: str, message: str, detail: str | None = None) -> None:
        getattr(log, level if level in {"info", "warning", "error"} else "info")("[%s] %s", source, message)
        try:
            self.db.run(
                "INSERT INTO events(level, source, message, detail) VALUES (%s, %s, %s, %s)",
                (level, source, message[:2000], (detail or None) and detail[:8000]),
            )
        except Exception:
            log.exception("Failed to persist event")

    def info(self, source: str, message: str, detail: str | None = None) -> None:
        self.add("info", source, message, detail)

    def warning(self, source: str, message: str, detail: str | None = None) -> None:
        self.add("warning", source, message, detail)

    def error(self, source: str, message: str, detail: str | None = None) -> None:
        self.add("error", source, message, detail)
