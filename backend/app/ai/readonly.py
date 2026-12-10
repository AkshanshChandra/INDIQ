"""Database access for AI tools: read-only by construction.

* Every transaction opened through ``ai_session()`` starts with ``SET TRANSACTION READ ONLY`` and a statement
  timeout, so PostgreSQL itself rejects INSERT/UPDATE/DELETE/DDL and stops slow queries, whatever the SQL.
* ``AI_DATABASE_URL`` may point at a dedicated role that only has SELECT on the analytical tables
  (see docs/ai.md for the GRANT statements); without it the main connection is used, still read-only per transaction.
* Tools never accept SQL from the model: they call fixed, parameterised query functions.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.db import engine as main_engine


@lru_cache
def _engine() -> Engine:
    s = get_settings()
    if s.ai_database_url:
        return create_engine(s.ai_database_url, pool_pre_ping=True, pool_size=5, max_overflow=5)
    return main_engine


@lru_cache
def _factory() -> sessionmaker:
    factory = sessionmaker(bind=_engine(), autoflush=False, expire_on_commit=False)
    timeout = int(get_settings().ai_statement_timeout_ms)

    @event.listens_for(factory, "after_begin")
    def _read_only(session: Session, transaction, connection) -> None:  # noqa: ANN001
        connection.exec_driver_sql("SET TRANSACTION READ ONLY")
        connection.execute(text("SELECT set_config('statement_timeout', :t, true)"), {"t": str(timeout)})

    return factory


@contextmanager
def ai_session() -> Iterator[Session]:
    db = _factory()()
    try:
        yield db
    finally:
        db.rollback()  # nothing to commit, ever
        db.close()
