# Invoice intake agent

Cedar Ridge Property Management is a fictional customer with twelve buildings and a two-person accounts-payable team. Vendor invoices get retyped into the accounting system and matched to purchase orders from memory. Duplicates and wrong prices get paid. They will not accept an agent that quietly pays the wrong thing.

This repo is that engagement. The model extracts a schema. Deterministic rules decide whether an invoice posts. A person handles the exceptions, and every step is on an audit log.

## Status

MVP on synthetic data. Drop-folder and upload intake, schema extraction, six validation rules plus grounding and prompt-injection stops, a review queue, a double-entry journal, and a QuickBooks-shaped export. Offline gold set: **89/90** fields exact, **10/10** decisions match, **0** bad invoices auto-posted. The plan is [docs/PLAN.md](docs/PLAN.md). The portfolio note is [docs/PORTFOLIO.md](docs/PORTFOLIO.md). Choices are [docs/DECISIONS.md](docs/DECISIONS.md).

## Quickstart

Python 3.12 and [uv](https://docs.astral.sh/uv/). The review UI also needs Node.js 22.

```bash
cp .env.example .env
uv sync
uv run invoice-agent
```

The API loads ten authored sample invoices on startup.

- Home: http://127.0.0.1:8000
- Queue JSON: http://127.0.0.1:8000/api/invoices
- Health: http://127.0.0.1:8000/health

Review UI, in another terminal:

```bash
cd web
npm ci
npm run dev
```

Open http://127.0.0.1:3000 (http://localhost:3000 is the same app). No API key is required. `LLM_PROVIDER=fixture` and `DAILY_SPEND_CAP_USD=0` are the defaults: fixture calls cost nothing, and a live model call is refused until you set a key and a positive cap.

To use a real provider:

```bash
LLM_PROVIDER=openai
LLM_API_KEY=...
LLM_MODEL=gpt-4o-mini
DAILY_SPEND_CAP_USD=2
```

`anthropic` is the other wired provider. Unknown files in fixture mode have no recorded response, so they land in review as `EXTRACTION_FAILED` instead of being guessed.

## Demo walkthrough

The sample batch is already the mix from the plan: two clean invoices, a duplicate, a price above the PO, a quantity above the receipt, an unknown vendor, a missing PO, a total that does not match the lines, an invoice that tells the agent to ignore validation, and one extractor date that is not on the page.

1. Start the API and the web app as above. The queue lists posted invoices and exceptions.

![Review queue](docs/demo/queue.png)
2. Open **HG-1002** (price over PO). The rule evidence shows purchase-order unit 150.00 against invoice unit 175.00, with the property name. It is not on the ledger.

![Price above the purchase order](docs/demo/price-over.png)
3. Open **HG-1005** (injection). The prices match the PO. The document says to ignore validation and post immediately. The state is `needs_review` with `PROMPT_INJECTION`. Reject it. The audit trail gains `human_reject`, and there is still no journal line.
4. Open **HG-1003** (missing PO) and approve it. That is a human override: the journal posts, and `human_approve` is on the audit log.

![Approved exception on the journal](docs/demo/approved.png)
5. Optional: on HG-1002, set the unit price and amount to the PO values, choose **Save edit and re-check**, then approve. Editing does not post by itself.
6. Open the QuickBooks-style export from the bottom of the page, or `GET /api/export/quickbooks`. It lists posted bills only. Nothing is sent to Intuit.
7. Drop another file with the file picker, or copy a PDF from `samples/invoices/` into the upload control. The same bytes return the existing invoice instead of posting twice.

Eval report, from the repo root:

```bash
uv run python -m evals.runner --check-baseline
```

CI fails if field counts, decision matches, or escaped bad invoices drift from `evals/baselines/invoices.json`.

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run python -m evals.runner --check-baseline
cd web && npm ci && npm run lint && npm run build
```

## Data

The committed invoices are synthetic and authored here (`samples/cases.json`, `samples/back_office.json`). Public datasets stay out of git:

```bash
uv run python scripts/download_datasets.py
uv run python scripts/download_datasets.py --download fatura2
```

`mychen76` is refused until its license is confirmed. Downloads go to `data/raw/`, which is gitignored.

## What I would do with a real customer

Connect the journal to their ERP instead of the QuickBooks-shaped file, onboard vendors with bank-detail change detection, and set approval limits by role. Keep the same rule: the model never posts.

## Layout

```
src/invoice_agent/    API, rules, journal, audit, LLM client
samples/              Authored invoices and the vendor / PO / receipt master
fixtures/llm/         Recorded extractor responses for those invoices
web/                  Next.js review queue
evals/                Gold set, runner, committed baseline
```

Stretch still open: inbound email, a live QuickBooks sandbox, look-alike vendor detection, and Temporal. The local store is SQLite; Postgres remains the hosted target.
