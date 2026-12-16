# How to test a review queue in production · design note

**This is a design, not a result.** No experiment has been run. The numbers below are sample-size arithmetic from `scripts/power_analysis.py` ([JSON](benchmarks/power-analysis.json)). Their only measured input is the v1 holdout late rate (674 of 19,294 orders, 3.49 %). Every other input is an assumption, listed as one.

## Why the offline result is not enough

The offline study ([protocol](EXPERIMENT_PROTOCOL.md)) answers which ranking would have *listed* the most late orders. It cannot say whether reviewing them *prevents* lateness. Prevention depends on the intervention (contact the seller, upgrade the carrier, warn the customer), on reviewer behaviour, and on how sellers react. A ranking that finds more late orders may still not change outcomes if those orders cannot be helped. Only a randomized test answers that.

## Proposed test

| Choice | Proposal | Why |
|---|---|---|
| Arms | Control: today's queue (shortest promise). Treatment: model queue. Same capacity, same intervention | Isolates the ranking; capacity and intervention stay fixed |
| Unit | Seller-week clusters | Reviewers contacting a seller affects that seller's other orders; order-level randomization would leak |
| Primary metric | Late rate among **reviewed** orders | The queue can only change reviewed orders, so a platform-wide metric dilutes the effect by the review share (below) |
| Secondary | Late orders caught per reviewer hour; platform late rate | The first is the operational value; the second confirms nothing got worse elsewhere |
| Guardrails | Review time per order, false alarms per reviewer, customer contact rate, seller complaints | A ranking that floods reviewers with unhelpful orders must fail even if the primary metric moves |
| Labels | Read each order's outcome only after `outcome_available_date`; analyse a week only once its last label has arrived | Same label-availability rule as the offline split |
| Stopping | O'Brien–Fleming boundaries, 4 equally spaced looks | Allows an early stop for harm without inflating false positives |
| Variance reduction | CUPED with each seller's pre-period late rate | Seller history explains part of lateness; ρ is unknown until measured |

## Sample sizes (α = 0.05 two-sided, power 0.80)

**On reviewed orders**, comparing late rates inside the two queues:

| Late rate in control queue | Relative reduction | Reviewed orders per arm |
|---:|---:|---:|
| 10 % | 10 % | 13,495 |
| 10 % | 20 % | 3,213 |
| 20 % | 10 % | 6,039 |
| 20 % | 20 % | 1,447 |

These are before the cluster design effect. With seller-week clusters of about 10 orders and an intra-cluster correlation of 0.02, multiply by 1.18.

**On the whole platform**, with 5 % of orders reviewed at 20 % queue precision, a 20 % reduction among reviewed late orders moves the platform late rate from 3.49 % to 3.29 %. Detecting that needs about 155,000 orders per arm with clustering and sequential looks (117,000 if seller history gives ρ = 0.5). At 2 % review share the same effect needs about 990,000 per arm. This is why the primary metric is on reviewed orders.

## Assumptions to replace with measurements

- Queue precision of 10–20 % at the chosen capacity. The offline study will estimate this; the online control arm measures it.
- Intra-cluster correlation of 0.005–0.05 per seller-week, and about 10 orders per seller-week. Measure from historical data before launch.
- Correlation ρ between a seller's pre-period and test-period late rate of 0–0.5.
- The sequential inflation factor of 1.024 is the tabulated value for O'Brien–Fleming with four looks (Jennison and Turnbull, 2000).

## What would change the plan

- If reviewers can act on only some late orders (for example, those not yet shipped), restrict the primary metric to actionable orders and recompute.
- If the intervention has spillover across sellers on the same route or carrier, randomize by route-week instead and accept the larger design effect.
- If the control queue's precision is far below 10 %, the test needs more reviewed orders than the table shows; run a pilot first to measure it.
