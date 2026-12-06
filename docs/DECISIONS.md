# Decisions

Short records for choices the 5 Dec 2026 scoping plan left open, and for how this repo adapts the shared-foundations section. Date: 2026-12-06.

## ADR 1: Three repositories, not one monorepo

The plan recommends a public monorepo, `fde-portfolio`, with `/projects/coverage-memo`, `/projects/ops-dashboard`, `/projects/ap-agent`, and `/shared`. The portfolio is instead three private repos bootstrapped in parallel: `fde-coverage-memo`, `fde-ops-dashboard`, and this repo, `fde-invoice-agent` (the plan's `ap-agent` folder).

Shared patterns live in this repo until a shared package is worth extracting: the LLM client under `src/invoice_agent/llm.py`, the eval runner under `evals/`, and the synthetic placeholder under `src/invoice_agent/synth.py`. Sister repos can mirror that layout.

## ADR 2: Python service now, Next.js shell beside it

The plan's stack is Python 3.12 (`uv`, `ruff`, `pytest`) and TypeScript with Next.js. Both are in the repo.

- The runnable agent service is FastAPI. `GET /health` and `GET /` are the skeleton. Intake, extraction, validation, review, and ledger posting are later milestones.
- The review UI is a Next.js 16 app in `web/` (App Router, TypeScript, ESLint, Tailwind, as `create-next-app` set them on 6 Dec 2026). The page is a status screen. It does not call the API yet.
- Type checking for Python is mypy. The plan names ruff and pytest and does not name a type checker.
- Formatting is `ruff format`.

## ADR 3: Fly.io is the deploy target

The plan says Fly.io or Cloud Run, pick one, and check current free-tier limits before committing. Fly.io is the choice, because one Docker image plus a small Postgres fits the workflow and ledger. This commit ships a `Dockerfile` and does not ship a `fly.toml`, because no Fly app exists yet. Free-tier limits were not rechecked on 6 Dec 2026; confirm them before the hosted demo (milestone M5).

The image was not built in the foundations environment (Docker was not installed). The process to run locally is `uv run invoice-agent`.

## ADR 4: Postgres for workflow state and the ledger

The plan allows a Postgres-backed state machine, with Temporal as a stretch, and a ledger of either Postgres tables or a Beancount file. Postgres is the choice for both, so the state machine and the journal share one transactional store. Beancount stays a documented alternative. The skeleton does not run Postgres. `DATABASE_URL` defaults to a local URL with no password and is unused.

## ADR 5: Operator gate is Cloudflare Access

The plan allows a magic link or Cloudflare Access in front of operator screens, with the public demo read-only and a per-IP rate limit plus a global daily LLM spend cap. Cloudflare Access is the choice when the demo is hosted, because it adds no login code to the repo. `PUBLIC_DEMO_READ_ONLY` defaults to true and is not enforced yet, because there is nothing to upload. The spend cap is enforced in the LLM client. The default cap is **$5.00 per UTC day**, a demo ceiling the plan did not number. Cache hits do not count toward it.

## ADR 6: Custom file-based evals

The plan's harness is a small custom runner, with promptfoo or Inspect optional for comparison. The runner, a versioned JSONL gold file, and a committed count baseline are in `evals/`. The only gold row is a synthetic placeholder and is skipped, so a passing check is not an accuracy result. Promptfoo and Inspect are not installed. Langfuse is optional in the plan and is not wired; logs are structured JSON with a request id.

## ADR 7: Fixture mode is the only LLM provider that runs

`LLM_PROVIDER=fixture` reads a recorded JSON fixture or returns a built-in stub, caches by hash of prompt plus model plus schema name, and appends a cost log. `openai` and `anthropic` are in the provider enum so a new provider fails type checking until it is handled, and calling them raises `NotImplementedError`. No API key is required.

## ADR 8: No license file yet

The presentation checklist says "License file" for the public portfolio and does not name a license. This repo is private, so there is no `LICENSE` until a license is chosen before any public push.

## ADR 9: Datasets stay outside git

FATURA Zenodo is about 691 MB. The download script writes to `data/raw/`, which is gitignored. `mychen76/invoices-and-receipts_ocr_v1` is listed and refused, because the Hub metadata had no license field on 6 Dec 2026.
