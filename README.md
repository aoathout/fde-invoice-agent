# Invoice intake agent

Cedar Ridge Property Management is a fictional customer with twelve buildings and a two-person accounts-payable team. Vendor invoices land in a shared mailbox, get retyped into the accounting system, and are matched to purchase orders by memory. Duplicates and wrong prices get paid. This project is the forward-deployed engagement for that problem: routine invoices post themselves, odd ones stop in front of a person with the reason attached, and the agent is not allowed to quietly pay the wrong thing.

The model extracts and explains. Deterministic code decides whether an invoice posts. The model cannot approve a payment or change a rule result.

## Status

Planning and foundations. The API, the web shell, CI, and an eval harness skeleton run. Milestone M0, the synthetic back office, is next. Nothing here extracts a field, applies a validation rule, or writes a journal entry.

The full scoping plan is [docs/PLAN.md](docs/PLAN.md). The three-project portfolio is [docs/PORTFOLIO.md](docs/PORTFOLIO.md). Choices the plan left open are [docs/DECISIONS.md](docs/DECISIONS.md).

## How to run

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/). The web shell also needs Node.js 22.

```bash
cp .env.example .env
uv sync
uv run invoice-agent
```

- Home: http://127.0.0.1:8000
- Health: http://127.0.0.1:8000/health

`.env` is optional. The defaults match `.env.example`: the LLM provider is `fixture`, so the process makes no model calls. There is no API key to set.

Review UI shell, in another terminal:

```bash
cd web
npm ci
npm run dev
```

Open http://127.0.0.1:3000. The page does not call the API yet.

Same checks CI runs:

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run python -m evals.runner --check-baseline
cd web && npm ci && npm run lint && npm run build
```

A container image is described in `Dockerfile` for a later Fly.io deploy. This environment did not build that image. See [docs/DECISIONS.md](docs/DECISIONS.md).

## Data

Invoice images are not in git. List sources and licenses, then download one into `data/raw/` (gitignored):

```bash
uv run python scripts/download_datasets.py
uv run python scripts/download_datasets.py --download fatura2
```

`mychen76` is refused until its license is confirmed. FATURA on Zenodo is about 691 MB. Read [docs/PLAN.md](docs/PLAN.md) before relying on a source: some links were unverified when the plan was written, and dataset licenses still need a human pass before reuse.

## Roadmap

From [docs/PLAN.md](docs/PLAN.md). Days are the plan's estimates for one person directing coding agents, not a schedule.

| Milestone | Deliverable | Days |
| --- | --- | --- |
| M0 Synthetic back office | Vendor master, POs, receipts, labeled exceptions, FATURA subset | 2 |
| M1 Intake and extraction | Dedupe, storage, schema extraction, extraction evals | 2 |
| M2 Validation engine | Rules with reason codes, decision logic, exception-set evals | 2 |
| M3 Review and audit | Queue UI, state machine, audit log | 2 |
| M4 Ledger | Journal posting, balance and idempotency checks | 1 |
| M5 Evals and deploy | CI gate on real regressions, hosted demo, cost report | 1 |
| M6 Case study | Write-up and a 2–3 minute demo video | 1 |

Stretch, after the MVP: inbound email, a QuickBooks sandbox post, bank-detail and look-alike vendor checks, and Temporal for durable waits. About four extra days in the plan's estimate.

## Layout

```
src/invoice_agent/    FastAPI skeleton, config, LLM client, dataset catalog
web/                  Next.js review-UI shell
evals/                JSONL gold file, runner, committed count baseline
scripts/              Dataset download (writes to data/raw/, not to git)
docs/                 Plan, portfolio overview, decisions
```
