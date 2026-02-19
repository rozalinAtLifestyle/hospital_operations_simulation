"""
Generate a "next accept" dashboard table snapshot for a chosen policy and a single simulation run.

This shows how a department would rank candidates when a bed opens at a particular hour.
"""

from __future__ import annotations
from typing import List, Dict, Tuple
import pandas as pd

from config import Policy
from simulation import simulate

def main():
    # Example: choose a policy (replace with your best-found one)
    policy = Policy(
        lambda_d={"ER": 0.0, "Surgery": 50.0, "CC": 100.0, "SD": 50.0},
        staff_threshold={"ER": 5, "Surgery": 5, "CC": 5, "SD": 5},
        staff_max_extra={"ER": 1, "Surgery": 1, "CC": 1, "SD": 1},
        staff_step={"ER": 5, "Surgery": 5, "CC": 5, "SD": 5},
        diversion_queue_threshold=5,
    )

    res = simulate(policy, seed=1)
    print("Total cost:", res.total_cost)
    print("Cost breakdown:", res.cost_waiting, res.cost_staff, res.cost_diversion)
    print("Avg queue length:", res.avg_queue_length)
    print("Avg wait time:", res.avg_wait_time)

if __name__ == "__main__":
    main()
