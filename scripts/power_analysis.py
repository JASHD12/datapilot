"""Sample sizes for an online test of a review queue. Design arithmetic, not a result.

Two arms review the same share of eligible orders with the same intervention; only the
ranking differs (control: shortest promise, treatment: the model). The estimand is the
intention-to-treat difference in late rate over all eligible orders of the randomized
seller-week clusters. A second analysis restricts to the union set: orders that at least
one of the two rankings would list. Both scores exist for every order in both arms, so
that set is fixed before treatment.

The late rate among *reviewed* orders is not used: the arms review different orders, so a
better ranking alone raises it even when reviews prevent nothing. `simulate()` shows this
with zero prevention.

The baseline late rate is the published v1 holdout figure (674 of 19,294). Queue
precisions, prevention, all list overlaps but the first, intra-cluster correlations and covariate
correlations are assumptions, labelled as such in the output. See docs/EXPERIMENT_DESIGN.md.

  python scripts/power_analysis.py            # writes docs/benchmarks/power-analysis.json
  python scripts/power_analysis.py --check
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "benchmarks" / "power-analysis.json"

BASE_LATE, BASE_N = 674, 19_294
ALPHA, POWER = 0.05, 0.80
REVIEW_SHARES = (0.02, 0.05)
# (control precision q_A, treatment precision q_B): late share among each arm's listed orders.
PRECISIONS = ((0.10, 0.15), (0.10, 0.20), (0.15, 0.25))
PREVENTION = (0.10, 0.20, 0.30)  # Share of reviewed late orders the intervention turns on time.
REPORT = ROOT / "training" / "reports" / "delivery-v2.json"
# Share of one list that the other also contains. The first value is measured on the full holdout at 5 %:
# shortest promise against the candidate that caught the most late orders. The others are assumptions.
MEASURED_OVERLAP = json.loads(REPORT.read_text())["list_overlap_with_shortest_promise_at_5pct"]["logit_full"]
OVERLAPS = (MEASURED_OVERLAP, 0.3, 0.5, 0.7)
ICCS = (0.005, 0.02, 0.05)
ORDERS_PER_SELLER_WEEK = 10
COVARIATE_RHO = (0.0, 0.5)
# O'Brien-Fleming, 4 equally spaced looks, two-sided alpha 0.05, power 0.80:
# maximum-sample inflation over a fixed design (Jennison & Turnbull, 2000, Table 2.3).
OBF_INFLATION_4_LOOKS = 1.024

SEED = 20261217
REPLICATIONS = 200
SIM_CLUSTERS, SIM_CLUSTER_SIZE, SIM_SHARE = 3000, ORDERS_PER_SELLER_WEEK, 0.05


def per_arm(p0: float, p1: float) -> int:
    """Two-sided two-proportion z-test, equal arms, pooled variance under the null."""
    z_a, z_b = norm.ppf(1 - ALPHA / 2), norm.ppf(POWER)
    pbar = (p0 + p1) / 2
    num = z_a * math.sqrt(2 * pbar * (1 - pbar)) + z_b * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))
    return math.ceil(num**2 / (p0 - p1) ** 2)


def design_effect(orders_per_cluster: float, icc: float) -> float:
    return 1 + max(0.0, orders_per_cluster - 1) * icc


def adjusted(n: int, orders_per_cluster: float) -> list[dict]:
    """Inflate an unclustered size by the cluster design effect and the sequential looks; CUPED shrinks it."""
    return [
        {
            "icc": icc,
            "covariate_rho": rho,
            "design_effect": round(design_effect(orders_per_cluster, icc), 4),
            "n": math.ceil(n * design_effect(orders_per_cluster, icc) * (1 - rho**2) * OBF_INFLATION_4_LOOKS),
        }
        for icc in ICCS
        for rho in COVARIATE_RHO
    ]


def itt_effect(p0: float, share: float, q_a: float, q_b: float, r: float) -> tuple[float, float]:
    """Late rate over all eligible orders in each arm. Each arm prevents share * q * r of them."""
    return p0 - share * q_a * r, p0 - share * q_b * r


def union_effect(share: float, q_a: float, q_b: float, r: float, overlap: float) -> tuple[float, float, float]:
    """Late rates inside the union of both lists, which holds share * (2 - overlap) of eligible orders.

    The overlap's late share is assumed equal to the better list's precision (q_b), so the
    union's late rate is (q_a + q_b * (1 - overlap)) / (2 - overlap) before any review.
    """
    size = 2 - overlap
    base = (q_a + q_b * (1 - overlap)) / size
    return base, base - q_a * r / size, base - q_b * r / size


def build_itt(p0: float) -> list[dict]:
    rows = []
    for share in REVIEW_SHARES:
        for q_a, q_b in PRECISIONS:
            for r in PREVENTION:
                control, treatment = itt_effect(p0, share, q_a, q_b, r)
                n = per_arm(control, treatment)
                rows.append(
                    {
                        "review_share": share,
                        "precision_control": q_a,
                        "precision_treatment": q_b,
                        "prevention": r,
                        "late_rate_control": round(control, 6),
                        "late_rate_treatment": round(treatment, 6),
                        "difference": round(treatment - control, 6),
                        "eligible_orders_per_arm_unclustered": n,
                        "eligible_orders_per_arm": adjusted(n, ORDERS_PER_SELLER_WEEK),
                    }
                )
    return rows


def build_union() -> list[dict]:
    rows = []
    for share in REVIEW_SHARES:
        for q_a, q_b in PRECISIONS:
            for r in PREVENTION:
                for overlap in OVERLAPS:
                    base, control, treatment = union_effect(share, q_a, q_b, r, overlap)
                    n = per_arm(control, treatment)
                    union_share = share * (2 - overlap)
                    rows.append(
                        {
                            "review_share": share,
                            "precision_control": q_a,
                            "precision_treatment": q_b,
                            "prevention": r,
                            "overlap": overlap,
                            "union_share_of_eligible": round(union_share, 4),
                            "late_rate_in_union_without_review": round(base, 6),
                            "late_rate_control": round(control, 6),
                            "late_rate_treatment": round(treatment, 6),
                            "union_orders_per_arm_unclustered": n,
                            # Clusters are thinner inside the union: about m * union_share orders each.
                            "eligible_orders_per_arm": [
                                {**row, "n": math.ceil(row["n"] / union_share)}
                                for row in adjusted(n, ORDERS_PER_SELLER_WEEK * union_share)
                            ],
                        }
                    )
    return rows


def interval(values: np.ndarray) -> list[float]:
    return [round(float(v), 5) for v in np.percentile(values, [2.5, 97.5])]


def simulate(prevention: float = 0.0, replications: int = REPLICATIONS, seed: int = SEED) -> dict:
    """Seeded two-arm test with seller-week clusters and two rankings of different quality.

    Each replication draws orders, randomizes clusters to the arms, lists the top SIM_SHARE of
    orders by each arm's score and turns a share `prevention` of listed late orders on time.
    Returns the mean and 2.5-97.5 % range across replications of each treatment-minus-control
    difference.
    """
    rng = np.random.default_rng(seed)
    n = SIM_CLUSTERS * SIM_CLUSTER_SIZE
    cluster = np.repeat(np.arange(SIM_CLUSTERS), SIM_CLUSTER_SIZE)
    out: dict[str, list[float]] = {
        "reviewed_orders": [],
        "itt": [],
        "union": [],
        "precision_gap": [],
        "late_rate": [],
        "overlap": [],
    }
    for _ in range(replications):
        seller = rng.normal(0, 0.5, SIM_CLUSTERS)[cluster]
        risk = rng.normal(0, 1, n)
        late = rng.random(n) < 1 / (1 + np.exp(-(-4.0 + seller + 1.3 * risk)))
        weak = 0.4 * risk + rng.normal(0, 1, n)  # Control ranking, e.g. shortest promise.
        strong = risk + rng.normal(0, 0.6, n)  # Treatment ranking, e.g. the model.
        listed_a = weak >= np.quantile(weak, 1 - SIM_SHARE)
        listed_b = strong >= np.quantile(strong, 1 - SIM_SHARE)
        union = listed_a | listed_b  # Known for every order in both arms, before treatment.
        treated = (rng.random(SIM_CLUSTERS) < 0.5)[cluster]
        reviewed = np.where(treated, listed_b, listed_a)
        outcome = late & ~(reviewed & (rng.random(n) < prevention))

        def gap(mask: np.ndarray) -> float:
            return float(outcome[mask & treated].mean() - outcome[mask & ~treated].mean())

        out["reviewed_orders"].append(gap(reviewed))
        out["itt"].append(gap(np.ones(n, dtype=bool)))
        out["union"].append(gap(union))
        out["precision_gap"].append(float(late[listed_b].mean() - late[listed_a].mean()))
        out["late_rate"].append(float(late.mean()))
        out["overlap"].append(float((listed_a & listed_b).sum() / listed_a.sum()))
    return {
        "prevention": prevention,
        "replications": replications,
        "seed": seed,
        "orders": n,
        "review_share": SIM_SHARE,
        **{
            name: {"mean": round(float(np.mean(values)), 5), "range_95": interval(np.array(values))}
            for name, values in out.items()
        },
    }


def build() -> dict:
    p0 = BASE_LATE / BASE_N
    return {
        "schema_version": 2,
        "kind": "design arithmetic and a seeded simulation; assumptions, not measurements",
        "estimand": "Intention-to-treat difference in late rate over all eligible orders of randomized seller-week clusters",
        "baseline": {
            "late": BASE_LATE,
            "orders": BASE_N,
            "rate": round(p0, 5),
            "source": "v1 holdout, docs/BENCHMARKS.md",
        },
        "alpha_two_sided": ALPHA,
        "power": POWER,
        "assumed": {
            "review_share": list(REVIEW_SHARES),
            "precision_control_treatment": [list(p) for p in PRECISIONS],
            "prevention": list(PREVENTION),
            "overlap": list(OVERLAPS),
            "overlap_measured": {"value": MEASURED_OVERLAP, "source": "training/reports/delivery-v2.json, 5 % capacity"},
            "overlap_late_share": "equal to the treatment list's precision",
            "orders_per_seller_week": ORDERS_PER_SELLER_WEEK,
            "icc": list(ICCS),
            "covariate_rho": list(COVARIATE_RHO),
            "sequential": "O'Brien-Fleming, 4 looks, inflation 1.024",
        },
        "itt": build_itt(p0),
        "union_set": build_union(),
        "simulation": {
            "note": "Seeded; synthetic orders, not Olist data. Shows which metric moves without any prevention.",
            "no_prevention": simulate(0.0),
            "with_prevention": simulate(0.5),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    report = build()
    if args.check:
        if json.loads(OUT.read_text()) != report:
            raise SystemExit("power-analysis.json is stale.")
        return
    OUT.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"itt_rows": len(report["itt"]), "union_rows": len(report["union_set"])}))


if __name__ == "__main__":
    main()
