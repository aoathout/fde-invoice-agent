# FDE portfolio

Three self-contained projects that show forward-deployed engineering: scope a fictional customer's problem, handle messy inputs, put a safety or quality bar in front of the model, and write down the tradeoffs. Effort figures in the scoping plan are estimates, not measurements.

| Project | Customer | Repo | What it proves on its own |
| --- | --- | --- | --- |
| 1. Coverage memo | Marlow Coverage Law, a four-attorney policyholder-side firm | [fde-coverage-memo](https://github.com/aoathout/fde-coverage-memo) | Grounded generation and citation checks |
| 2. Ops dashboard | Northgate District Public Works | [fde-ops-dashboard](https://github.com/aoathout/fde-ops-dashboard) | Multi-source data modeling and scheduled pipelines |
| 3. Invoice intake | Cedar Ridge Property Management's AP team | [fde-invoice-agent](https://github.com/aoathout/fde-invoice-agent) (this repo) | Agent safety, human review, evals as a release gate |

All three show customer scoping, messy data, deployment, and written tradeoffs. Projects 1 and 3 carry the LLM eval harness. Project 2 carries the integration and pipeline work.

Recommended build order from the scoping plan: shared foundations, then the coverage memo (it forces the eval harness and document pipeline), then this invoice agent (it reuses both and adds review, audit, and a state machine), then the ops dashboard. The dashboard can move earlier if the target role is data integration. Portfolio wrap-up is a top-level README, demo videos, cross-linked case studies, and a pass for broken links and secrets.

This invoice repo's full plan, including the shared sections, is [PLAN.md](./PLAN.md). Stack choices that the plan left open are in [DECISIONS.md](./DECISIONS.md).

## What the invoice agent shows

Cedar Ridge's two-person AP team retypes vendor invoices and matches them to purchase orders from memory. The MVP is the loop they asked for, on synthetic buildings (The Cedar, Ridge Court, Maple House) and authored invoices:

- A fixture model extracts a strict schema. Recorded responses are in the repo, so the demo runs with no API key. OpenAI and Anthropic are called only when a key and a spend cap are set. The default cap is zero.
- Deterministic rules decide. The model cannot post or waive a rule. Clean invoices become a balanced journal entry (expense debit, accounts-payable credit). Price, quantity, math, missing PO, unknown vendor, duplicates, ungrounded fields, and instruction-like invoice text stop in a review queue with the purchase-order line beside the invoice line.
- A person approves, edits, or rejects. Both the automatic decision and the human action are on a hash-chained audit log. A second drop of the same file does not post twice.
- The offline gold set is 10 synthetic invoices. **89 of 90** fields match exactly. **10 of 10** automatic decisions match. **0** bad invoices auto-posted. The one field miss is an invoice date the recorded extractor invented; the grounding check kept it out of the ledger.

That is the forward-deployed story for an operations role: the customer's fear is a quiet wrong payment, so the safety boundary is code, the exception path is a screen a person will actually use, and the release gate is a diffable eval rather than a demo that only shows the happy path.
