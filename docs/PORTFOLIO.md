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
