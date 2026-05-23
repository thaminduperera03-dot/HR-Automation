from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


async def complete_chat(
    *,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 512,
    temperature: float = 0.2,
) -> str:
    """
    Send a chat completion request to OpenRouter and return the response text.

    Raises an exception on failure. Callers (intent_classifier, sub-agents)
    already wrap this in try/except and fall back to deterministic mock
    responses, so API failures never expose raw errors to end users.

    Args:
        system_prompt: The system-level instruction for the model.
        user_prompt:   The user-facing message or classification task.
        max_tokens:    Maximum tokens in the model response (default 512).
        temperature:   Sampling temperature — 0.2 keeps responses consistent.

    Returns:
        Stripped response text from the model.

    Raises:
        RuntimeError: If OPENROUTER_API_KEY is missing or the API returns
                      an unexpected response shape.
        httpx.HTTPStatusError: On HTTP-level errors (4xx / 5xx).
    """
    if not settings.openrouter_api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY is not set. "
            "Add it to your .env file or set USE_LLM=false to skip LLM calls."
        )

    headers: dict[str, str] = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
    }
    if settings.openrouter_site_url:
        headers["HTTP-Referer"] = settings.openrouter_site_url
    if settings.openrouter_app_name:
        headers["X-OpenRouter-Title"] = settings.openrouter_app_name

    payload: dict[str, Any] = {
        "model": settings.openrouter_model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        "max_tokens":  max_tokens,
        "temperature": temperature,
    }

    timeout = httpx.Timeout(settings.agent_timeout_seconds)
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers=headers,
            json=payload,
        )
        response.raise_for_status()
        data = response.json()

    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as exc:
        logger.warning("Unexpected OpenRouter response shape: %s", data)
        raise RuntimeError(
            "OpenRouter returned an unexpected response format. "
            "Check your model name and API key."
        ) from exc