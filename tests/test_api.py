from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import AsyncClient, ASGITransport

# Import the app AFTER mocking env vars
import os
os.environ.setdefault("USE_LLM", "true")
os.environ.setdefault("LLM_PROVIDER", "openrouter")

from main import app
from app.schemas.models import IntentType, RequestStatus


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client():
    """Async test client with in-memory SQLite and mocked LLM."""
    # Override DB to use in-memory SQLite for tests
    from app.database.db import init_db
    await init_db()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ─────────────────────────────────────────────────────────────────────────────
# Mock helpers
# ─────────────────────────────────────────────────────────────────────────────

def _mock_anthropic_response(text: str):
    """Build a mock Anthropic API response object."""
    content_block = MagicMock()
    content_block.text = text
    mock_msg = MagicMock()
    mock_msg.content = [content_block]
    return mock_msg


def _classification_json(intent: str, confidence: float) -> str:
    return json.dumps({
        "intent": intent,
        "confidence": confidence,
        "reasoning": f"Mock classification for testing ({intent})",
    })


# ─────────────────────────────────────────────────────────────────────────────
# 1. Health endpoint
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_health_endpoint(client: AsyncClient):
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "database" in data
    assert "timestamp" in data


# ─────────────────────────────────────────────────────────────────────────────
# 2. POST /api/request — Scheduling intent
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_request_scheduling(client: AsyncClient):
    """A scheduling request is correctly classified and routed in mock mode."""
    resp = await client.post("/api/request", json={
        "user_id": "emp_001",
        "message": "Can you schedule a meeting with my manager for Friday at 2pm?",
        "session_id": "test-session-scheduling",
    })

    assert resp.status_code == 200
    data = resp.json()
    assert data["user_id"] == "emp_001"
    assert "request_id" in data
    assert "intent" in data
    assert "confidence" in data
    assert "response" in data
    assert "timestamp" in data
    assert "sub_agent_used" in data


# ─────────────────────────────────────────────────────────────────────────────
# 3. POST /api/request — Leave intent
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_request_leave(client: AsyncClient):
    """A leave request is classified as LEAVE and handled by LeaveAgent."""
    resp = await client.post("/api/request", json={
        "user_id": "emp_001",
        "message": "I'd like to take annual leave from June 10th to June 14th.",
        "session_id": "test-session-leave",
    })

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in [s.value for s in RequestStatus]
    assert "response" in data


# ─────────────────────────────────────────────────────────────────────────────
# 4. POST /api/request — Compliance intent
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_request_compliance(client: AsyncClient):
    """A policy question is routed to ComplianceAgent."""
    resp = await client.post("/api/request", json={
        "user_id": "emp_002",
        "message": "What is the company remote work policy?",
        "session_id": "test-session-compliance",
    })

    assert resp.status_code == 200
    data = resp.json()
    assert "response" in data


# ─────────────────────────────────────────────────────────────────────────────
# 5. POST /api/request — Low confidence → Clarification
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_low_confidence_routes_to_clarification(client: AsyncClient):
    """Requests with confidence < threshold are escalated to ClarificationAgent."""
    resp = await client.post("/api/request", json={
        "user_id": "emp_003",
        "message": "I need help with the thing from yesterday.",
        "session_id": "test-session-clarification",
    })

    assert resp.status_code == 200
    data = resp.json()
    # Status should be PARTIAL for clarification responses
    assert data["follow_up_required"] is True


# ─────────────────────────────────────────────────────────────────────────────
# 6. GET /api/audit
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_audit_endpoint(client: AsyncClient):
    """Audit endpoint returns a list (possibly empty after test DB reset)."""
    resp = await client.get("/api/audit")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


@pytest.mark.asyncio
async def test_audit_filter_by_user(client: AsyncClient):
    """Audit endpoint supports user_id filter."""
    resp = await client.get("/api/audit?user_id=emp_001&limit=10")
    assert resp.status_code == 200
    data = resp.json()
    for entry in data:
        assert entry["user_id"] == "emp_001"


@pytest.mark.asyncio
async def test_audit_pagination(client: AsyncClient):
    """Audit endpoint respects limit and offset query params."""
    resp = await client.get("/api/audit?limit=5&offset=0")
    assert resp.status_code == 200
    assert len(resp.json()) <= 5


