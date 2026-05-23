from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from app.agents import (
    clarification_agent,
    compliance_agent,
    leave_agent,
    scheduling_agent,
)
from app.core.audit import write_audit
from app.core.config import settings
from app.core.intent_classifier import classify_intent
from app.database.db import AsyncSessionLocal
from app.memory import memory_manager
from app.schemas.models import (
    AgentResponse,
    HRResponse,
    IntentClassification,
    IntentType,
    RequestStatus,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Graph State
# ─────────────────────────────────────────────────────────────────────────────

class OrchestratorState(TypedDict):
    # ── Input ──────────────────────────────────────────────────────────────
    request_id:    str
    user_id:       str
    session_id:    str
    user_message:  str

    # ── Populated during graph execution ───────────────────────────────────
    memory_context:   str
    classification:   Optional[IntentClassification]
    agent_response:   Optional[AgentResponse]
    status:           str
    error_detail:     Optional[str]
    retry_count:      int


# ─────────────────────────────────────────────────────────────────────────────
# Node implementations
# ─────────────────────────────────────────────────────────────────────────────

async def node_retrieve_memory(state: OrchestratorState) -> dict:
    """Load STM + LTM context for this user/session."""
    async with AsyncSessionLocal() as db:
        ctx = await memory_manager.get_full_context(
            db=db,
            user_id=state["user_id"],
            session_id=state["session_id"],
        )
    return {"memory_context": ctx}


async def node_classify_intent(state: OrchestratorState) -> dict:
    """Run intent classification and attach result to state."""
    classification = await classify_intent(
        user_message=state["user_message"],
        memory_context=state["memory_context"],
    )
    logger.info(
        "Classified | request_id=%s intent=%s confidence=%.2f",
        state["request_id"], classification.intent, classification.confidence,
    )
    return {"classification": classification}


async def _run_agent_with_retry(
    agent_fn,
    user_id: str,
    user_message: str,
    memory_context: str,
    request_id: str,
) -> AgentResponse:
    """
    Wrap an agent call with timeout + exponential-backoff retry logic.

    Falls back to the clarification agent after MAX_RETRIES failures.
    """
    last_exc: Exception | None = None
    for attempt in range(1, settings.max_retries + 1):
        try:
            response = await asyncio.wait_for(
                agent_fn(
                    user_id=user_id,
                    user_message=user_message,
                    memory_context=memory_context,
                ),
                timeout=settings.agent_timeout_seconds,
            )
            return response
        except asyncio.TimeoutError as exc:
            last_exc = exc
            logger.warning(
                "Agent %s timed out (attempt %d/%d) for request_id=%s",
                agent_fn.__module__, attempt, settings.max_retries, request_id,
            )
        except Exception as exc:           # noqa: BLE001
            last_exc = exc
            logger.warning(
                "Agent %s raised %s (attempt %d/%d) for request_id=%s",
                agent_fn.__module__, exc, attempt, settings.max_retries, request_id,
            )
        await asyncio.sleep(2 ** (attempt - 1))   # back-off: 1s, 2s, 4s

    # All retries exhausted — fall back to clarification
    logger.error(
        "All %d retries exhausted for request_id=%s; falling back to clarification.",
        settings.max_retries, request_id,
    )
    return await clarification_agent.run(
        user_id=user_id,
        user_message=user_message,
        memory_context=memory_context,
        reason=f"Agent failed after {settings.max_retries} retries: {last_exc}",
    )


async def node_run_scheduling(state: OrchestratorState) -> dict:
    resp = await _run_agent_with_retry(
        scheduling_agent.run,
        state["user_id"], state["user_message"],
        state["memory_context"], state["request_id"],
    )
    return {"agent_response": resp, "status": RequestStatus.SUCCESS}


async def node_run_leave(state: OrchestratorState) -> dict:
    resp = await _run_agent_with_retry(
        leave_agent.run,
        state["user_id"], state["user_message"],
        state["memory_context"], state["request_id"],
    )
    return {"agent_response": resp, "status": RequestStatus.SUCCESS}


async def node_run_compliance(state: OrchestratorState) -> dict:
    resp = await _run_agent_with_retry(
        compliance_agent.run,
        state["user_id"], state["user_message"],
        state["memory_context"], state["request_id"],
    )
    return {"agent_response": resp, "status": RequestStatus.SUCCESS}


async def node_run_clarification(state: OrchestratorState) -> dict:
    classification = state.get("classification")
    reason = "low confidence" if (
        classification and
        classification.confidence < settings.low_confidence_threshold
    ) else "ambiguous intent"

    resp = await _run_agent_with_retry(
        lambda **kw: clarification_agent.run(**kw, reason=reason),
        state["user_id"], state["user_message"],
        state["memory_context"], state["request_id"],
    )
    # Clarification responses are PARTIAL status — something was returned
    # but we don't have a definitive answer yet.
    return {"agent_response": resp, "status": RequestStatus.PARTIAL}


async def node_update_memory(state: OrchestratorState) -> dict:
    """Persist the completed interaction turn to STM and (maybe) LTM."""
    agent_resp: AgentResponse | None = state.get("agent_response")
    classification: IntentClassification | None = state.get("classification")
    if not agent_resp or not classification:
        return {"retry_count": state.get("retry_count", 0)}

    async with AsyncSessionLocal() as db:
        await memory_manager.record_interaction(
            db=db,
            user_id=state["user_id"],
            session_id=state["session_id"],
            user_message=state["user_message"],
            agent_response=agent_resp.response_text,
            intent=classification.intent.value,
            request_id=state["request_id"],
        )
        await db.commit()
    return {"retry_count": state.get("retry_count", 0)}


async def node_write_audit(state: OrchestratorState) -> dict:
    """Write an immutable audit record for this request."""
    classification: IntentClassification | None = state.get("classification")
    agent_resp: AgentResponse | None = state.get("agent_response")

    intent     = classification.intent.value if classification else "UNKNOWN"
    confidence = classification.confidence   if classification else 0.0
    sub_agent  = agent_resp.sub_agent        if agent_resp     else "None"
    response   = agent_resp.response_text    if agent_resp     else ""
    status     = state.get("status", RequestStatus.FAILED)

    async with AsyncSessionLocal() as db:
        await write_audit(
            db=db,
            request_id=state["request_id"],
            user_id=state["user_id"],
            session_id=state["session_id"],
            intent=intent,
            confidence=confidence,
            sub_agent=sub_agent,
            user_message=state["user_message"],
            agent_response=response,
            status=str(status),
            error_detail=state.get("error_detail"),
        )
        await db.commit()
    return {"retry_count": state.get("retry_count", 0)}


# ─────────────────────────────────────────────────────────────────────────────
# Routing logic
# ─────────────────────────────────────────────────────────────────────────────

def route_intent(state: OrchestratorState) -> str:
    """
    Conditional edge: decide which agent node to execute next.

    Routes to clarification when:
      • No classification available
      • Confidence below threshold
      • Intent is explicitly CLARIFICATION or UNKNOWN
    """
    classification: IntentClassification | None = state.get("classification")

    if classification is None:
        return "run_clarification"

    if classification.confidence < settings.low_confidence_threshold:
        logger.info(
            "Low confidence (%.2f) for request_id=%s — routing to clarification",
            classification.confidence, state["request_id"],
        )
        return "run_clarification"

    intent_map = {
        IntentType.SCHEDULING:    "run_scheduling",
        IntentType.LEAVE:         "run_leave",
        IntentType.COMPLIANCE:    "run_compliance",
        IntentType.CLARIFICATION: "run_clarification",
        IntentType.UNKNOWN:       "run_clarification",
    }
    return intent_map.get(classification.intent, "run_clarification")


# ─────────────────────────────────────────────────────────────────────────────
# Graph construction
# ─────────────────────────────────────────────────────────────────────────────

def _build_graph() -> StateGraph:
    g = StateGraph(OrchestratorState)

    # Register nodes
    g.add_node("retrieve_memory",    node_retrieve_memory)
    g.add_node("classify_intent",    node_classify_intent)
    g.add_node("run_scheduling",     node_run_scheduling)
    g.add_node("run_leave",          node_run_leave)
    g.add_node("run_compliance",     node_run_compliance)
    g.add_node("run_clarification",  node_run_clarification)
    g.add_node("update_memory",      node_update_memory)
    g.add_node("write_audit",        node_write_audit)

    # Linear edges
    g.add_edge(START,               "retrieve_memory")
    g.add_edge("retrieve_memory",   "classify_intent")

    # Conditional routing after classification
    g.add_conditional_edges(
        "classify_intent",
        route_intent,
        {
            "run_scheduling":    "run_scheduling",
            "run_leave":         "run_leave",
            "run_compliance":    "run_compliance",
            "run_clarification": "run_clarification",
        },
    )

    # All agent nodes converge to memory update then audit
    for agent_node in (
        "run_scheduling", "run_leave", "run_compliance", "run_clarification"
    ):
        g.add_edge(agent_node, "update_memory")

    g.add_edge("update_memory", "write_audit")
    g.add_edge("write_audit",   END)

    return g


# Compile once at import time — the compiled graph is a singleton
_graph = _build_graph().compile()


# ─────────────────────────────────────────────────────────────────────────────
# Public entry-point
# ─────────────────────────────────────────────────────────────────────────────

async def process_request(
    user_id: str,
    user_message: str,
    session_id: Optional[str] = None,
    metadata: dict | None = None,
) -> HRResponse:
    """
    Execute the full orchestration pipeline for one HR request.

    This is the only public function called by the API layer.
    All state management, routing, memory, and audit happen inside the graph.
    """
    request_id  = str(uuid.uuid4())
    session_id  = session_id or f"session-{user_id}"
    now         = datetime.now(timezone.utc)

    initial_state: OrchestratorState = {
        "request_id":    request_id,
        "user_id":       user_id,
        "session_id":    session_id,
        "user_message":  user_message,
        "memory_context":   "",
        "classification":   None,
        "agent_response":   None,
        "status":           RequestStatus.PENDING,
        "error_detail":     None,
        "retry_count":      0,
    }

    try:
        final_state: OrchestratorState = await _graph.ainvoke(initial_state)
    except Exception as exc:           # noqa: BLE001
        # Unrecoverable graph-level failure — surface a clean error response.
        logger.exception("Graph execution failed for request_id=%s", request_id)
        return HRResponse(
            request_id=request_id,
            user_id=user_id,
            status=RequestStatus.FAILED,
            intent=IntentType.UNKNOWN,
            confidence=0.0,
            sub_agent_used="None",
            response=(
                "Sorry, something went wrong while processing your request. "
                "Please try again or contact your HR team directly."
            ),
            follow_up_required=True,
            timestamp=now,
            session_id=session_id,
        )

    classification: IntentClassification | None = final_state.get("classification")
    agent_resp:     AgentResponse         | None = final_state.get("agent_response")

    return HRResponse(
        request_id=request_id,
        user_id=user_id,
        status=RequestStatus(final_state.get("status", RequestStatus.FAILED)),
        intent=classification.intent if classification else IntentType.UNKNOWN,
        confidence=classification.confidence if classification else 0.0,
        sub_agent_used=agent_resp.sub_agent if agent_resp else "None",
        response=agent_resp.response_text if agent_resp else "No response generated.",
        follow_up_required=agent_resp.follow_up_required if agent_resp else False,
        timestamp=now,
        session_id=session_id,
    )
