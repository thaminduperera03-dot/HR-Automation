from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import AuditLog
from app.schemas.models import AuditEntry, AuditQueryParams

logger = logging.getLogger(__name__)


async def write_audit(
    db: AsyncSession,
    *,
    request_id: str,
    user_id: str,
    session_id: Optional[str],
    intent: str,
    confidence: float,
    sub_agent: str,
    user_message: str,
    agent_response: str,
    status: str,
    error_detail: Optional[str] = None,
) -> AuditLog:
    """
    Append one record to the audit log.

    This is the ONLY function in the codebase that inserts into audit_logs.
    No update or delete path exists in application code.
    """
    entry = AuditLog(
        request_id=request_id,
        user_id=user_id,
        session_id=session_id,
        timestamp=datetime.now(timezone.utc),
        intent=intent,
        confidence=confidence,
        sub_agent=sub_agent,
        user_message=user_message,
        agent_response=agent_response,
        status=status,
        error_detail=error_detail,
    )
    db.add(entry)
    try:
        await db.flush()          # persist within current transaction
    except Exception as exc:
        logger.error("Failed to write audit entry for request_id=%s: %s",
                     request_id, exc)
        raise   # ← BUG FIX: do not swallow audit failures silently
    logger.info(
        "Audit written | request_id=%s user=%s intent=%s status=%s",
        request_id, user_id, intent, status,
    )
    return entry


async def query_audit(
    db: AsyncSession,
    params: AuditQueryParams,
) -> list[AuditEntry]:
    """
    Return audit entries filtered by the supplied query parameters.

    Filters are ANDed together; all filters are optional.
    Results are ordered by timestamp DESC (most recent first).
    """
    stmt = select(AuditLog).order_by(AuditLog.timestamp.desc())

    if params.user_id:
        stmt = stmt.where(AuditLog.user_id == params.user_id)
    if params.intent:
        stmt = stmt.where(AuditLog.intent == params.intent.upper())
    if params.status:
        stmt = stmt.where(AuditLog.status == params.status.upper())

    stmt = stmt.offset(params.offset).limit(params.limit)
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [AuditEntry.model_validate(r) for r in rows]


async def count_audit(db: AsyncSession) -> int:
    """Return total number of audit log entries (used by /health)."""
    result = await db.execute(select(func.count()).select_from(AuditLog))
    return result.scalar_one()
