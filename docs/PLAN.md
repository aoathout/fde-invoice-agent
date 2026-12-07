# Invoice intake agent: scoping plan

This file is the Project 3 portion of the 5 Dec 2026 scoping plan ("FDE portfolio: scoping plan for three projects"), plus the sections that apply to all three projects: comparison, build order, shared foundations, how to present the portfolio, and assumptions and risks.

The original plan recommended one public monorepo. This portfolio uses three repos. That adaptation, and every choice the plan left open, is recorded in [DECISIONS.md](./DECISIONS.md). The other two projects are summarized in [PORTFOLIO.md](./PORTFOLIO.md).

Effort figures below are the plan's estimates for one experienced engineer directing coding agents, not measurements. Expect about plus or minus 40 percent. The MVP gold set, scored later on authored invoices, is recorded in `evals/baselines/invoices.json`: 89/90 fields exact, 10/10 decisions, 0 bad invoices auto-posted. Those numbers are not the FATURA baseline the plan originally described.

A link recheck from this environment on 6 Dec 2026 is noted under [Assumptions and open risks](#assumptions-and-open-risks). The original caveats stay in force, including unverified links and demo spend caps.

## The plan in one line

Build the coverage memo tool first because it forces the shared eval harness and document pipeline, then the invoice agent, which reuses both, then the ops dashboard. MVP for all three is about 35 focused days; with every stretch goal about 47.

## Comparison at a glance

| | 1. Coverage memo | 2. Ops dashboard | 3. Invoice agent |
| --- | --- | --- | --- |
| Fictional customer | Small policyholder-side law firm | City district public works office | Property management company's AP team |
| MVP effort | 9 days | 10 days | 11 days |
| Stretch effort | +4 days | +4 days | +4 days |
| AI depth | High: grounded generation, citation checks | Low to medium: anomaly rules, optional briefing | High: extraction, routing, evals, agent safety |
| Integration depth | Low: PDFs only | High: five public feeds plus messy customer files | Medium: email, PDFs, ERP-style ledger |
| Wow factor (plan author's judgment) | Medium-high: every claim is checkable | Medium: visual, but dashboards are common | High: visible end-to-end loop with a human in it |
| Biggest risk | Hand-labeling the gold set; form copyright | Scope creep into a BI product | Looks like a demo unless the exception cases are nasty |
| Main audience it signals to | AI labs, applied-AI startups | Palantir-style data-integration roles | Any FDE role that ships agents into operations |

Skills coverage: all three prove customer scoping, messy-data handling, deployment, and written tradeoffs. Only projects 1 and 3 prove LLM evals. Only project 2 proves multi-source data modeling and scheduled pipelines.

| Slice | Estimate |
| --- | --- |
| 3. Invoice agent | 11 days |
| 2. Ops dashboard | 10 days |
| 1. Coverage memo | 9 days |
| Shared foundations | 3 days |
| Portfolio wrap-up | 2 days |

## Recommended build order

A day is one focused working day directing AI coding agents. Roughly 35 days is 280 hours: about 14 weeks at 20 hours a week.

1. **Shared foundations (3 days).** Repo, CI, deploy skeleton, LLM client with cache and cost log, eval runner. Everything after this is faster.
2. **Project 1: Coverage memo (9 days).** Smallest surface and a clear accuracy story. It forces the eval harness and the citation-verification pattern into existence.
3. **Project 3: Invoice agent (11 days).** Reuses the LLM client, structured extraction, and eval runner. Adds human-in-the-loop, audit trail, and state machine work.
4. **Project 2: Ops dashboard (10 days).** Least AI-dependent, so it can run on weaker evenings. Reuses deploy, auth, and the UI shell. Swap it to second place if you target data-integration-heavy roles.
5. **Portfolio wrap-up (2 days).** Top-level README, demo videos, case studies cross-linked, one pass for broken links and secrets.

## Shared foundations

| Area | Recommendation | Why |
| --- | --- | --- |
| Repo | One public monorepo, `fde-portfolio`: `/projects/coverage-memo`, `/projects/ops-dashboard`, `/projects/ap-agent`, `/shared`, `/docs/case-studies` | Shared code stays shared; each project still gets its own README and demo link. Pin the three project folders in the profile README. |
| Language and tooling | Python 3.12 with `uv`, `ruff`, `pytest`; TypeScript with Next.js for UI; Docker per service; GitHub Actions | Agents are strong on this stack, and CI is cheap to set up once. |
| Deploy target | Fly.io (Docker plus a small Postgres or volume), or Cloud Run if you prefer. Pick one and use it for all three. | One deploy recipe to document and debug. Check current free-tier limits before committing. |
| Auth | Public demo is read-only on preloaded sample data with no login. Operator screens sit behind a magic-link or Cloudflare Access gate. Per-IP rate limit plus a global daily spend cap on any LLM call. | Keeps the demo open without letting strangers run up your API bill or upload real documents. |
| LLM client | Thin wrapper in `/shared/llm`: provider-agnostic interface, structured-output schemas, on-disk response cache keyed by hash of prompt plus model, token and cost log per call, recorded-fixture mode | CI and demos run offline and cheaply; you can state cost per memo, per invoice. |
| Eval harness | Small custom runner in `/shared/evals`: versioned JSONL golden sets, scorers as plain functions, results written to `evals/results/*.json` plus a markdown summary, CI fails on regression against a committed baseline. Optional: promptfoo or Inspect for comparison runs. | Evals are the main thing separating an FDE demo from a toy. Keep them file-based and reviewable in diffs. |
| Observability | Structured JSON logs, request ids, optional Langfuse tracing for LLM calls | Lets the case study show real traces, not screenshots of chat. |
| Synthetic data | A `/shared/synth` module with seeded generators | Reproducible: anyone can rebuild the same data from the repo. |
| Token and compute cost | Cheaper model for bulk and development, stronger model only for final generation and judged evals; cache parsed documents; keep gold sets at tens of cases, not thousands; log cost per run in every eval report | Sensible spend without hiding the numbers. |

## Project 3: Invoice intake agent

An accounts-payable workflow: invoices arrive by email as PDFs or images, get extracted, checked against purchase orders and the vendor master, and either posted to a ledger or routed to a human with a clear reason. Every step is logged and every behavior is evaluated.

### Engagement brief and success criteria

> Cedar Ridge Property Management runs twelve buildings with a two-person AP team. Vendor invoices land in a shared mailbox, get retyped into the accounting system, and are matched to purchase orders by memory. Duplicates and wrong prices slip through. They want the routine invoices handled automatically and the odd ones put in front of a person with the reason attached, and they will not accept an agent that quietly pays the wrong thing.
>
> — Fictional customer brief

| Customer cares about | How we measure it | Target |
| --- | --- | --- |
| Never auto-posts a bad invoice | Bad invoices that reached the ledger without review, on the injected-exception set | Zero |
| Extraction is right | Field-level exact match for vendor, invoice number, date, total, line items | Set after first baseline |
| Routine invoices flow through | Share of clean invoices auto-posted | Set after first baseline |
| Exceptions are explained | Reviewer can see which rule failed and the evidence in one screen | Every exception has a reason code |
| Auditable | Every decision reconstructable from the log: inputs, model and prompt version, rule results, human action | 100% of ledger entries traceable |
| Cost per invoice | Tokens and dollars logged per invoice | Reported |

### Data sources

| Source | Notes | URL |
| --- | --- | --- |
| FATURA invoice dataset (10,000 synthetic invoices, 50 layouts, annotated) | zenodo.org. Listed by search; the plan's script fetch got 403, so open it in a browser. | https://zenodo.org/records/10371464 |
| FATURA2 mirror on Hugging Face | huggingface.co. The plan says this opens. | https://huggingface.co/datasets/tasiam/FATURA2-invoices |
| FATURA paper | arxiv.org. Describes generation and that totals match line items. | https://arxiv.org/abs/2311.11856 |
| katanaml invoices-donut-data-v1 | huggingface.co. The plan says this opens. | https://huggingface.co/datasets/katanaml-org/invoices-donut-data-v1 |
| mychen76 invoices-and-receipts OCR dataset | huggingface.co. The plan says this opens. | https://huggingface.co/datasets/mychen76/invoices-and-receipts_ocr_v1 |
| Peppol BIS Billing 3.0 | docs.peppol.eu. Structured e-invoice example format for a stretch input. | https://docs.peppol.eu/poacc/billing/3.0/ |
| Beancount documentation | beancount.github.io. Plain-text double-entry ledger option. | https://beancount.github.io/docs/ |
| QuickBooks Online sandbox docs | developer.intuit.com. Stretch target for a real ERP post. | https://developer.intuit.com/app/developer/qbo/docs/develop/sandboxes |

- Invoice images and ground-truth fields come from FATURA (synthetic, annotated). Check each dataset's license on its own page before reuse.
- The vendor master, purchase orders, receipts, and chart of accounts are synthetic, generated so each FATURA invoice has a matching or deliberately mismatching PO.
- Injected exceptions with labels: price over PO, quantity over receipt, missing PO, unknown vendor, duplicate invoice, changed bank details, total that does not equal line sum, tax mismatch, and an invoice containing text that tries to instruct the agent.
- A small set of photographed or degraded copies for a robustness slice.

Do not commit the datasets. `scripts/download_datasets.py` lists them and can download into `data/raw/`, which is gitignored.

### Architecture and stack

```mermaid
flowchart LR
  inbox["Mailbox or drop folder<br/>PDF and image attachments"]
  intake["Intake<br/>Hash, dedupe, store original"]
  extract["Extract<br/>Vision LLM to a strict schema"]
  validate["Validate<br/>Vendor master, PO, receipt, math, duplicates"]
  decision{"Clean?"}
  post["Post to ledger<br/>Journal entry"]
  queue["Exception queue<br/>Reason, evidence, suggested action"]
  audit["Audit log<br/>Append-only events"]
  inbox --> intake --> extract --> validate --> decision
  decision -->|yes| post
  decision -->|no| queue
  queue -->|human approves| post
  post -.-> audit
  queue -.-> audit
```

| Piece | Choice |
| --- | --- |
| Core rule | The model extracts and explains. Deterministic code decides whether an invoice posts. The model can never approve or change a rule result. |
| Workflow | Postgres-backed state machine with explicit states and idempotent steps for the MVP. Temporal as a stretch if you want to show durable human-wait steps. |
| Extraction | Vision-capable model with schema-constrained output, per-field confidence plus a cross-check that line items sum to the total. |
| Ledger | Double-entry tables in Postgres or a Beancount file. Balanced-entry check on every post. |
| Review UI | Next.js queue with original image beside extracted fields, failed rules highlighted, approve, edit, or reject. |
| Email in | Drop folder for the MVP. IMAP polling of a throwaway mailbox as a stretch. |

### Hard parts

| Problem | Approach |
| --- | --- |
| Silent wrong extraction | Schema validation, arithmetic cross-checks, vendor and PO lookups as independent evidence. Low-confidence or inconsistent fields force review. |
| Prompt injection through invoice text | Treat invoice content as data. The model has no tool that posts or approves. Include injection cases in the exception set and report results. |
| Duplicates and fraud patterns | Hash of file plus normalized vendor, number, amount, and date key. Flag changed bank details against the vendor master as a hard stop. |
| Idempotency and retries | Step results keyed by document hash and step version. A retry never double-posts. Unique constraint on ledger source reference. |
| Human-in-the-loop that people use | Queue sorted by reason, one-screen evidence, suggested action. Reviewer edits recorded as gold-set candidates. |
| Audit trail | Append-only event table with hash chaining. Each event stores inputs, rule outputs, model and prompt version, actor, and timestamp. |
| PII and secrets | Synthetic data only. Secrets in environment. Redact bank details in logs. Least-privilege database roles. |
| Evals | Extraction exact match on a held-out FATURA slice. Decision accuracy and escaped-bad-invoice count on the exception set. Reviewer-queue rate on clean invoices. Cost and latency per invoice. CI gate on regressions. |

### MVP, stretch, and milestones

**MVP cut**

- Drop-folder intake with hash dedupe
- Schema-constrained extraction
- Six validation rules: vendor, PO, quantity, price, math, duplicate
- Exception queue with reasons and approve, edit, reject
- Double-entry ledger post
- Audit log and eval report with CI gate

**Stretch goals (+4 days)**

- Real inbound email via IMAP (0.5 day)
- Post to a QuickBooks sandbox (1.5 days)
- Bank-detail change and look-alike vendor detection (1 day)
- Temporal for durable waits and retries (1 day)

| Milestone | Deliverable | Days |
| --- | --- | --- |
| M0 Synthetic back office | Vendor master, POs, receipts, injected labeled exceptions, FATURA subset | 2 |
| M1 Intake and extraction | Dedupe, storage, schema extraction, extraction evals | 2 |
| M2 Validation engine | Rules with reason codes, decision logic, exception-set evals | 2 |
| M3 Review and audit | Queue UI, state machine, audit log | 2 |
| M4 Ledger | Journal posting, balance and idempotency checks | 1 |
| M5 Evals and deploy | CI gate, hosted demo, cost report | 1 |
| M6 Case study | Write-up, 2–3 minute demo video | 1 |

MVP effort for this project is 11 days. Stretch adds about 4.

### Demo script

1. **0:00 Drop a batch of invoices.** Mix of clean, wrong-price, duplicate, and one with an injected instruction.
2. **0:30 Clean ones post.** Show the journal entry and the audit trail for one.
3. **1:00 Exceptions queue.** Reason codes with the PO line beside the invoice line.
4. **1:40 Human decision.** Approve one, reject one. Both appear in the audit log.
5. **2:15 Eval report.** Extraction accuracy, escaped bad invoices, cost per invoice.

### Case-study outline

1. Problem: retyping, memory-based matching, duplicates getting paid.
2. Approach: model extracts, rules decide, humans resolve exceptions, everything is logged.
3. Tradeoffs: automation rate versus risk, vision model versus OCR plus parser, workflow engine versus state machine.
4. Results: extraction accuracy, escaped-bad-invoice count, auto-post rate, cost per invoice.
5. What I would do next: real ERP connector, vendor onboarding, approval limits by role.

### FDE skills proven

Agent design with hard safety boundaries, human-in-the-loop, evals as a release gate, auditability, ERP-style integration, and adversarial thinking (the injected-instruction case is part of the exception set, not an afterthought).

## How to present the portfolio

| Piece | What it contains |
| --- | --- |
| Top-level README | One paragraph on who you are, three project cards with a screenshot, live link, 2–3 minute video and case-study link, then how to run each locally in one command. |
| Project README | The engagement brief first, then the demo, architecture diagram, eval table, known limits, and a section titled what I would do with a real customer. |
| Demo video | 2–3 minutes each, follows the demo scripts above, voiceover in your voice, no slides. Keep a recorded fallback in case the live demo is down. |
| Case study | 1 to 2 pages: problem, approach, tradeoffs, results with real numbers, failure gallery. Host it as markdown in the repo and optionally on GitHub Pages. |
| Evidence | Commit eval reports and cost logs. Show failures honestly; that reads as judgment, not weakness. |
| Hygiene | No employer names, code, or data. Synthetic or public data only. License file. Secrets scan before the first public push. |

The project README in this repo is still the foundations version. The case-study shape and the "what I would do with a real customer" section land at M6, when there are real numbers to report.

## Assumptions and open risks

- Effort figures are estimates for one experienced engineer directing coding agents; expect plus or minus 40 percent. None of the targets above are measured yet.
- Texas, California, Maine, and the FATURA Zenodo links could not be fetched by script from the plan author's machine on 5 Dec 2026; they are listed because search surfaced them. Open them in a browser before building on them. Texas, California, and Maine are coverage-memo sources (project 1), not inputs to this repo.
- ISO form copyright (project 1): link to regulator-hosted copies, do not redistribute, and keep a short note in that repo.
- Public demo cost and abuse: keep uploads off or sample-only, cap spend, and use recorded-fixture mode for CI.
- Check your employment agreement for any outside-work or IP clause before publishing, even though no day-job code or data is involved.
- Public API terms and limits (Open-Meteo, Socrata, NWS) can change; read each before relying on a scheduled load. Those feeds belong to the ops dashboard, not this repo.

### Recheck on 6 Dec 2026

Checked from the environment that bootstrapped this repo. This does not retire the caveats above.

| Link | What came back |
| --- | --- |
| FATURA Zenodo record and API | HTTP 200. License in the API metadata is `cc-by-4.0`. File `FATURA2.zip`, 690,717,658 bytes, md5 `4c9404462f22c5241eb1a290a02eb2a2` as published by Zenodo. The zip was not downloaded, so that md5 was not recomputed here. |
| FATURA paper | HTTP 200. The text says the generator checks that the invoice total matches the sum of the product amounts. |
| FATURA2 on Hugging Face | Page opened. Hub metadata license `cc-by-4.0`. About 343 MB, 10,000 rows. |
| katanaml invoices-donut-data-v1 | Page opened. Hub metadata license `mit`. |
| mychen76 invoices-and-receipts OCR v1 | Page opened. Hub metadata has no license field. The download script refuses this source until a license is confirmed on the card. |
| Peppol BIS Billing 3.0 | HTTP 200. The docs index rendered (May 2026 release in the fetched page). |
| Beancount documentation | HTTP 200. The manual home page rendered. |
| QuickBooks Online sandbox docs | HTTP 200, title "Intuit Developer". The article body is client-rendered and was not readable from a plain fetch, so the sandbox instructions are still unverified. |
| Fly.io and Cloud Run free tiers | Not rechecked. Confirm before the hosted demo. |

Dataset licenses still need a read of the dataset card before any reuse beyond a local download. CC-BY 4.0 requires attribution.
