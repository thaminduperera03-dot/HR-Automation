from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.database.db import LTMMemory
from app.schemas.models import LTMEntry


# ─────────────────────────────────────────────────────────────────────────────
# Significance scoring
# ─────────────────────────────────────────────────────────────────────────────

_BASE_SCORES: dict[str, float] = {
    "LEAVE_APPROVED":    0.90,
    "LEAVE_REJECTED":    0.90,
    "COMPLIANCE_BREACH": 0.85,
    "SCHEDULING_CONFLICT": 0.75,
    "LEAVE_SUBMITTED":   0.65,
    "SCHEDULING":        0.60,
    "COMPLIANCE":        0.50,
    "LEAVE":             0.55,
    "CLARIFICATION":     0.30,
    "UNKNOWN":           0.20,
}


def compute_significance(event_type: str, response_text: str) -> float:
    """
    Compute a significance score for a completed agent interaction.

    The function starts from a base score keyed by event_type, then applies
    small modifiers:

    +0.10  if the response text contains outcome keywords
           ('approved', 'rejected', 'violation', 'conflict', 'terminated')
    -0.10  if the response text is flagged as a mere acknowledgement
           ('noted', 'understood', 'sure', 'okay') with no action taken
    Clamped to [0.0, 1.0].
    """
    base = _BASE_SCORES.get(event_type.upper(), 0.20)

    text_lower = response_text.lower()
    outcome_keywords = {"approved", "rejected", "violation", "conflict",
                        "terminated", "escalated", "flagged", "denied"}
    trivial_keywords = {"noted", "understood", "sure", "okay", "alright",
                        "will do", "got it"}

    if any(kw in text_lower for kw in outcome_keywords):
        base = min(1.0, base + 0.10)
    elif all(kw in text_lower for kw in trivial_keywords):
        base = max(0.0, base - 0.10)

    return round(base, 4)


# ─────────────────────────────────────────────────────────────────────────────
# CRUD helpers
# ─────────────────────────────────────────────────────────────────────────────

async def ltm_add(
    db: AsyncSession,
    user_id: str,
    event_type: str,
    summary: str,
    significance: float,
    request_id: str | None = None,
) -> LTMMemory | None:
    """
    Persist an LTM entry if significance meets the configured threshold.

    Returns the created ORM object, or None if below threshold.
    """
    if significance < settings.ltm_significance_threshold:
        return None

    entry = LTMMemory(
        user_id=user_id,
        event_type=event_type.upper(),
        summary=summary,
        significance=significance,
        created_at=datetime.now(timezone.utc),
        request_id=request_id,
    )
    db.add(entry)
    await db.flush()          # get the PK without committing yet
    return entry


async def ltm_get(
    db: AsyncSession,
    user_id: str,
    limit: int = 5,
) -> list[LTMEntry]:
    """
    Retrieve the most significant LTM entries for a user.

    Ordered by significance DESC so the most important context surfaces first
    when injected into prompts.
    """
    stmt = (
        select(LTMMemory)
        .where(LTMMemory.user_id == user_id)
        .order_by(LTMMemory.significance.desc(), LTMMemory.created_at.desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [LTMEntry.model_validate(r) for r in rows]


async def ltm_to_context_string(
    db: AsyncSession,
    user_id: str,
    limit: int = 5,
) -> str:
    """
    Format LTM entries as a compact prompt-ready context block.

    Example output::

        [Long-Term Memory — top 2 significant event(s)]
        [LEAVE_APPROVED | sig=0.95] Employee's annual leave for Jan 15-20 was approved.
        [SCHEDULING | sig=0.60] Booked performance review with manager on Feb 3.
    """
    entries = await ltm_get(db, user_id, limit=limit)
    if not entries:
        return ""
    lines = [f"[Long-Term Memory — top {len(entries)} significant event(s)]"]
    for e in entries:
        lines.append(
            f"[{e.event_type} | sig={e.significance:.2f}] {e.summary}"
        )
    return "\n".join(lines)
