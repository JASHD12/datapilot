# How to test a review queue in production · design note

**This is a design, not a result.** No experiment has been run. The numbers below are sample-size arithmetic and a synthetic simulation from `scripts/power_analysis.py` ([JSON](benchmarks/power-analysis.json)). Their only measured input is the v1 holdout late rate (674 of 19,294 orders, 3.49 %). Every other input is an assumption, listed as one.

## Why the offline result is not enough

The offline study ([protocol](EXPERIMENT_PROTOCOL.md)) answers which ranking would have *listed* the most late orders. It cannot say whether reviewing them *prevents* lateness. Prevention depends on the intervention (contact the seller, upgrade the carrier, warn the customer), on reviewer behaviour, and on how sellers react. A ranking that finds more late orders may still not change outcomes if those orders cannot be helped. Only a randomized test answers that.

## Estimand

**The intention-to-treat difference in late rate over all eligible orders of the randomized seller-week clusters**, treatment minus control. Both arms review the same share of orders with the same intervention; only the ranking that fills the queue differs. If reviews prevent a share *r* of the late orders they touch, the difference is *s* · *r* · (*q*<sub>B</sub> − *q*<sub>A</sub>), where *s* is the review share and *q*<sub>A</sub>, *q*<sub>B</sub> are the late shares of the two lists. It is zero when reviews prevent nothing, whatever the rankings find.

### Why not the late rate among reviewed orders

