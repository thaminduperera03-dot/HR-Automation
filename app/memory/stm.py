from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime, timezone
from typing import Optional

from app.core.config import settings
from app.schemas.models import STMEntry


# Global registry:  (user_id, session_id) → deque[STMEntry]
_store: dict[tuple[str, str], deque[STMEntry]] = {}
_locks: dict[tuple[str, str], asyncio.Lock] = {}


def _key(user_id: str, session_id: str) -> tuple[str, str]:
    return (user_id, session_id)


def _get_lock(key: tuple[str, str]) -> asyncio.Lock:
    if key not in _locks:
        _locks[key] = asyncio.Lock()
    return _locks[key]


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

async def stm_add(
    user_id: str,
    session_id: str,
    role: str,
    content: str,
) -> None:
    """Append a new turn to the STM buffer for this session."""
    key = _key(user_id, session_id)
    async with _get_lock(key):
        if key not in _store:
            _store[key] = deque(maxlen=settings.stm_max_items)
        entry = STMEntry(
            role=role,
            content=content,
            timestamp=datetime.now(timezone.utc),
        )
        _store[key].append(entry)


async def stm_get(
    user_id: str,
    session_id: str,
) -> list[STMEntry]:
    """Return all turns currently in the STM buffer (oldest first)."""
    key = _key(user_id, session_id)
    async with _get_lock(key):
        return list(_store.get(key, deque()))


async def stm_clear(user_id: str, session_id: Optional[str] = None) -> int:
    """
    Clear STM entries.

    * If ``session_id`` is provided → clears only that session.
    * If ``session_id`` is None → clears ALL sessions for the user.

    Returns the number of sessions cleared.
    """
    cleared = 0
    if session_id is not None:
        key = _key(user_id, session_id)
        async with _get_lock(key):
            if key in _store:
                _store.pop(key)
                cleared = 1
    else:
        # Collect keys belonging to this user
        user_keys = [k for k in list(_store.keys()) if k[0] == user_id]
        for k in user_keys:
            async with _get_lock(k):
                _store.pop(k, None)
                cleared += 1
    return cleared


async def stm_to_context_string(
    user_id: str,
    session_id: str,
) -> str:
    """
    Format STM entries as a compact prompt-ready context block.

    Example output::

        [Short-Term Memory — last 3 turns]
        user: Can I book a meeting for Thursday?
        agent: Sure! What time works best?
        user: 3 pm please.
    """
    entries = await stm_get(user_id, session_id)
    if not entries:
        return ""
    lines = ["[Short-Term Memory — last {} turn(s)]".format(len(entries))]
    for e in entries:
        lines.append(f"{e.role}: {e.content}")
    return "\n".join(lines)
