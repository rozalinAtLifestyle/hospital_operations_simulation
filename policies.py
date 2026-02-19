"""
Policy logic: ranking candidates for acceptance and staffing/diversion rules.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import List

from config import WAIT_COST_RATE, BEDS, Policy

@dataclass
class Candidate:
    kind: str            # "direct" or "transfer"
    source: str          # dept where patient is currently waiting/boarding
    dest: str            # receiving dept
    wait_hours: int      # how long they've been waiting (>=0)
    severity_points: int # cumulative delay/severity carried by this patient/request
    expected_los: float  # expected LOS in dest (hours)
    ref_id: str          # cohort/request id for bookkeeping


def rank_candidates(
    candidates: List[Candidate],
    policy: Policy,
    receiving_dept: str,
) -> List[Candidate]:
    """
    Sort candidates from best to worst using the policy score.

    Score_d(j) = c_source * wait - lambda_d * expected_los_dest
    Tie-breakers:
      1) higher c_source
      2) longer wait
      3) shorter expected_los
    """
    lam = policy.lambda_d.get(receiving_dept, 0.0)

    def key(c: Candidate):
        c_rate = WAIT_COST_RATE[c.source]
        score = c_rate * c.wait_hours - lam * c.expected_los
        return (score, c_rate, c.wait_hours, -c.expected_los)

    return sorted(candidates, key=key, reverse=True)


def extra_staff_for_dept(total_waiting: int, policy: Policy, dept: str) -> int:
    """
    Extra staff hiring rule (per hour):
      If total_waiting <= threshold: 0 extra
      else: 1 + floor((total_waiting - threshold - 1) / step), capped at max_extra
    """
    thr = policy.staff_threshold[dept]
    step = max(1, policy.staff_step[dept])
    max_extra = policy.staff_max_extra[dept]
    if total_waiting <= thr:
        return 0
    extra = 1 + (total_waiting - thr - 1) // step
    return int(min(max_extra, extra))


def should_divert_er(er_occupancy: int, er_direct_queue: int, policy: Policy) -> bool:
    """
    Diversion rule:
      Divert if ER is full AND direct queue has reached the diversion threshold.
    """
    return er_occupancy >= BEDS["ER"] and er_direct_queue >= policy.diversion_queue_threshold
