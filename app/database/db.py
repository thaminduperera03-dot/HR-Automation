from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator

from sqlalchemy import (
    Boolean, Column, DateTime, Float, Integer, String, Text, event, text
)
from sqlalchemy.ext.asyncio import (
    AsyncSession, async_sessionmaker, create_async_engine
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


# ─────────────────────────────────────────────────────────────────────────────
# Engine & session factory
# ─────────────────────────────────────────────────────────────────────────────

engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    connect_args={"check_same_thread": False},
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency that yields an async DB session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


# ─────────────────────────────────────────────────────────────────────────────
# ORM Base
# ─────────────────────────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


# ─────────────────────────────────────────────────────────────────────────────
# ORM Models
# ─────────────────────────────────────────────────────────────────────────────

class AuditLog(Base):
    """
    Append-only audit log.  No UPDATE or DELETE operations are ever performed
    on this table by application code; a SQLite trigger provides an additional
    safety net (see init_db below).
    """
    __tablename__ = "audit_logs"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    request_id     = Column(String(64), nullable=False, unique=True, index=True)
    user_id        = Column(String(64), nullable=False, index=True)
    session_id     = Column(String(64), nullable=True)
    timestamp      = Column(DateTime(timezone=True), nullable=False,
                            default=lambda: datetime.now(timezone.utc))
    intent         = Column(String(32), nullable=False)
    confidence     = Column(Float, nullable=False)
    sub_agent      = Column(String(32), nullable=False)
    user_message   = Column(Text, nullable=False)
    agent_response = Column(Text, nullable=False)
    status         = Column(String(16), nullable=False)
    error_detail   = Column(Text, nullable=True)


class LTMMemory(Base):
    """
    Long-Term Memory store.  Each row represents a significant HR event
    that should persist across sessions for a given user.
    """
    __tablename__ = "ltm_memories"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    user_id     = Column(String(64), nullable=False, index=True)
    event_type  = Column(String(32), nullable=False)   # LEAVE | SCHEDULING | …
    summary     = Column(Text, nullable=False)
    significance = Column(Float, nullable=False)        # 0.0 – 1.0
    created_at  = Column(DateTime(timezone=True), nullable=False,
                         default=lambda: datetime.now(timezone.utc))
    request_id  = Column(String(64), nullable=True)     # backlink to audit_logs


# ─────────────────────────────────────────────────────────────────────────────
# DB initialisation
# ─────────────────────────────────────────────────────────────────────────────

async def init_db() -> None:
    """
    Create all tables and install an append-only trigger on audit_logs.

    BUG FIX (starter-code issue #1):
        The original code used `engine.execute()` which was removed in
        SQLAlchemy 2.0.  Fixed by using `conn.execute(text(...))` inside an
        async `begin()` context.
    """
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

        # SQLite trigger that prevents any UPDATE on audit_logs
        await conn.execute(text("""
            CREATE TRIGGER IF NOT EXISTS prevent_audit_update
            BEFORE UPDATE ON audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'audit_logs is append-only: UPDATE is forbidden');
            END;
        """))

        # SQLite trigger that prevents any DELETE on audit_logs
        await conn.execute(text("""
            CREATE TRIGGER IF NOT EXISTS prevent_audit_delete
            BEFORE DELETE ON audit_logs
            BEGIN
                SELECT RAISE(ABORT, 'audit_logs is append-only: DELETE is forbidden');
            END;
        """))
