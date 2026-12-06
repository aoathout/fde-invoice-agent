"""Fixture client: cache, recorded responses, and the daily spend cap."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from invoice_agent.config import LLMProvider, Settings
from invoice_agent.llm import (
    FIXTURE_STUB_TEXT,
    FixtureLLMClient,
    LLMRequest,
    SpendCapExceeded,
    build_client,
    request_hash,
)
from tests.helpers import make_settings


def test_fixture_call_is_cached_and_logged_once_as_spend(tmp_path: Path) -> None:
    client = FixtureLLMClient(make_settings(tmp_path))
    request = LLMRequest(prompt="hello", model="fixture", schema_name=None)

    first = client.complete(request)
    second = client.complete(request)

    assert first.fixture is True
    assert first.cached is False
    assert first.text == FIXTURE_STUB_TEXT
    assert first.cost_usd == Decimal("0")
    assert second.cached is True
    assert second.request_hash == first.request_hash
    lines = (tmp_path / "cost.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    rows = [json.loads(line) for line in lines]
    assert rows[0]["cached"] is False
    assert rows[1]["cached"] is True
    assert Decimal(rows[0]["cost_usd"]) == Decimal("0")


def test_spend_cap_blocks_a_new_call_and_allows_a_cache_hit(tmp_path: Path) -> None:
    today = date(2026, 12, 6)
    settings = make_settings(tmp_path, daily_spend_cap_usd=Decimal("1.00"))
    client = FixtureLLMClient(settings, today=lambda: today)
    cached_request = LLMRequest(prompt="already-cached", model="fixture", schema_name=None)
    client.complete(cached_request)
    with settings.llm_cost_log.open("a", encoding="utf-8") as handle:
        line = json.dumps({"day": today.isoformat(), "cached": False, "cost_usd": "1.00"})
        handle.write(line + "\n")

    cached = client.complete(cached_request)
    assert cached.cached is True
    with pytest.raises(SpendCapExceeded):
        client.complete(LLMRequest(prompt="new", model="fixture", schema_name=None))


def test_recorded_fixture_is_returned(tmp_path: Path) -> None:
    settings = make_settings(tmp_path)
    request = LLMRequest(prompt="from-disk", model="fixture", schema_name="invoice")
    digest = request_hash(request)
    settings.llm_fixture_dir.mkdir(parents=True)
    payload = {
        "text": '{"vendor_name":"SYNTHETIC VENDOR PLACEHOLDER"}',
        "model": "fixture",
        "input_tokens": 3,
        "output_tokens": 4,
        "cost_usd": "0.00",
    }
    (settings.llm_fixture_dir / f"{digest}.json").write_text(json.dumps(payload), encoding="utf-8")

    response = FixtureLLMClient(settings).complete(request)

    assert response.text == payload["text"]
    assert response.input_tokens == 3
    assert response.output_tokens == 4
    assert response.cached is False


def test_request_hash_changes_with_the_prompt() -> None:
    first = request_hash(LLMRequest(prompt="a", model="fixture", schema_name=None))
    second = request_hash(LLMRequest(prompt="b", model="fixture", schema_name=None))
    assert first != second


def test_live_providers_are_not_wired(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, llm_provider=LLMProvider.OPENAI)
    with pytest.raises(NotImplementedError):
        build_client(settings)


def test_unknown_provider_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
