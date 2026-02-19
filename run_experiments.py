"""
Run multiple experiments (policy search) and output the best policy.

This is intentionally simple:
- Define a small grid of policy parameters
- Evaluate each policy with multiple random seeds
- Pick the policy with lowest mean total cost
"""

from __future__ import annotations
from typing import Dict, List, Tuple
import itertools
import statistics as stats

from config import (
    DEPARTMENTS,
    Policy,
    FIXED_STAFF_THRESHOLD,
    FIXED_STAFF_MAX_EXTRA,
    FIXED_STAFF_STEP,
    FIXED_DIVERSION_QUEUE_THRESHOLD,
)
from simulation import simulate, SimResult

def evaluate_policy(policy: Policy, seeds: List[int]) -> Dict[str, float]:
    results: List[SimResult] = [simulate(policy, seed=s) for s in seeds]
    mean_total = stats.mean(r.total_cost for r in results)
    mean_wait = stats.mean(r.cost_waiting for r in results)
    mean_staff = stats.mean(r.cost_staff for r in results)
    mean_div = stats.mean(r.cost_diversion for r in results)
    mean_diversions = stats.mean(r.diversions for r in results)

    # Average queue length per dept (mean across reps)
    mean_q = {d: stats.mean(r.avg_queue_length[d] for r in results) for d in DEPARTMENTS}
    mean_wt = {d: stats.mean(r.avg_wait_time[d] for r in results) for d in DEPARTMENTS}
    mean_adm = {d: stats.mean(r.admissions[d] for r in results) for d in DEPARTMENTS}

    out = {
        "mean_total_cost": mean_total,
        "mean_waiting_cost": mean_wait,
        "mean_staff_cost": mean_staff,
        "mean_diversion_cost": mean_div,
        "mean_diversions": mean_diversions,
    }
    for d in DEPARTMENTS:
        out[f"mean_avg_queue_{d}"] = mean_q[d]
        out[f"mean_avg_wait_{d}"] = mean_wt[d]
        out[f"mean_admissions_{d}"] = mean_adm[d]
    return out

def main():
    seeds = list(range(30))  # 30 replications per policy

    # Decision grid: lambda values only.
    lambda_grid = [0.0, 25.0, 50.0, 100.0]

    candidates = []
    for lam_er, lam_s, lam_cc, lam_sd in itertools.product(lambda_grid, repeat=4):
        policy = Policy(
            lambda_d={"ER": lam_er, "Surgery": lam_s, "CC": lam_cc, "SD": lam_sd},
            staff_threshold=FIXED_STAFF_THRESHOLD,
            staff_max_extra=FIXED_STAFF_MAX_EXTRA,
            staff_step=FIXED_STAFF_STEP,
            diversion_queue_threshold=FIXED_DIVERSION_QUEUE_THRESHOLD,
        )
        candidates.append(policy)

    print(f"Evaluating {len(candidates)} policies x {len(seeds)} replications each...")

    best = None
    best_score = float("inf")
    best_summary = None

    for i, policy in enumerate(candidates, start=1):
        summary = evaluate_policy(policy, seeds)
        mean_total = summary["mean_total_cost"]
        is_new_best = mean_total < best_score
        if is_new_best:
            best_score = mean_total
            best = policy
            best_summary = summary
        tag = "NEW BEST" if is_new_best else "done"
        print(
            f"[{i:>3}/{len(candidates)}] {tag} "
            f"mean_total={mean_total:,.2f} best={best_score:,.2f} "
            f"lambda={policy.lambda_d}"
        )

    print("\nBEST POLICY (by mean total cost):")
    print(best)
    print("\nSUMMARY (means over replications):")
    for k in sorted(best_summary.keys()):
        v = best_summary[k]
        if isinstance(v, float):
            print(f"{k}: {v:,.4f}")
        else:
            print(f"{k}: {v}")

if __name__ == "__main__":
    main()

