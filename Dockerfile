FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    API_HOST=0.0.0.0 \
    API_PORT=8000 \
    LLM_PROVIDER=fixture

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY samples ./samples
COPY fixtures ./fixtures
COPY evals/baselines ./evals/baselines

RUN uv sync --frozen --no-dev

EXPOSE 8000

CMD ["uv", "run", "--frozen", "--no-dev", "invoice-agent"]
