# Technical Report — HR Automation Multi-Agent Engine

## 1. Overview

This project implements a multi-agent task routing and memory engine for an HR automation platform. A central LangGraph orchestrator receives a natural-language employee request, retrieves memory context, classifies the request intent, routes the request to a specialist sub-agent, records memory, and writes an immutable audit log.

The system is built to be testable without external services. By default, it uses deterministic mock logic and mock HR data. Optional LLM support can be enabled through environment variables.

## 2. Backend stack

- Python 3.11+
- FastAPI
- LangGraph
- SQLite with SQLAlchemy async support
- Pydantic models for request/response validation
- OpenRouter-compatible optional LLM client
- `.env` configuration through `pydantic-settings`
- Pytest and pytest-asyncio for testing

## 3. REST API endpoints

| Endpoint | Method | Description |
|---|---:|---|
| `/api/health` | GET | Returns service, database, and LLM configuration status |
| `/api/request` | POST | Runs the complete HR request pipeline |
| `/api/audit` | GET | Returns paginated audit log entries with filters |
| `/api/memory/{user_id}` | GET | Returns STM and LTM memory for a user |
| `/api/memory` | POST | Manually creates an LTM entry if significance is high enough |
| `/api/memory/{user_id}` | DELETE | Clears STM for a user while preserving LTM |

A dark dashboard is served at `/` for local testing.

## 4. Agent architecture

### Orchestrator Agent

File: `app/agents/orchestrator.py`

The orchestrator is implemented as a LangGraph state graph with these nodes:

1. `retrieve_memory`
2. `classify_intent`
3. Conditional routing
4. One specialist agent node
5. `update_memory`
6. `write_audit`

The graph keeps the main flow explicit and separates routing from specialist business logic.

### Specialist agents

- `SchedulingAgent`: handles meeting, interview, appointment, calendar, and rescheduling requests.
- `LeaveAgent`: handles annual leave, sick leave, personal day, balance, and leave-status requests.
- `ComplianceAgent`: handles HR policy, remote work, overtime, conduct, privacy, and compliance questions.
- `ClarificationAgent`: handles ambiguous, incomplete, unknown, or low-confidence requests.

Each agent has a deterministic mock response path and an optional LLM response path.

## 5. Intent classification

File: `app/core/intent_classifier.py`

The classifier returns:

- `intent`
- `confidence`
- `reasoning`

In mock mode, classification uses deterministic keyword matching. In LLM mode, it asks the provider to return strict JSON and validates the result. If the LLM response is malformed or unavailable, the system falls back to deterministic classification or clarification.

Low-confidence requests are routed to the Clarification Agent when confidence is below `LOW_CONFIDENCE_THRESHOLD`.

## 6. Memory design

### Short-term memory / STM

File: `app/memory/stm.py`

STM is an in-memory ring buffer keyed by `(user_id, session_id)`. It stores recent user and agent turns and is capped by `STM_MAX_ITEMS`.

Purpose:

- Keep recent conversation context.
- Avoid polluting long-term memory with every message.
- Support fast local testing.

Trade-off: STM is not persistent across server restarts. This is acceptable for the current assignment scope and keeps the design simple.

### Long-term memory / LTM

File: `app/memory/ltm.py`

LTM is stored in SQLite. It persists significant events across sessions.

Each LTM row stores:

- `user_id`
- `event_type`
- `summary`
- `significance`
- `created_at`
- optional `request_id`

### Significance scoring

The significance score starts from an event-type base score, then applies simple modifiers:

- Outcome words such as `approved`, `rejected`, `violation`, `conflict`, `escalated`, or `denied` increase significance.
- Trivial acknowledgement-style responses are treated as lower value.
- The final score is clamped between 0 and 1.

This is intentionally simple, explainable, and testable. For production, this could be replaced with a learned classifier or HR-defined scoring rules.

## 7. Audit log design

File: `app/core/audit.py` and `app/database/db.py`

The audit log stores one row per processed request. Required fields include:

- request ID
- user ID
- session ID
- timestamp
- intent
- confidence
- sub-agent used
- original user message
- agent response
- status
- optional error detail

Append-only enforcement is handled in two ways:

1. Application code only inserts audit records through `write_audit`.
2. SQLite triggers reject `UPDATE` and `DELETE` operations on the `audit_logs` table.

## 8. Retry, timeout, and fallback handling

Specialist agent calls are wrapped by `_run_agent_with_retry` in the orchestrator.

- Agent calls use `asyncio.wait_for` with `AGENT_TIMEOUT_SECONDS`.
- Failures are retried using exponential backoff.
- After failures, the system falls back to the Clarification Agent.
- API endpoints catch unexpected errors and return user-safe messages.

Raw Python stack traces are logged server-side only and are not returned to API clients.

## 9. Bug fixes and quality improvements

The implementation addresses common starter-code issues:

1. SQLAlchemy 2.0 compatibility: database initialization uses `conn.execute(text(...))` inside an async `engine.begin()` block instead of removed `engine.execute()` calls.
2. Audit reliability: audit write failures are not silently swallowed.
3. LLM robustness: malformed LLM JSON is handled safely.
4. Low-confidence fallback: unclear requests are routed to clarification instead of guessed.
5. Safe default config: mock mode is default and no real API key is required.
6. Security cleanup: API keys should not be committed; `.env.example` is provided.

## 10. Testing

The test suite covers:

- Health endpoint
- Request routing for scheduling, leave, compliance, and clarification
- Audit retrieval and filters
- Memory GET, POST, and DELETE
- LTM significance scoring
- Malformed LLM output fallback
- STM ring-buffer cap
- Audit append-only trigger enforcement

Run tests:

```bash
python -m pytest -q
```

Validated result in this prepared package:

```text
17 passed
```

## 11. Known trade-offs

- Mock logic is deterministic and simple, which is good for evaluation but not production-grade HR decision-making.
- STM is process-local and will reset on server restart.
- Mock data is static and not connected to a real HRIS/calendar system.
- LLM mode depends on the configured provider and network availability.
- The leave and scheduling agents produce safe mock guidance rather than actually booking calendar events or approving leave.

## 12. Future improvements

- Persist STM in Redis or SQLite for multi-process deployments.
- Add authentication and authorization.
- Add role-based access to audit and memory endpoints.
- Integrate with Google/Microsoft calendar APIs.
- Add leave approval workflows with manager review.
- Add structured observability metrics.
- Replace keyword intent fallback with a small local classifier.
