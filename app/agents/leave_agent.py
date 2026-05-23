from __future__ import annotations

import logging

from app.core.config import settings
from app.core.llm_client import complete_chat
from app.core.mock_data import get_employee, get_leave_balance, get_user_leave_requests
from app.schemas.models import AgentResponse

logger = logging.getLogger(__name__)
_SYSTEM_PROMPT = """You are the Leave Management Agent for an HR automation platform.

Your responsibilities:
- Process leave requests (annual, sick, personal, parental)
- Report leave balances accurately
- Check existing leave request status
- Advise on leave policies (notice periods, carry-over rules)

Rules:
- Annual leave: 5 business days notice required
- Sick leave: same-day notification acceptable
- Always state the employee's remaining balance after processing
- Approve or flag requests based on the balance data provided
- Keep responses professional and empathetic (3–6 sentences)
"""


def _balance_string(balance: dict) -> str:
    return (
        f"annual {balance.get('annual', '?')} days, "
        f"sick {balance.get('sick', '?')} days, "
        f"personal {balance.get('personal', '?')} days"
    ) if balance else "balance data unavailable"


def _mock_response(user_id: str, employee: dict, balance: dict, requests: list[dict]) -> AgentResponse:
    """Return a deterministic leave response for local/mock execution."""
    name = employee.get("name", user_id)
    response_text = (
        f"Hi {name}, I can help with this leave request. Your current mock balance is "
        f"{_balance_string(balance)}. Please confirm the leave type, start date, end date, "
        "and reason so HR can process it correctly."
    )
    return AgentResponse(
        sub_agent="LeaveAgent",
        response_text=response_text,
        data={
            "user_id": user_id,
            "balance": balance,
            "recent_leave_requests": len(requests),
            "mode": "mock",
        },
        follow_up_required=True,
    )


async def run(
    user_id: str,
    user_message: str,
    memory_context: str,
) -> AgentResponse:
    """Execute the leave agent for a given request."""
    employee = get_employee(user_id) or {"name": user_id}
    balance = get_leave_balance(user_id) or {}
    requests = get_user_leave_requests(user_id)

    if not settings.use_llm:
        return _mock_response(user_id, employee, balance, requests)

    balance_str = (
        f"Annual: {balance.get('annual', '?')} days | "
        f"Sick: {balance.get('sick', '?')} days | "
        f"Personal: {balance.get('personal', '?')} days"
    ) if balance else "Balance data unavailable."

    history_lines = []
    for r in requests[-3:]:
        history_lines.append(
            f"  • [{r['id']}] {r['type'].title()} leave "
            f"{r['start']} → {r['end']} — {r['status'].upper()}"
        )
    history_str = (
        "Recent leave history:\n" + "\n".join(history_lines)
        if history_lines else "No prior leave requests on record."
    )

    user_prompt = f"""Employee: {employee.get('name', user_id)} ({user_id})
Department: {employee.get('department', 'Unknown')}
Manager: {employee.get('manager_id', 'N/A')}

Current Leave Balance: {balance_str}

{history_str}

{memory_context}

Employee's request: {user_message}

Please handle this leave request."""

    try:
        text = await complete_chat(
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            max_tokens=512,
            temperature=0.2,
        )
        text_lower = text.lower()
        is_outcome = any(kw in text_lower for kw in ("approved", "rejected", "denied", "cannot"))
        return AgentResponse(
            sub_agent="LeaveAgent",
            response_text=text,
            data={"user_id": user_id, "balance": balance, "outcome_detected": is_outcome, "mode": "llm"},
            follow_up_required=False,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("LeaveAgent LLM unavailable, using mock fallback: %s", exc)
        return _mock_response(user_id, employee, balance, requests)
