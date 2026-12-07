"""Process configuration. Secrets come from the environment, never from the repo."""

from decimal import Decimal
from enum import StrEnum
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_APP_ENV = "local"
DEFAULT_LOG_LEVEL = "info"
DEFAULT_API_HOST = "127.0.0.1"
DEFAULT_API_PORT = 8000
DEFAULT_DAILY_SPEND_CAP_USD = Decimal("0")
DEFAULT_DATABASE_URL = "sqlite:///./var/invoice_agent.sqlite"
DEFAULT_LLM_MODEL = "fixture"
DEFAULT_LLM_CACHE_DIR = Path(".cache/llm")
DEFAULT_LLM_COST_LOG = Path(".cache/llm/cost.jsonl")
DEFAULT_LLM_FIXTURE_DIR = Path("fixtures/llm")


class LLMProvider(StrEnum):
    """Provider switch for the shared LLM client. Only fixture is wired."""

    FIXTURE = "fixture"
    OPENAI = "openai"
    ANTHROPIC = "anthropic"


class Settings(BaseSettings):
    """Runtime settings loaded from the environment and an optional `.env` file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = DEFAULT_APP_ENV
    log_level: str = DEFAULT_LOG_LEVEL
    api_host: str = DEFAULT_API_HOST
    api_port: int = DEFAULT_API_PORT
    public_demo_read_only: bool = False
    llm_provider: LLMProvider = LLMProvider.FIXTURE
    llm_model: str = DEFAULT_LLM_MODEL
    llm_api_key: str = ""
    daily_spend_cap_usd: Decimal = DEFAULT_DAILY_SPEND_CAP_USD
    database_url: str = DEFAULT_DATABASE_URL
    llm_cache_dir: Path = DEFAULT_LLM_CACHE_DIR
    llm_cost_log: Path = DEFAULT_LLM_COST_LOG
    llm_fixture_dir: Path = DEFAULT_LLM_FIXTURE_DIR
    sample_dir: Path = Path("samples/invoices")
    seed_samples: bool = True
