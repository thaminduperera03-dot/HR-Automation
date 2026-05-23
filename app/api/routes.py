from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator import process_request
from app.core.audit import count_audit, query_audit
from app.core.config import settings
from app.database.db import get_db
from app.memory.memory_manager import clear_user_stm, get_memory_snapshot
from app.memory.ltm import ltm_add
from app.schemas.models import (
    AuditEntry,
    AuditQueryParams,
    HealthResponse,
    HRRequest,
    HRResponse,
    ManualMemoryRequest,
    ManualMemoryResponse,
    MemorySnapshot,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# 1. POST /api/request
# ─────────────────────────────────────────────────────────────────────────────

@router.post(
    "/request",
    response_model=HRResponse,
    summary="Submit an HR request",
    description=(
        "Accepts a natural-language HR request, classifies its intent, "
        "routes it to the appropriate sub-agent, and returns a structured response."
    ),
)
async def submit_request(body: HRRequest) -> HRResponse:
    """
    Main pipeline endpoint.

    The orchestrator handles all internal state: memory retrieval,
    intent classification, agent routing, memory update, and audit logging.
    Errors are returned as friendly messages — raw tracebacks are never exposed.
    """
    try:
        result = await process_request(
            user_id=body.user_id,
            user_message=body.message,
            session_id=body.session_id,
            metadata=body.metadata,
        )
        return result
    except Exception as exc:
        logger.exception("Unhandled error in /api/request: %s", exc)
        raise HTTPException(
            status_code=500,
            detail=(
                "An unexpected error occurred. "
                "Please try again or contact HR support."
            ),
        ) from exc


# ─────────────────────────────────────────────────────────────────────────────
# 2. GET /api/audit
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/audit",
    response_model=list[AuditEntry],
    summary="Retrieve audit log entries",
    description=(
        "Returns paginated audit log records. Supports filtering by "
        "user_id, intent, and status."
    ),
)
async def get_audit(
    user_id: Optional[str]  = Query(None, description="Filter by employee ID"),
    intent:  Optional[str]  = Query(None, description="Filter by intent (SCHEDULING, LEAVE, …)"),
    status:  Optional[str]  = Query(None, description="Filter by status (SUCCESS, PARTIAL, FAILED)"),
    limit:   int            = Query(50, ge=1, le=500, description="Max records to return"),
    offset:  int            = Query(0,  ge=0, description="Pagination offset"),
    db: AsyncSession = Depends(get_db),
) -> list[AuditEntry]:
    params = AuditQueryParams(
        user_id=user_id,
        intent=intent,
        status=status,
        limit=limit,
        offset=offset,
    )
    return await query_audit(db, params)


# ─────────────────────────────────────────────────────────────────────────────
# 3. GET /api/memory/{user_id}
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/memory/{user_id}",
    response_model=MemorySnapshot,
    summary="View memory snapshot for a user",
    description="Returns both STM (in-session turns) and LTM (persisted significant events).",
)
async def get_memory(
    user_id:    str,
    session_id: Optional[str] = Query(None, description="Session ID for STM lookup"),
    db: AsyncSession = Depends(get_db),
) -> MemorySnapshot:
    sid = session_id or f"session-{user_id}"
    return await get_memory_snapshot(db=db, user_id=user_id, session_id=sid)


# ─────────────────────────────────────────────────────────────────────────────
# 4. POST /api/memory
# ─────────────────────────────────────────────────────────────────────────────

@router.post(
    "/memory",
    response_model=ManualMemoryResponse,
    summary="Add a long-term memory entry",
    description=(
        "Manually stores an LTM entry when its significance score meets the "
        "configured threshold. This supports explicit memory management."
    ),
)
async def add_memory(
    body: ManualMemoryRequest,
    db: AsyncSession = Depends(get_db),
) -> ManualMemoryResponse:
    entry = await ltm_add(
        db=db,
        user_id=body.user_id,
        event_type=body.event_type,
        summary=body.summary,
        significance=body.significance,
        request_id=body.request_id,
    )
    if entry is None:
        return ManualMemoryResponse(
            user_id=body.user_id,
            persisted=False,
            ltm_id=None,
            message="Memory was below the configured LTM significance threshold and was not persisted.",
        )
    return ManualMemoryResponse(
        user_id=body.user_id,
        persisted=True,
        ltm_id=entry.id,
        message="Long-term memory entry stored successfully.",
    )


# ─────────────────────────────────────────────────────────────────────────────
# 5. DELETE /api/memory/{user_id}
# ─────────────────────────────────────────────────────────────────────────────

@router.delete(
    "/memory/{user_id}",
    summary="Clear STM for a user",
    description=(
        "Clears short-term memory for the specified user. "
        "Pass session_id to clear a specific session only. "
        "LTM is never deleted through this endpoint."
    ),
)
async def delete_memory(
    user_id:    str,
    session_id: Optional[str] = Query(None, description="Specific session to clear; omit to clear all"),
) -> dict:
    cleared = await clear_user_stm(user_id, session_id)
    return {
        "user_id": user_id,
        "sessions_cleared": cleared,
        "note": "LTM is preserved; only STM was cleared.",
    }


# ─────────────────────────────────────────────────────────────────────────────
# 6. GET /health
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description="Verifies that the server, database, and LLM are reachable.",
    tags=["ops"],
)
async def health_check(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    try:
        total_audits = await count_audit(db)
        db_status = f"ok (audit_rows={total_audits})"
    except Exception as exc:
        logger.error("Health check DB failure: %s", exc)
        db_status = f"error: {exc}"

    llm_configured = bool(settings.use_llm and settings.openrouter_api_key)

    return HealthResponse(
        status="ok",
        version=settings.app_version,
        database=db_status,
        llm_configured=llm_configured,
        timestamp=datetime.now(timezone.utc),
    )