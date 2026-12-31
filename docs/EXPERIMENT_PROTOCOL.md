# Delivery model v2 · experiment protocol

**Version 2.1 (2026-12-31).** Adds one secondary analysis, [review queues per day](#secondary-analysis-review-queues-per-day), before the pinned archive has been scored. The question, primary metric, candidates, validation and decision rule are unchanged.

**Status:** declared before any v2 result. This file is committed before `scripts/train_delivery.py` has produced a result on the pinned archive. Any later change to it is a new protocol version and must say what changed and why. Results, when they exist, go in `docs/BENCHMARKS.md` (v2 section) and `training/reports/delivery-v2.json`.

## Question

A reviewer can inspect a fixed number of new orders. Which ranking surfaces the most orders that will be delivered late? The v1 study found that, in a 400-row sample with 11 late orders, sorting by shortest promise found 6 late orders at 40 reviews and the four-input logistic model found 1. v2 tests whether richer point-in-time features change that on the full holdout.

## Data

- Olist public archive, SHA-256 `967e41e04fc306fe604e2a693f488995a8b41e5047418f8a5c8e4abd6deca784`. The script refuses any other archive unless run with `--dry-run`, and a dry run writes nothing under `training/` or `frontend/`.
- Cohort: `olist.load_olist_zip` unchanged (delivered orders with valid dates and items).
- Split: the existing chronological split in `ml._split`: the first 80 % of purchases by time form the training period, the rest the holdout. Training labels must have become available before the cutoff; pending labels are purged. The v1 numbers were 75,128 training orders and 19,294 holdout orders with 674 late.
- Features: `src/datapilot/features.py`. Every feature is registered with when it becomes known. History features use only outcomes delivered strictly before the purchase. `tests/test_features.py` recomputes features on data truncated at several times and requires identical values.

## Primary metric

**Late orders caught in the top k**, ranking the holdout by score, at review capacities of **1 %, 2 %, 5 % and 10 %** of the holdout. Reported with precision at k, lift over random and a 95 % bootstrap interval (2,000 resamples of holdout orders, seed 42). Ties are broken by holdout order, as in v1.

Secondary: average precision; Brier score and a 10-bin reliability table for the calibrated probability; results by customer state, category, seller volume band and month.

## Baselines

1. Random ranking (expected value, computed exactly).
2. Shortest promise first (`promised_days` ascending).
3. Highest freight first.
4. The current public four-input logistic model (`PUBLIC_FEATURES`), refitted on the same training period.

## Candidates

Declared now. Only these touch the holdout, each once, and all are reported:

| Id | Model | Features |
|---|---|---|
| `logit_full` | Logistic regression, balanced class weight | All registered features |
| `hgb_full` | `HistGradientBoostingClassifier` (scikit-learn), fixed hyper-parameters below | All registered features |
| `hgb_order_time` | Same as `hgb_full` | Order-time features only (no history) |

`hgb_full` and `hgb_order_time` settings are chosen by expanding-window validation inside the training period (below) from this grid only: `learning_rate` ∈ {0.05, 0.1}, `max_leaf_nodes` ∈ {15, 31}, `l2_regularization` ∈ {0, 1}; 300 iterations with early stopping on the validation fold. The selection criterion is mean late orders caught at 5 % capacity across folds.

## Validation inside the training period

Three expanding windows. The training period is cut into four consecutive blocks by purchase time; fold *i* trains on blocks 1..*i* and validates on block *i*+1. Labels in a fold's training rows must have been available before the validation block starts (the same purge as `ml._split`). Calibration (Platt scaling) is fitted on out-of-fold predictions from these windows. Permutation importance is computed on the last validation block. No holdout row is used for any choice.

## Decision rule

- A candidate **beats** a baseline at a capacity when its lower 95 % bootstrap bound on the paired difference in late orders caught is above zero.
- The recommendation changes from shortest promise only if one candidate beats shortest promise at 5 % capacity. Otherwise the published recommendation stays shortest promise, and the candidate results are still published.
- If a candidate wins, the serving variant (D5) must use only visitor-entered inputs plus lookup tables frozen at the training cutoff; that variant is evaluated on the same holdout and reported separately.

## Delivery-days what-if

A quantile model (`HistGradientBoostingRegressor`, quantile loss) for delivery days at q = 0.80, 0.90 and 0.95, fitted on the training period. The holdout table reports, for each q, the share of orders delivered by the predicted quantile and the median difference between the predicted quantile and the recorded promise. This is a description of what a different promise policy would have stated. It is **not** a causal estimate: changing promises could change customer and seller behaviour.

## Secondary analysis: review queues per day

Declared on 2026-12-31, before the pinned archive was scored. **Labelled secondary: it cannot change the recommendation.**

*Why.* The primary metric ranks the whole holdout at once. A real reviewer cannot do that: each day only that day's orders are there to choose from.

- **Queue.** One per calendar day (`purchase_date`) from the first to the last day of the holdout. The review cut-off is the end of that day. The queue holds only orders bought that day; nothing is carried over to the next day.
- **Known at the cut-off.** The scores are those of the primary analysis. Their features use order-time values and outcomes delivered before the purchase, so all are known at the cut-off. No model is fitted again and no setting is chosen here.
- **Slots per day.** Fixed for all days: 5 % of the mean number of orders per calendar day of the training period (first to last purchase day, days without orders included), rounded, at least 1. All eligible orders bought before the holdout starts count, also those whose labels are purged from training. Holdout volume is not used.
- **Rankings.** Shortest promise, and the three candidates above. Within a day the highest score comes first; ties keep holdout order.
- **Reported for each ranking.** Orders reviewed, late orders caught and missed, precision over all reviewed orders, and the mean over days of each day's precision (days with at least one reviewed order). Reported once, because it is the same for all: days, slots per day, slots left unused because a day had fewer orders.
- **Comparison.** Each candidate minus shortest promise, in late orders caught per 100 reviewed orders. The 95 % interval is a paired block bootstrap over ISO weeks: whole weeks are drawn with replacement, 2,000 resamples, seed 42, percentiles 2.5 and 97.5. Weeks cut off at either end of the holdout stay as they are.
- **Reading it.** Three comparisons without a correction for multiple testing. An interval that contains zero is reported as "no difference shown". If this analysis disagrees with the primary one, both are published and the decision rule still uses only the primary one.

## Known biases, stated in advance

- The shortest-promise heuristic was first noticed on a sample of this same holdout. Comparing against it on the holdout favours the baseline, because it was selected after seeing holdout data.
- Delivered-only cohort: canceled and undelivered orders are missing, so the late rate is understated.
- The recorded promise dates have no version history; order-time availability of `promised_days` is assumed.
- Seller open backlog counts only orders that were eventually delivered, because undelivered orders are not in the cohort.
- One archive, one marketplace, 2016–2018. Nothing here says how current operations would behave.

## Reproduction

```bash
python scripts/train_delivery.py --zip <archive>            # writes training/reports/delivery-v2.json
python scripts/train_delivery.py --zip <archive> --check    # reproduces it
```
