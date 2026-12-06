"""Shared test setup."""

from decimal import Decimal
from pathlib import Path

from invoice_agent.config import LLMProvider, Settings


def make_settings(
    tmp_path: Path,
    *,
    daily_spend_cap_usd: Decimal | None = None,
    llm_provider: LLMProvider | None = None,
) -> Settings:
    """Settings that ignore `.env` and keep cache files inside `tmp_path`."""

    settings = Settings(
        _env_file=None,
        llm_cache_dir=tmp_path / "cache",
        llm_cost_log=tmp_path / "cost.jsonl",
        llm_fixture_dir=tmp_path / "fixtures",
    )
    updates: dict[str, object] = {}
    if daily_spend_cap_usd is not None:
        updates["daily_spend_cap_usd"] = daily_spend_cap_usd
    if llm_provider is not None:
        updates["llm_provider"] = llm_provider
    if updates:
        return settings.model_copy(update=updates)
    return settings
