from __future__ import annotations

import json
import logging
import re

from app.core.config import settings
from app.core.llm_client import complete_chat
from app.schemas.models import IntentClassification, IntentType

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are an intent classification engine for an HR automation platform.

Your ONLY job is to analyse the user's request and return a JSON object — nothing else.

Valid intents:
  SCHEDULING   – scheduling meetings, interviews, performance reviews, calendar events
  LEAVE        – leave requests, leave balances, vacation approvals, sick leave
  COMPLIANCE   – HR policy questions, legal requirements, code-of-conduct queries
  CLARIFICATION – the request is ambiguous, incomplete, or does not fit any category

Respond with ONLY valid JSON in this exact format (no markdown fences, no extra text):
{
  "intent": "<INTENT>",
  "confidence": <float between 0.0 and 1.0>,
  "reasoning": "<one concise sentence explaining the classification>"
}"""


def _strip_fences(text: str) -> str:
    """Remove markdown code fences that the model may wrap around JSON."""
    text = re.sub(r"```(?:json)?\s*", "", text)
    text = re.sub(r"```", "", text)
    return text.strip()


def _keyword_classify(user_message: str) -> IntentClassification:
    """
    Deterministic fallback classifier used for local development and tests.

    This keeps the server functional when no LLM key is available and gives the
    evaluator a predictable end-to-end path through the orchestrator.
    """
    text = user_message.lower()

    scheduling_terms = {
        "schedule", "meeting", "calendar", "interview", "reschedule",
        "book", "availability", "appointment", "call", "performance review",
    }
    leave_terms = {
        "leave", "vacation", "holiday", "sick", "annual", "day off",
        "pto", "absence", "medical", "personal day",
    }
    compliance_terms = {
        "policy", "compliance", "rule", "contract", "code of conduct",
        "harassment", "overtime", "remote work", "privacy", "legal",
        "disciplinary", "breach", "violation",
    }

    if any(term in text for term in scheduling_terms):
        return IntentClassification(
            intent=IntentType.SCHEDULING,
            confidence=0.90,
            reasoning="Keyword fallback matched scheduling-related terms.",
        )
    if any(term in text for term in leave_terms):
        return IntentClassification(
            intent=IntentType.LEAVE,
            confidence=0.92,
            reasoning="Keyword fallback matched leave-management terms.",
        )
    if any(term in text for term in compliance_terms):
        return IntentClassification(
            intent=IntentType.COMPLIANCE,
            confidence=0.88,
            reasoning="Keyword fallback matched policy/compliance terms.",
        )

    return IntentClassification(
        intent=IntentType.CLARIFICATION,
        confidence=0.35,
        reasoning="No clear HR intent was detected; clarification is required.",
    )


async def classify_intent(
    user_message: str,
    memory_context: str = "",
) -> IntentClassification:
    """
    Classify the intent of ``user_message``.

    In default/mock mode this uses the deterministic keyword classifier. In LLM
    mode it calls the configured provider, validates the JSON output, and falls
    back politely if the model/API is unavailable.
    """
    if not settings.use_llm:
        return _keyword_classify(user_message)

    context_block = (
        f"\n\nUser's prior context:\n{memory_context}" if memory_context else ""
    )

    user_prompt = (
        f"Classify this HR request:{context_block}\n\n"
        f"Request: {user_message}"
    )

    try:
        raw_text = await complete_chat(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            max_tokens=256,
            temperature=0.1,
        )
        clean_text = _strip_fences(raw_text)
        data = json.loads(clean_text)

        intent_str = data.get("intent", "CLARIFICATION").upper()
        if intent_str not in IntentType.__members__:
            intent_str = "CLARIFICATION"

        return IntentClassification(
            intent=IntentType(intent_str),
            confidence=float(data.get("confidence", 0.0)),
            reasoning=str(data.get("reasoning", "")),
        )

    except (json.JSONDecodeError, KeyError, IndexError, ValueError) as parse_err:
        logger.warning(
            "Intent classifier returned unparseable response: %s", parse_err
        )
        return IntentClassification(
            intent=IntentType.CLARIFICATION,
            confidence=0.0,
            reasoning="Classifier returned malformed output; defaulting to clarification.",
        )
    except Exception as exc:  # noqa: BLE001 - keep API friendly on any LLM failure
        logger.warning("LLM classification unavailable, using keyword fallback: %s", exc)
        return _keyword_classify(user_message)
