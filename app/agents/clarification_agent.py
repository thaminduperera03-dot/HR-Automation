from __future__ import annotations

import logging

from app.core.config import settings
from app.core.llm_client import complete_chat
from app.schemas.models import AgentResponse

logger = logging.getLogger(__name__)
_SYSTEM_PROMPT = """You are the Clarification Agent for an HR automation platform.

Your role is to handle requests that are unclear or ambiguous.

Guidelines:
- Ask ONE focused clarifying question — never a list of questions
- Be warm and non-judgmental
- Briefly mention the HR services available: scheduling, leave management, compliance and policy
- Keep the response to 2–3 sentences
- Do NOT make up answers or guess at intent
"""


def _mock_response(user_id: str, reason: str) -> AgentResponse:
    """Return a deterministic clarification response for local/mock execution."""
    return AgentResponse(
        sub_agent="ClarificationAgent",
        response_text=(
            "I’m not fully sure which HR service you need. Are you asking about "
            "scheduling, leave management, or a company policy/compliance question?"
        ),
        data={"user_id": user_id, "trigger_reason": reason, "mode": "mock"},
        follow_up_required=True,
    )


async def run(
    user_id: str,
    user_message: str,
    memory_context: str,
    reason: str = "unclear request",
) -> AgentResponse:
    """Execute the clarification agent."""
    if not settings.use_llm:
        logger.info("ClarificationAgent mock fallback for user=%s reason=%s", user_id, reason)
        return _mock_response(user_id, reason)

    user_prompt = f"""Employee ID: {user_id}

{memory_context}

The employee said: "{user_message}"

Please ask a single clarifying question to determine what HR service they need."""

    try:
        text = await complete_chat(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            max_tokens=256,
            temperature=0.2,
        )
        logger.info("ClarificationAgent triggered for user=%s reason=%s", user_id, reason)
        return AgentResponse(
            sub_agent="ClarificationAgent",
            response_text=text,
            data={"user_id": user_id, "trigger_reason": reason, "mode": "llm"},
            follow_up_required=True,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("ClarificationAgent LLM unavailable, using mock fallback: %s", exc)
        return _mock_response(user_id, reason)