An earlier version of this note used the late rate among *reviewed* orders as the primary metric. That conditions on a variable the treatment changes: the two arms review different orders, chosen by different rankings. A ranking that lists more late orders shows a *higher* late rate among its reviewed orders even when reviews prevent nothing, so the comparison mixes ranking quality with prevention. Conditioning on a post-treatment variable can bias an experiment in either direction ([Montgomery, Nyhan and Torres, 2018](https://doi.org/10.1111/ajps.12357)).

The simulation below shows this. With zero prevention, the late rate among reviewed orders rises by about 10 points in the treatment arm. The intention-to-treat difference stays at zero.

### Second analysis: the union set

Over all orders the effect is diluted by the review share. To limit that, a second analysis restricts to the **union set**: orders that at least one of the two rankings would list at the chosen capacity. Both scores are computed for every order in both arms before any review, so membership does not depend on the arm. The set is fixed before treatment and the comparison stays randomized. The set holds *s* · (2 − *o*) of eligible orders, where *o* is the share of one list that the other also contains; inside it the difference is *r* · (*q*<sub>B</sub> − *q*<sub>A</sub>) / (2 − *o*).

This needs both scores logged for every eligible order in both arms, including orders nobody reviewed.

## Proposed test

| Choice | Proposal | Why |
|---|---|---|
| Arms | Control: today's queue (shortest promise). Treatment: model queue. Same capacity, same intervention | Isolates the ranking; capacity and intervention stay fixed |
| Unit | Seller-week clusters | Reviewers contacting a seller affects that seller's other orders; order-level randomization would leak |
| Primary | Late rate over all eligible orders (intention to treat) | Every order of a randomized cluster counts, so the arms stay comparable |
| Second analysis | Late rate over the union set | Fixed before treatment; less diluted than the primary |
| Secondary | Review yield (late orders among reviewed), reviewer time per order, false alarms per reviewer | Operational value. Descriptive only, because they condition on what each arm reviewed |
| Guardrails | Customer contact rate, seller complaints, platform late rate outside the eligible set | A ranking that floods reviewers with unhelpful orders must fail even if the primary moves |
| Labels | Read each order's outcome only after `outcome_available_date`; analyse a week only once its last label has arrived | Same label-availability rule as the offline split |
| Stopping | O'Brien–Fleming boundaries, 4 equally spaced looks | Allows an early stop for harm without inflating false positives |
| Variance reduction | CUPED with each seller's pre-period late rate | Seller history explains part of lateness; ρ is unknown until measured |

The design compares two rankings. It does not estimate the effect of reviewing at all; that needs a third arm without reviews.

## Sample sizes (α = 0.05 two-sided, power 0.80)

Eligible orders per arm, after the cluster design effect (seller-weeks of about 10 orders, intra-cluster correlation 0.02) and the sequential inflation. The prevention share is 20 %, and the overlap for the union set is 0.5. The bracket shows the size with CUPED at ρ = 0.5.

| Review share | Precision control → treatment | Primary (all eligible orders) | Union set |
|---:|---:|---:|---:|
| 5 % | 10 % → 15 % | 2,469,515 (1,852,137) | 434,000 (325,507) |
| 5 % | 10 % → 20 % | 612,955 (459,716) | 121,134 (90,854) |
| 5 % | 15 % → 25 % | 604,100 (453,075) | 159,280 (119,467) |
| 2 % | 10 % → 20 % | 3,930,433 (2,947,825) | 302,834 (227,134) |

- **Prevention matters most.** At 5 % review share and 10 % → 20 % precision, the primary needs 2,504,877 orders per arm at 10 % prevention and 266,520 at 30 %.
- **Overlap.** The more the two lists agree, the smaller the union set and the larger its effect: 147,930 orders per arm at overlap 0.3, 94,031 at 0.7. On the full holdout at 5 % capacity, shortest promise and the best candidate (`logit_full`) share only **1 %** of their lists, so the union set is almost twice one list: 186,339 orders per arm for 10 % → 20 % precision. The table above keeps the assumed 0.5.
- **Clustering in the union set.** A seller-week holds fewer than one union-set order on average, so the design effect there is close to 1. That is optimistic if listed orders concentrate in a few sellers; measure the clustering of listed orders before launch.

All rows, including other correlations and review shares, are in the [JSON](benchmarks/power-analysis.json).

## Simulation: which metric moves when nothing is prevented

`simulate()` draws 30,000 synthetic orders in 3,000 seller-week clusters (late rate about 4 %), randomizes clusters to the arms and lists the top 5 % by each arm's ranking. The treatment ranking is built to find more late orders. Results are the mean and 2.5–97.5 % range over 200 seeded replications; the data is synthetic, not Olist.

| Treatment minus control | No prevention | 50 % prevention |
|---|---:|---:|
| Late share among each arm's listed orders | +0.103 | +0.103 |
| Late rate among reviewed orders (old metric) | **+0.104** (0.071 to 0.140) | +0.051 (0.026 to 0.075) |
| Late rate over all orders (primary) | **+0.0001** (−0.0049 to 0.0043) | −0.0026 (−0.0076 to 0.0020) |
| Late rate over the union set | **+0.001** (−0.024 to 0.023) | −0.027 (−0.048 to −0.006) |

Without prevention, the old metric moves by as much as the precision gap; the primary and the union analysis do not move. With prevention, the old metric still points the wrong way: the better ranking looks worse. The primary matches the formula *s* · *r* · (*q*<sub>B</sub> − *q*<sub>A</sub>) = 0.05 · 0.5 · 0.103 ≈ 0.0026. `tests/test_experiment_scripts.py` runs both cases.

## Assumptions to replace with measurements

- Queue precision of 10–25 % at the chosen capacity. The offline study will estimate this; the control arm measures it online.
- Prevention share of 10–30 % among reviewed late orders. Unknown until a pilot.
- A late share in the overlap equal to the better list's precision. The overlap itself is measured (1 %, see above).
- The better list. Offline, no model beat shortest promise, so a test with a model as treatment has no measured gain to size it by.
- Intra-cluster correlation of 0.005–0.05 per seller-week, and about 10 orders per seller-week. Measure from historical data before launch.
- Correlation ρ between a seller's pre-period and test-period late rate of 0–0.5.
- The sequential inflation factor of 1.024 is the tabulated value for O'Brien–Fleming with four looks (Jennison and Turnbull, 2000).

## What would change the plan

- If reviewers can act on only some late orders (for example, those not yet shipped), restrict eligibility to actionable orders and recompute.
- If the intervention has spillover across sellers on the same route or carrier, randomize by route-week instead and accept the larger design effect.
- If the required size is out of reach, the test can still answer whether reviewing helps at all with a third arm without reviews; the ranking comparison then waits.
