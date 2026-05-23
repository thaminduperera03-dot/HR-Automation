from __future__ import annotations

import logging

from app.core.config import settings
from app.core.llm_client import complete_chat
from app.core.mock_data import get_employee, get_upcoming_events
from app.schemas.models import AgentResponse

logger = logging.getLogger(__name__)
_SYSTEM_PROMPT = """You are the Scheduling Agent for an HR automation platform.

Your responsibilities:
- Book meetings, interviews, and performance reviews
- Check calendar availability
- Reschedule or cancel existing events
- Provide clear confirmation with date, time, and attendees

You have access to the employee's calendar and leave data (provided in the prompt).
Always be specific: confirm date, time, duration, and attendees.
If a slot is unavailable, suggest the nearest available alternative.
Keep responses concise and professional (3–5 sentences max).
"""


def _mock_response(user_id: str, employee: dict, events: list[dict]) -> AgentResponse:
    """Return a deterministic scheduling response for local/mock execution."""
    name = employee.get("name", user_id)
    if events:
        next_event = events[0]
        response_text = (
            f"Hi {name}, I can help with scheduling. Your next recorded event is "
            f"{next_event['title']} on {next_event['date']} at {next_event['time']}. "
            "Please confirm the preferred date, time, duration, and attendees so I can prepare the booking."
        )
    else:
        response_text = (
            f"Hi {name}, I can help schedule this. Please confirm the preferred "
            "date, time, duration, and attendees."
        )
    return AgentResponse(
        sub_agent="SchedulingAgent",
        response_text=response_text,
        data={"user_id": user_id, "upcoming_events_count": len(events), "mode": "mock"},
        follow_up_required=True,
    )


async def run(
    user_id: str,
    user_message: str,
    memory_context: str,
) -> AgentResponse:
    """Execute the scheduling agent for a given request."""
    employee = get_employee(user_id) or {"name": user_id}
    events = get_upcoming_events(user_id)

    if not settings.use_llm:
        return _mock_response(user_id, employee, events)

    calendar_block = "No upcoming events on record."
    if events:
        lines = []
        for e in events:
            lines.append(
                f"  • {e['title']} on {e['date']} at {e['time']} "
                f"({e['duration_mins']} min) — attendees: {', '.join(e['attendees'])}"
            )
        calendar_block = "Upcoming events:\n" + "\n".join(lines)

    user_prompt = f"""Employee: {employee.get('name', user_id)} ({user_id})
Department: {employee.get('department', 'Unknown')}

{calendar_block}

{memory_context}

Employee's request: {user_message}

Please handle this scheduling request."""

    try:
        response_text = await complete_chat(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            max_tokens=512,
            temperature=0.2,
        )
        return AgentResponse(
            sub_agent="SchedulingAgent",
            response_text=response_text,
            data={"user_id": user_id, "upcoming_events_count": len(events), "mode": "llm"},
            follow_up_required=False,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("SchedulingAgent LLM unavailable, using mock fallback: %s", exc)
        return _mock_response(user_id, employee, events)
