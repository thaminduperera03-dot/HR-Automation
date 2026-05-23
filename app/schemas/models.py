from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ─────────────────────────────────────────────────────────────────────────────
# Enumerations
# ─────────────────────────────────────────────────────────────────────────────

class IntentType(str, Enum):
    SCHEDULING   = "SCHEDULING"
    LEAVE        = "LEAVE"
    COMPLIANCE   = "COMPLIANCE"
    CLARIFICATION = "CLARIFICATION"
    UNKNOWN      = "UNKNOWN"


class RequestStatus(str, Enum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"      # response produced but with low confidence
    FAILED  = "FAILED"
    PENDING = "PENDING"


# ─────────────────────────────────────────────────────────────────────────────
# Request / Response schemas
# ─────────────────────────────────────────────────────────────────────────────

class HRRequest(BaseModel):
    """Payload that a client sends to POST /api/request."""
    user_id: str = Field(..., min_length=1, max_length=64,
                         description="Unique identifier for the requesting employee.")
    message: str = Field(..., min_length=1, max_length=2000,
                         description="Natural-language HR request.")
    session_id: Optional[str] = Field(
        None, description="Optional session id to group STM turns."
    )
    metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Arbitrary key-value pairs forwarded to agents."
    )


class IntentClassification(BaseModel):
    """Result of the intent-classification step."""
    intent: IntentType
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str


class AgentResponse(BaseModel):
    """Structured output returned by a sub-agent."""
    sub_agent: str
    response_text: str
    data: dict[str, Any] = Field(default_factory=dict)
    follow_up_required: bool = False


class HRResponse(BaseModel):
    """Top-level response returned to the client from POST /api/request."""
    request_id: str
    user_id: str
    status: RequestStatus
    intent: IntentType
    confidence: float
    sub_agent_used: str
    response: str
    follow_up_required: bool = False
    timestamp: datetime
    session_id: Optional[str] = None


# ─────────────────────────────────────────────────────────────────────────────
# Audit schemas
# ─────────────────────────────────────────────────────────────────────────────

class AuditEntry(BaseModel):
    """Read-only view of an audit log row."""
    id: int
    request_id: str
    user_id: str
    session_id: Optional[str]
    timestamp: datetime
    intent: str
    confidence: float
    sub_agent: str
    user_message: str
    agent_response: str
    status: str
    error_detail: Optional[str] = None

    model_config = {"from_attributes": True}


class AuditQueryParams(BaseModel):
    """Filters accepted by GET /api/audit."""
    user_id: Optional[str] = None
    intent: Optional[str] = None
    status: Optional[str] = None
    limit: int = Field(50, ge=1, le=500)
    offset: int = Field(0, ge=0)


# ─────────────────────────────────────────────────────────────────────────────
# Memory schemas
# ─────────────────────────────────────────────────────────────────────────────

class STMEntry(BaseModel):
    role: str            # "user" | "agent"
    content: str
    timestamp: datetime


class LTMEntry(BaseModel):
    id: int
    user_id: str
    event_type: str
    summary: str
    significance: float
    created_at: datetime

    model_config = {"from_attributes": True}


class MemorySnapshot(BaseModel):
    """Response for GET /api/memory/{user_id}."""
    user_id: str
    stm: list[STMEntry]
    ltm: list[LTMEntry]


class ManualMemoryRequest(BaseModel):
    """Payload for POST /api/memory to manually add an LTM entry."""
    user_id: str = Field(..., min_length=1, max_length=64)
    event_type: str = Field(..., min_length=1, max_length=32)
    summary: str = Field(..., min_length=1, max_length=1000)
    significance: float = Field(..., ge=0.0, le=1.0)
    request_id: Optional[str] = None


class ManualMemoryResponse(BaseModel):
    """Response for POST /api/memory."""
    user_id: str
    persisted: bool
    ltm_id: Optional[int] = None
    message: str


# ─────────────────────────────────────────────────────────────────────────────
# Health schema
# ─────────────────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
    llm_configured: bool
    timestamp: datetime
