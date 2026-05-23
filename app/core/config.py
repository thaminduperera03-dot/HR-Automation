from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application-wide configuration with sane defaults for local dev."""

    # ── LLM ──────────────────────────────────────────────────────────────
    # Default is deterministic mock mode so the project runs end-to-end
    # without paid API credentials. Set USE_LLM=true plus LLM_PROVIDER to
    # enable OpenRouter or Anthropic-backed classification/agents.
    use_llm: bool = True
    llm_provider: str = "openrouter"  

    # OpenRouter settings. OpenRouter uses an OpenAI-compatible chat API.
    openrouter_api_key: str = "your_api_key_here"
    openrouter_model: str = "nvidia/nemotron-3-super-120b-a12b:free"
    openrouter_site_url: str = "http://localhost:8000"
    openrouter_app_name: str = "HR Automation Multi-Agent Engine"

    # ── Database ──────────────────────────────────────────────────────────
    database_url: str = "sqlite+aiosqlite:///./hr_automation.db"

    # ── Memory ────────────────────────────────────────────────────────────
    stm_max_items: int = 10               # max turns kept in short-term memory
    ltm_significance_threshold: float = 0.55  # min score to persist to LTM

    # ── Agent / Orchestrator ──────────────────────────────────────────────
    agent_timeout_seconds: int = 30
    max_retries: int = 3
    low_confidence_threshold: float = 0.50  # below → clarification agent

    # ── App ───────────────────────────────────────────────────────────────
    debug: bool = False
    app_env: str = "development"
    app_title: str = "HR Automation — Multi-Agent Engine"
    app_version: str = "1.0.0"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings singleton."""
    return Settings()


# Module-level alias so callers can do: `from app.core.config import settings`
settings: Settings = get_settings()
