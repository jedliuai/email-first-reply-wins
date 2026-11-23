from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

MIGRATIONS_DIR = Path(__file__).parent / "migrations"
log = logging.getLogger(__name__)

__all__ = ["Database", "Jsonb"]


class Database:
    def __init__(self, dsn: str, max_size: int = 12):
        self.dsn = dsn
        self.pool = ConnectionPool(
            dsn,
            min_size=1,
            max_size=max_size,
            kwargs={"row_factory": dict_row},
            open=False,
        )

    def open(self, wait_seconds: float = 60) -> None:
        self.pool.open(wait=True, timeout=wait_seconds)

    def close(self) -> None:
        self.pool.close()

    @contextmanager
    def tx(self) -> Iterator[Connection]:
        """A pooled connection inside one transaction (commit on success)."""
        with self.pool.connection() as conn:
            yield conn

    def all(self, sql: str, params: Any = None) -> list[dict]:
        with self.tx() as conn:
            return list(conn.execute(sql, params))

    def one(self, sql: str, params: Any = None) -> dict | None:
        with self.tx() as conn:
            return conn.execute(sql, params).fetchone()

    def scalar(self, sql: str, params: Any = None) -> Any:
        row = self.one(sql, params)
        return next(iter(row.values())) if row else None

    def run(self, sql: str, params: Any = None) -> int:
        with self.tx() as conn:
            return conn.execute(sql, params).rowcount

    def migrate(self) -> list[str]:
        applied: list[str] = []
        with self.tx() as conn:
            # Serialize concurrent starters.
            conn.execute("SELECT pg_advisory_xact_lock(4242001)")
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
            )
            done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
            for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                if path.stem in done:
                    continue
                log.info("Applying migration %s", path.name)
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute("INSERT INTO schema_migrations(version) VALUES (%s)", (path.stem,))
                applied.append(path.stem)
        return applied
