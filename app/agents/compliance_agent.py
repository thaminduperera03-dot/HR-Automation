from __future__ import annotations

import logging

from app.core.config import settings
from app.core.llm_client import complete_chat
from app.core.mock_data import POLICIES, search_policy
from app.schemas.models import AgentResponse

logger = logging.getLogger(__name__)
_SYSTEM_PROMPT = """You are the Compliance Agent for an HR automation platform.

Your responsibilities:
- Answer HR policy and compliance questions clearly and accurately
- Reference specific policy sections where relevant
- Flag potential policy violations and recommend escalation
- Remind employees that complex or legal questions should be escalated to HR or Legal

Important constraints:
- Do NOT give personal legal advice
- Always cite which policy you are referring to
- If a potential violation is detected, say so clearly and recommend escalation
- Keep responses factual, professional, and 3–6 sentences
"""


def _mock_response(user_id: str, matched_policy: str | None) -> AgentResponse:
    """Return a deterministic compliance response for local/mock execution."""
    if matched_policy:
        response_text = (
            "Based on the mock HR policy data, the relevant policy says: "
            f"{matched_policy} For complex or legally sensitive cases, please escalate to HR or Legal."
        )
    else:
        available = ", ".join(POLICIES.keys())
        response_text = (
            "I can help with compliance or HR policy questions. Please specify the policy area, "
            f"such as {available}. For urgent issues, contact HR directly."
        )
    return AgentResponse(
        sub_agent="ComplianceAgent",
        response_text=response_text,
        data={"user_id": user_id, "policy_matched": matched_policy is not None, "mode": "mock"},
        follow_up_required=matched_policy is None,
    )


async def run(
    user_id: str,
    user_message: str,
    memory_context: str,
) -> AgentResponse:
    """Execute the compliance agent for a given request."""
    matched_policy = search_policy(user_message)

    if not settings.use_llm:
        return _mock_response(user_id, matched_policy)

    if matched_policy:
        policy_block = f"Relevant policy:\n{matched_policy}"
    else:
        policy_block = "All HR Policies:\n" + "\n\n".join(
            f"[{k.upper()}] {v}" for k, v in POLICIES.items()
        )

    user_prompt = f"""Employee ID: {user_id}

{policy_block}

{memory_context}

Employee's question: {user_message}

Please provide a compliance-aware response."""

    try:
        text = await complete_chat(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            max_tokens=512,
            temperature=0.2,
        )
        text_lower = text.lower()
        violation_detected = any(
            kw in text_lower
            for kw in ("violation", "breach", "escalate", "disciplinary", "flagged")
        )
        return AgentResponse(
            sub_agent="ComplianceAgent",
            response_text=text,
            data={
                "user_id": user_id,
                "policy_matched": matched_policy is not None,
                "violation_detected": violation_detected,
                "mode": "llm",
            },
            follow_up_required=violation_detected,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("ComplianceAgent LLM unavailable, using mock fallback: %s", exc)
        return _mock_response(user_id, matched_policy)
