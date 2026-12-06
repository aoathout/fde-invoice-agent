"""JSON logs with a request id on every HTTP request."""

import json
import logging
import uuid
from contextvars import ContextVar
from time import perf_counter
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from invoice_agent.constants import REQUEST_ID_HEADER, REQUEST_ID_MAX_LENGTH

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

MILLISECONDS_PER_SECOND = 1000
_REQUEST_ID_ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_"
_SAFE_REQUEST_ID_CHARS = frozenset(_REQUEST_ID_ALPHABET)


class JsonFormatter(logging.Formatter):
    """One JSON object per log line."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": request_id_var.get(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str) -> None:
    """Attach a single JSON handler to the package logger."""

    logger = logging.getLogger("invoice_agent")
    logger.handlers.clear()
    logger.setLevel(level.upper())
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.propagate = False


def _header(scope: Scope, name: str) -> str | None:
    target = name.lower().encode("ascii")
    headers: Any = scope.get("headers", [])
    for key, value in headers:
        if bytes(key).lower() == target:
            return bytes(value).decode("latin-1")
    return None


def _safe_request_id(raw: str | None) -> str:
    if raw is None or not raw or len(raw) > REQUEST_ID_MAX_LENGTH:
        return uuid.uuid4().hex
    if any(character not in _SAFE_REQUEST_ID_CHARS for character in raw):
        return uuid.uuid4().hex
    return raw


class RequestContextMiddleware:
    """Stamp each HTTP request with an id and write one access log line."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _safe_request_id(_header(scope, REQUEST_ID_HEADER))
        token = request_id_var.set(request_id)
        status_code = 0
        started = perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                headers = list(message.get("headers", []))
                headers.append((REQUEST_ID_HEADER.encode("ascii"), request_id.encode("ascii")))
                message = {**message, "headers": headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            elapsed_ms = int((perf_counter() - started) * MILLISECONDS_PER_SECOND)
            method = str(scope.get("method", "-"))
            path = str(scope.get("path", "-"))
            logging.getLogger("invoice_agent.http").info(
                "%s %s %s %sms",
                method,
                path,
                status_code,
                elapsed_ms,
            )
            request_id_var.reset(token)
