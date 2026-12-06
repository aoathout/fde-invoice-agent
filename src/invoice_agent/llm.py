"""Provider-agnostic LLM client skeleton.

The model extracts and explains. It has no tool that posts a payment or approves
an invoice. Live providers are named so the switch stays exhaustive, and they
refuse to run until a later milestone wires them. Fixture mode is the default:
CI and local runs make no network calls.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import NoReturn, Protocol, assert_never

from pydantic import BaseModel, ConfigDict, field_validator

from invoice_agent.config import LLMProvider, Settings

FIXTURE_STUB_TEXT = '{"status":"fixture","note":"No model was called."}'
_HASH_ENCODING = "utf-8"


class SpendCapExceeded(Exception):
    """Today's logged LLM spend has reached the configured cap."""

    def __init__(self, spent: Decimal, cap: Decimal) -> None:
        self.spent = spent
        self.cap = cap
        super().__init__(f"daily LLM spend cap reached: {spent} of {cap} USD")


@dataclass(frozen=True)
class LLMRequest:
    """One completion. `schema_name` reserves a slot for structured output later."""

    prompt: str
    model: str
    schema_name: str | None = None


@dataclass(frozen=True)
class LLMResponse:
    """A completion, either freshly produced or read from the on-disk cache."""

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    cached: bool
    fixture: bool
    request_hash: str


class LLMClient(Protocol):
    """The only interface the rest of the app should call."""

    def complete(self, request: LLMRequest) -> LLMResponse:
        """Return a completion for `request`."""


class StoredCompletion(BaseModel):
    """On-disk shape for a cache entry or a recorded fixture."""

    model_config = ConfigDict(extra="forbid")

    text: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: str

    @field_validator("cost_usd")
    @classmethod
    def cost_is_decimal(cls, value: str) -> str:
        Decimal(value)
        return value

    def cost(self) -> Decimal:
        return Decimal(self.cost_usd)


def request_hash(request: LLMRequest) -> str:
    """Hash the prompt, model, and schema name. The cache key is this digest."""

    payload = {
        "model": request.model,
        "prompt": request.prompt,
        "schema_name": request.schema_name,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(_HASH_ENCODING)
    return sha256(encoded).hexdigest()


def _utc_today() -> date:
    return datetime.now(UTC).date()


def _read_spend(path: Path, today: date) -> Decimal:
    if not path.exists():
        return Decimal("0")
    spent = Decimal("0")
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        payload = json.loads(line)
        if not isinstance(payload, dict):
            raise ValueError(f"{path}:{line_number} is not an object")
        day = payload.get("day")
        cached = payload.get("cached")
        cost_usd = payload.get("cost_usd")
        if (
            not isinstance(day, str)
            or not isinstance(cached, bool)
            or not isinstance(cost_usd, str)
        ):
            raise ValueError(f"{path}:{line_number} is missing day, cached, or cost_usd")
        if day == today.isoformat() and not cached:
            spent += Decimal(cost_usd)
    return spent


def _append_cost(path: Path, entry: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, sort_keys=True) + "\n")


class FixtureLLMClient:
    """Serve recorded fixtures or a built-in stub. Never opens a network connection."""

    def __init__(self, settings: Settings, *, today: Callable[[], date] | None = None) -> None:
        self._settings = settings
        self._today = today or _utc_today

    def complete(self, request: LLMRequest) -> LLMResponse:
        digest = request_hash(request)
        cached = self._read_stored(self._settings.llm_cache_dir / f"{digest}.json")
        if cached is not None:
            self._log(digest, cached, cached_hit=True)
            return self._response(digest, cached, cached_hit=True)

        spent = _read_spend(self._settings.llm_cost_log, self._today())
        cap = self._settings.daily_spend_cap_usd
        if spent >= cap:
            raise SpendCapExceeded(spent, cap)

        recorded = self._read_stored(self._settings.llm_fixture_dir / f"{digest}.json")
        stored = recorded if recorded is not None else self._stub(request.model)
        self._write_cache(digest, stored)
        self._log(digest, stored, cached_hit=False)
        return self._response(digest, stored, cached_hit=False)

    def _stub(self, model: str) -> StoredCompletion:
        return StoredCompletion(
            text=FIXTURE_STUB_TEXT,
            model=model,
            input_tokens=0,
            output_tokens=0,
            cost_usd="0",
        )

    def _read_stored(self, path: Path) -> StoredCompletion | None:
        if not path.exists():
            return None
        return StoredCompletion.model_validate_json(path.read_text(encoding="utf-8"))

    def _write_cache(self, digest: str, stored: StoredCompletion) -> None:
        path = self._settings.llm_cache_dir / f"{digest}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(stored.model_dump_json(), encoding="utf-8")

    def _log(self, digest: str, stored: StoredCompletion, *, cached_hit: bool) -> None:
        _append_cost(
            self._settings.llm_cost_log,
            {
                "cached": cached_hit,
                "cost_usd": "0" if cached_hit else stored.cost_usd,
                "day": self._today().isoformat(),
                "input_tokens": stored.input_tokens,
                "model": stored.model,
                "output_tokens": stored.output_tokens,
                "provider": LLMProvider.FIXTURE.value,
                "request_hash": digest,
            },
        )

    def _response(self, digest: str, stored: StoredCompletion, *, cached_hit: bool) -> LLMResponse:
        return LLMResponse(
            text=stored.text,
            model=stored.model,
            input_tokens=stored.input_tokens,
            output_tokens=stored.output_tokens,
            cost_usd=Decimal("0") if cached_hit else stored.cost(),
            cached=cached_hit,
            fixture=True,
            request_hash=digest,
        )


def _live_provider_unavailable(provider: LLMProvider) -> NoReturn:
    raise NotImplementedError(
        f"LLM provider {provider.value} is not wired. Set LLM_PROVIDER=fixture."
    )


def build_client(settings: Settings) -> LLMClient:
    """Return the client for the configured provider."""

    match settings.llm_provider:
        case LLMProvider.FIXTURE:
            return FixtureLLMClient(settings)
        case LLMProvider.OPENAI:
            return _live_provider_unavailable(settings.llm_provider)
        case LLMProvider.ANTHROPIC:
            return _live_provider_unavailable(settings.llm_provider)
        case _ as unreachable:
            assert_never(unreachable)
