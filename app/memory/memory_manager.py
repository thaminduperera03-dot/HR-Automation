from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.memory import stm, ltm
from app.schemas.models import MemorySnapshot, STMEntry, LTMEntry


async def get_full_context(
    db: AsyncSession,
    user_id: str,
    session_id: str,
) -> str:
    """
    Build a combined STM + LTM context string to inject into agent prompts.

    LTM is placed first (persistent background knowledge), then STM
    (immediate conversation history), mirroring how humans recall context.
    """
    ltm_ctx = await ltm.ltm_to_context_string(db, user_id, limit=5)
    stm_ctx = await stm.stm_to_context_string(user_id, session_id)

    parts = [p for p in [ltm_ctx, stm_ctx] if p]
    if not parts:
        return "No prior context available for this user."
    return "\n\n".join(parts)


async def record_interaction(
    db: AsyncSession,
    user_id: str,
    session_id: str,
    user_message: str,
    agent_response: str,
    intent: str,
    request_id: str,
) -> None:
    """
    Persist a completed interaction turn to both STM and (conditionally) LTM.

    Steps:
    1. Append user turn and agent turn to STM.
    2. Compute significance score.
    3. Build a one-sentence LTM summary.
    4. Persist to LTM if significance ≥ threshold.
    """
    # 1 — STM
    await stm.stm_add(user_id, session_id, "user",  user_message)
    await stm.stm_add(user_id, session_id, "agent", agent_response)

    # 2 — Significance
    significance = ltm.compute_significance(intent, agent_response)

    # 3 — Summary  (keep it short; LTM is for recall, not verbatim replay)
    summary = _build_summary(user_message, agent_response, intent)

    # 4 — LTM (no-op if below threshold)
    await ltm.ltm_add(
        db=db,
        user_id=user_id,
        event_type=intent,
        summary=summary,
        significance=significance,
        request_id=request_id,
    )


async def get_memory_snapshot(
    db: AsyncSession,
    user_id: str,
    session_id: str,
) -> MemorySnapshot:
    """Return a structured snapshot used by GET /api/memory/{user_id}."""
    stm_entries: list[STMEntry] = await stm.stm_get(user_id, session_id)
    ltm_entries: list[LTMEntry] = await ltm.ltm_get(db, user_id, limit=20)
    return MemorySnapshot(user_id=user_id, stm=stm_entries, ltm=ltm_entries)


async def clear_user_stm(user_id: str, session_id: str | None = None) -> int:
    """Delegate STM clearing; returns number of sessions cleared."""
    return await stm.stm_clear(user_id, session_id)


# ─────────────────────────────────────────────────────────────────────────────
# Internal helpers
# ─────────────────────────────────────────────────────────────────────────────

def _build_summary(user_msg: str, agent_resp: str, intent: str) -> str:
    """
    Produce a compact one-line summary suitable for LTM storage.
    Truncates aggressively to keep the DB lean.
    """
    user_snippet  = user_msg[:120].replace("\n", " ")
    agent_snippet = agent_resp[:120].replace("\n", " ")
    return f"[{intent}] User: '{user_snippet}' → Agent: '{agent_snippet}'"
