from __future__ import annotations
from datetime import date

# ─── Employees ───────────────────────────────────────────────────────────────
EMPLOYEES: dict[str, dict] = {
    "emp_001": {
        "name": "Alice Johnson",
        "department": "Engineering",
        "manager_id": "emp_010",
        "role": "Senior Software Engineer",
        "start_date": date(2021, 3, 15),
    },
    "emp_002": {
        "name": "Bob Smith",
        "department": "Marketing",
        "manager_id": "emp_011",
        "role": "Marketing Specialist",
        "start_date": date(2022, 7, 1),
    },
    "emp_003": {
        "name": "Carol Davis",
        "department": "HR",
        "manager_id": "emp_012",
        "role": "HR Coordinator",
        "start_date": date(2020, 1, 20),
    },
    "emp_004": {
        "name": "David Lee",
        "department": "Engineering",
        "manager_id": None,
        "role": "Engineering Manager",
        "start_date": date(2018, 5, 10),
    },
}

# ─── Leave Balances ───────────────────────────────────────────────────────────
LEAVE_BALANCES: dict[str, dict] = {
    "emp_001": {"annual": 12, "sick": 7, "personal": 3},
    "emp_002": {"annual": 8,  "sick": 5, "personal": 2},
    "emp_003": {"annual": 15, "sick": 10, "personal": 4},
    "emp_010": {"annual": 20, "sick": 10, "personal": 5},
}

# ─── Existing Leave Requests ──────────────────────────────────────────────────
LEAVE_REQUESTS: list[dict] = [
    {
        "id": "LR-001",
        "user_id": "emp_001",
        "type": "annual",
        "start": date(2025, 6, 10),
        "end":   date(2025, 6, 14),
        "status": "approved",
        "reason": "Summer vacation",
    },
    {
        "id": "LR-002",
        "user_id": "emp_002",
        "type": "sick",
        "start": date(2025, 5, 20),
        "end":   date(2025, 5, 21),
        "status": "approved",
        "reason": "Medical appointment",
    },
]

# ─── Calendar / Schedule ──────────────────────────────────────────────────────
CALENDAR: list[dict] = [
    {
        "id": "EVT-001",
        "title": "Q2 Planning",
        "organiser": "emp_010",
        "attendees": ["emp_001", "emp_002"],
        "date": date(2025, 6, 3),
        "time": "10:00",
        "duration_mins": 60,
    },
    {
        "id": "EVT-002",
        "title": "Performance Review – Alice",
        "organiser": "emp_010",
        "attendees": ["emp_001"],
        "date": date(2025, 6, 5),
        "time": "14:00",
        "duration_mins": 45,
    },
]

# ─── HR Policies ──────────────────────────────────────────────────────────────
POLICIES: dict[str, str] = {
    "remote_work": (
        "Employees may work remotely up to 3 days per week with manager approval. "
        "Core hours 10 am–3 pm local time must be observed."
    ),
    "leave_notice": (
        "Annual leave requests must be submitted at least 5 business days in advance. "
        "Sick leave may be reported on the same day."
    ),
    "code_of_conduct": (
        "All employees are expected to treat colleagues with respect. "
        "Harassment of any kind is grounds for immediate disciplinary action."
    ),
    "overtime": (
        "Overtime must be pre-approved by a manager. "
        "Non-exempt employees receive 1.5× pay for hours exceeding 40/week."
    ),
    "data_privacy": (
        "Employee personal data is governed by the company's Data Protection Policy "
        "in line with GDPR / applicable local law. "
        "Data must not be shared with third parties without explicit consent."
    ),
    "recruitment": (
        "All external offers must be approved by HR before being extended. "
        "Interview panels must include at least one diverse interviewer."
    ),
}


def get_employee(user_id: str) -> dict | None:
    return EMPLOYEES.get(user_id)


def get_leave_balance(user_id: str) -> dict | None:
    return LEAVE_BALANCES.get(user_id)


def get_user_leave_requests(user_id: str) -> list[dict]:
    return [r for r in LEAVE_REQUESTS if r["user_id"] == user_id]


def get_upcoming_events(user_id: str) -> list[dict]:
    return [
        e for e in CALENDAR
        if user_id in e["attendees"] or e["organiser"] == user_id
    ]


def search_policy(query: str) -> str | None:
    """Very simple keyword search over policies."""
    q = query.lower()
    for key, text in POLICIES.items():
        if key.replace("_", " ") in q or any(w in q for w in key.split("_")):
            return text
    # Fallback: return all policies condensed
    return None
