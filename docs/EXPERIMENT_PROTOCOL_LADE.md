# Does the simple rule hold elsewhere? · protocol for LaDe-P

**Version 1, declared on 2026-12-31, before any ranking or model was scored on this data.** A later change is a new version and says what changed and why. The result goes in `docs/BENCHMARKS.md` and `training/reports/pickup-lade-v1.json`, whatever it is.

## Question

On Olist, sorting by the shortest promise caught more late orders than every model we trained. Does a simple deadline rule also beat trained models in another country, another business and at a larger scale?

This tests the idea on a different task (a courier picks up a parcel within a time window). It is not a repeat of the Olist experiment, and the two datasets are never mixed.

## Data

- [LaDe-P](https://huggingface.co/datasets/Cainiao-AI/LaDe-P) by Cainiao: 6,136,147 parcel pickups in five Chinese cities, May to October 2022 ([paper](https://arxiv.org/abs/2306.10675)). Revision `f1ddd8dd163028dd5a8ab7d7c83b198ebd2f2167`; the script refuses files with another SHA-256.
- The dataset page names Apache-2.0, the paper CC BY-NC 4.0. This project follows the stricter one: non-commercial, with credit, and only totals are published. No rows, courier ids or coordinates enter the repository or the site.
- Timestamps carry no year. They are read as 2022, the year in the authors' code repository.
- Rows with a missing or unreadable time, a window that ends before it starts, or a pickup before acceptance are dropped and counted.

**What was looked at before this protocol.** Only pickups accepted in the first 60 % of the data (before 24 August, 07:55): 3,681,496 rows, no missing times, 97 % with a two-hour window, and 2.1 % late among the jobs on the lists defined below. No ranking was tried. For the rest of the period only acceptance times were read, to find the 60 % mark.

## Task

- **Late:** `pickup_time` after `time_window_end`.
- **Lists.** At the end of each clock hour, one list per city: the jobs accepted in that hour that are not picked up yet and whose window has not ended. Every job is on one list at most. Jobs that never reach a list are counted and reported.
- **Checks.** On each list a dispatcher can check 5 % of the jobs, rounded to the nearest whole number (half rounds up). A list too short for one check gets none. Also reported at 1 %, 2 % and 10 %.

## Split

The cut is the 80 % point of all acceptance times, rounded down to the hour. Lists of hours before the cut are for training, later ones are the test period. A training job counts only if it was picked up before the cut. The test period is scored once, on all its rows.

## Rankings

Baselines, highest first, ties in order of acceptance time and then job id:

1. Random (expected value, computed exactly).
2. **Least time left** until the window ends: the simple rule.
3. Most open jobs of the courier.

Candidates, all reported:

| Id | Model | Inputs |
|---|---|---|
| `logit_full` | Logistic regression, balanced class weight | All |
| `hgb_full` | `HistGradientBoostingClassifier` | All |
| `hgb_job_only` | The same | Job inputs only |

**Job inputs:** minutes left, window length, minutes until the window starts, hour, weekday, city, area type.
**History inputs, known strictly before the end of the hour:** the courier's open jobs, finished pickups, pickups in the last three hours and past late share; past late share of the region and of the area; late share of the city in the last seven days. Shares are smoothed as in `src/datapilot/features.py`. A pickup's lateness counts only after the pickup happened. `tests/test_lade.py` recomputes the inputs on data cut off at several times.

Courier, region and area ids are used only to compute these shares; they are not inputs. Coordinates are not used.

## Training

- Final models learn from 1,000,000 training jobs drawn at random (seed 42), or all if there are fewer. History inputs use every row.
- Boosting settings come from the Olist grid: `learning_rate` ∈ {0.05, 0.1}, `max_leaf_nodes` ∈ {15, 31}, `l2_regularization` ∈ {0, 1}, 50 to 300 iterations in steps of 50. They are chosen inside the training period with three expanding windows of equal numbers of jobs and the same label rule. Each fit uses at most 300,000 random jobs; each window is judged on 300 random lists. The choice maximises late jobs caught at 5 %, averaged over the windows; ties take fewer iterations.

## Main result and decision rule

- **Measure:** late jobs caught per 100 checks at 5 %, candidate minus least time left, on the test period.
- **Interval:** 95 %, paired block bootstrap over calendar days (2,000 resamples, seed 42, percentiles 2.5 and 97.5).
- A candidate **beats the simple rule** if the lower bound is above zero. The simple rule **beats a candidate** if the upper bound is below zero. Otherwise: "no difference shown".
- **"The simple rule holds"** is written only if it beats all three candidates. **"The simple rule does not hold"** is written if at least one candidate beats it. Anything else is written as "not settled".

There is no correction for the three comparisons. Results per city and at other capacities are descriptions, not tests.

## Known limits, stated in advance

- The regions and couriers were sampled by the publisher, and the data holds pickups that took place. Cancelled jobs are not visible.
- Who sets the window is not documented, and positions were blurred by the publisher.
- A list looks at each job once, at the end of its first hour. Real dispatchers look again later.
- Six months, one company. A check is not shown to prevent a delay.

## Reproduction

```bash
python scripts/train_pickup.py --data <folder with the five files>            # writes training/reports/pickup-lade-v1.json
python scripts/train_pickup.py --data <folder with the five files> --check    # reproduces it
```