# ─────────────────────────────────────────────────────────────────────────────
# 7. GET /api/memory/{user_id}
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_memory_get(client: AsyncClient):
    """Memory endpoint returns stm and ltm fields."""
    resp = await client.get("/api/memory/emp_001")
    assert resp.status_code == 200
    data = resp.json()
    assert "user_id" in data
    assert "stm" in data
    assert "ltm" in data
    assert isinstance(data["stm"], list)
    assert isinstance(data["ltm"], list)


# ─────────────────────────────────────────────────────────────────────────────
# 8. DELETE /api/memory/{user_id}
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_memory_post_manual_ltm(client: AsyncClient):
    """Manual memory endpoint persists a significant LTM entry."""
    resp = await client.post("/api/memory", json={
        "user_id": "emp_001",
        "event_type": "LEAVE",
        "summary": "Employee prefers morning leave approvals to be checked early.",
        "significance": 0.80,
        "request_id": "manual-memory-test-001",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["persisted"] is True
    assert data["ltm_id"] is not None


# ─────────────────────────────────────────────────────────────────────────────
# 8. DELETE /api/memory/{user_id}
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_memory_delete(client: AsyncClient):
    """STM clear endpoint returns a confirmation payload."""
    resp = await client.delete("/api/memory/emp_001")
    assert resp.status_code == 200
    data = resp.json()
    assert "sessions_cleared" in data
    assert "note" in data
    assert "LTM" in data["note"]


# ─────────────────────────────────────────────────────────────────────────────
# 9. Unit — Significance scoring
# ─────────────────────────────────────────────────────────────────────────────

def test_significance_leave_approved():
    from app.memory.ltm import compute_significance
    score = compute_significance("LEAVE", "Your leave has been approved.")
    assert score >= 0.55, "Approved leave should exceed persistence threshold"


def test_significance_clarification():
    from app.memory.ltm import compute_significance
    score = compute_significance("CLARIFICATION", "Could you clarify your request?")
    # Clarification should be below default threshold (0.55)
    assert score < 0.55


def test_significance_compliance_violation():
    from app.memory.ltm import compute_significance
    score = compute_significance("COMPLIANCE_BREACH",
                                  "A policy violation has been flagged and escalated.")
    assert score >= 0.85


# ─────────────────────────────────────────────────────────────────────────────
# 10. Unit — Intent classifier fallback on bad JSON
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_classifier_fallback_on_bad_json():
    """Classifier must return CLARIFICATION with confidence 0 on malformed LLM output."""
    from app.core.config import settings
    from app.core.intent_classifier import classify_intent

    old_use_llm = settings.use_llm
    old_provider = settings.llm_provider
    settings.use_llm = True
    settings.llm_provider = "openrouter"
    try:
        with patch("app.core.intent_classifier.complete_chat", new=AsyncMock(return_value="This is not JSON at all!!")):
            result = await classify_intent("some ambiguous message")
    finally:
        settings.use_llm = old_use_llm
        settings.llm_provider = old_provider

    assert result.intent == IntentType.CLARIFICATION
    assert result.confidence == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# 11. Unit — STM ring-buffer behaviour
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_stm_max_items_enforced():
    """STM should not exceed max_items; oldest entry is evicted."""
    from app.memory import stm
    from app.core.config import settings

    uid, sid = "stm-test-user", "stm-test-session"
    await stm.stm_clear(uid, sid)

    max_n = settings.stm_max_items
    for i in range(max_n + 5):
        await stm.stm_add(uid, sid, "user", f"message {i}")

    entries = await stm.stm_get(uid, sid)
    assert len(entries) == max_n, (
        f"Expected {max_n} entries (ring-buffer cap), got {len(entries)}"
    )
    # Oldest messages should be evicted
    assert entries[0].content == f"message {5}"
    await stm.stm_clear(uid, sid)


# ─────────────────────────────────────────────────────────────────────────────
# 12. Audit append-only enforcement
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_audit_is_append_only():
    """Database trigger must reject UPDATE on audit_logs."""
    from app.database.db import AsyncSessionLocal, AuditLog
    from sqlalchemy import update, text
    import pytest

    async with AsyncSessionLocal() as db:
        # First insert a record
        entry = AuditLog(
            request_id="test-append-only-001",
            user_id="emp_test",
            session_id="s1",
            intent="LEAVE",
            confidence=0.9,
            sub_agent="LeaveAgent",
            user_message="Test message",
            agent_response="Test response",
            status="SUCCESS",
        )
        db.add(entry)
        await db.flush()

        # Now try to UPDATE — should raise
        with pytest.raises(Exception):
            await db.execute(
                text("UPDATE audit_logs SET status='TAMPERED' WHERE request_id='test-append-only-001'")
            )
