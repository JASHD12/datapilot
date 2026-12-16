"""Sample sizes for an online test of a review queue. Design arithmetic, not a result.

The baseline late rate is the published v1 holdout figure (674 of 19,294).
Effect sizes, intra-cluster correlations and covariate correlations are
assumptions chosen to span plausible values; they are labelled as such in the
output. See docs/EXPERIMENT_DESIGN.md.

  python scripts/power_analysis.py            # writes docs/benchmarks/power-analysis.json
  python scripts/power_analysis.py --check
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from scipy.stats import norm

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "benchmarks" / "power-analysis.json"

BASE_LATE, BASE_N = 674, 19_294
ALPHA, POWER = 0.05, 0.80
RELATIVE_REDUCTIONS = (0.05, 0.10, 0.20, 0.30)
REVIEW_SHARES = (0.02, 0.05)
ICCS = (0.005, 0.02, 0.05)
ORDERS_PER_SELLER_WEEK = 10
COVARIATE_RHO = (0.0, 0.3, 0.5)
# O'Brien-Fleming, 4 equally spaced looks, two-sided alpha 0.05, power 0.80:
# maximum-sample inflation over a fixed design (Jennison & Turnbull, 2000, Table 2.3).
OBF_INFLATION_4_LOOKS = 1.024


def per_arm(p0: float, p1: float) -> int:
    """Two-sided two-proportion z-test, equal arms, pooled variance under the null."""
    z_a, z_b = norm.ppf(1 - ALPHA / 2), norm.ppf(POWER)
    pbar = (p0 + p1) / 2
    num = z_a * math.sqrt(2 * pbar * (1 - pbar)) + z_b * math.sqrt(p0 * (1 - p0) + p1 * (1 - p1))
    return math.ceil(num**2 / (p0 - p1) ** 2)


def build() -> dict:
    p0 = BASE_LATE / BASE_N
    rows = []
    for share in REVIEW_SHARES:
        for reduction in RELATIVE_REDUCTIONS:
            # A review can only change reviewed orders. If the new queue holds `share` of orders and catches
            # late orders at precision q, the platform-wide late rate moves by at most share * q * reduction.
            # We state the effect on the reviewed set and on the whole platform separately.
            for precision in (0.10, 0.20):
                diluted = p0 - share * precision * reduction
                n = per_arm(p0, diluted)
                for icc in ICCS:
                    deff = 1 + (ORDERS_PER_SELLER_WEEK - 1) * icc
                    for rho in COVARIATE_RHO:
                        rows.append(
                            {
                                "review_share": share,
                                "queue_precision": precision,
                                "relative_reduction_in_reviewed_late_orders": reduction,
                                "platform_late_rate_control": round(p0, 5),
                                "platform_late_rate_treatment": round(diluted, 5),
                                "orders_per_arm_unclustered": n,
                                "icc": icc,
                                "design_effect": round(deff, 3),
                                "covariate_rho": rho,
                                "orders_per_arm": math.ceil(n * deff * (1 - rho**2) * OBF_INFLATION_4_LOOKS),
                            }
                        )
    reviewed_set = [
        {
            "relative_reduction": r,
            "late_rate_among_reviewed_control": q,
            "reviewed_orders_per_arm": per_arm(q, q * (1 - r)),
        }
        for q in (0.10, 0.20)
        for r in RELATIVE_REDUCTIONS
    ]
    return {
        "schema_version": 1,
        "kind": "design arithmetic; assumptions, not measurements",
        "baseline": {
            "late": BASE_LATE,
            "orders": BASE_N,
            "rate": round(p0, 5),
            "source": "v1 holdout, docs/BENCHMARKS.md",
        },
        "alpha_two_sided": ALPHA,
        "power": POWER,
        "assumed": {
            "orders_per_seller_week": ORDERS_PER_SELLER_WEEK,
            "icc": list(ICCS),
            "covariate_rho": list(COVARIATE_RHO),
            "sequential": "O'Brien-Fleming, 4 looks, inflation 1.024",
        },
        "platform_metric": rows,
        "reviewed_orders_metric": reviewed_set,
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
    print(json.dumps({"rows": len(report["platform_metric"])}))


if __name__ == "__main__":
    main()
