"""
Hourly hospital-operations simulation inspired by "Friday Night at the ER".

Modeling choices (match the user's specs):
- Time step = 1 hour, horizon = 24 hours.
- Each department has beds (capacity), direct arrivals, and transfer requests.
- Service is modeled with sampled patient service-hours plus a per-hour completion capacity.
- Transfers have a hard lead time: a request created at hour t can be accepted no earlier than hour t+1.
- Policies decide:
  (1) which request to accept next when beds are available (direct arrivals vs transfers from sources),
  (2) how much extra staff to hire per hour,
  (3) when to divert ER arrivals (ambulance diversion).
- Objective cost includes waiting, extra staff, and diversions.
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple
import math

DEPARTMENTS = ["ER", "Surgery", "CC", "SD"]

# Capacities (beds)
BEDS: Dict[str, int] = {
    "ER": 25,
    "Surgery": 9,
    "CC": 18,
    "SD": 30,
}

# Initial occupancy (patients currently in beds at t=1 start)
INITIAL_OCCUPANCY: Dict[str, int] = {
    "ER": 16,
    "Surgery": 4,
    "CC": 12,
    "SD": 22,
}

# Base staff available (no cost for base staff; cost only for extra hires)
BASE_STAFF: Dict[str, int] = {
    "ER": 2,
    "Surgery": 2,
    "CC": 1,
    "SD": 2,
}

# Waiting cost rates (per patient-hour waiting/boarding)
WAIT_COST_RATE: Dict[str, float] = {
    "ER": 150.0,
    "Surgery": 3750.0,
    "CC": 3750.0,
    "SD": 3750.0,
}

# Other costs
EXTRA_STAFF_UNIT_COST = 40.0      # per extra staff unit per hour
DIVERSION_COST = 5000.0           # per diverted ER arrival

# Routing probabilities after service completion
# (probabilities should sum to 1 for each "from" if you include Exit explicitly)
ROUTING: Dict[str, List[Tuple[str, float]]] = {
    "ER": [("Surgery", 0.06), ("CC", 0.14), ("SD", 0.14), ("Exit", 0.67)],
    "Surgery": [("CC", 0.30), ("SD", 0.70)],
    "CC": [("SD", 1.00)],
    "SD": [("Exit", 1.00)],
}

# Base per-hour completion capacity by department (without extra staffing).
BASE_COMPLETION_CAPACITY: Dict[str, int] = {
    "ER": 4,
    "Surgery": 1,
    "CC": 1,
    "SD": 3,
}

# Service-hour distributions: list of (hours_required, weight).
# Used when no source-specific override is provided.
SERVICE_HOURS: Dict[str, List[Tuple[int, int]]] = {
    "ER": [(1, 1), (2, 3), (3, 3), (4, 2), (5, 1)],
    "Surgery": [(2, 1), (3, 2), (4, 2), (5, 1), (6, 1)],
    "CC": [(3, 1), (4, 2), (5, 3), (6, 2), (7, 1)],
    "SD": [(1, 2), (2, 3), (3, 2), (4, 1)],
}

# Source-sensitive service-hour overrides (by receiving department).
# Keys:
# - "Direct": external arrival admitted directly into that dept
# - "<DeptName>": transfer from that source department
SERVICE_HOURS_BY_SOURCE: Dict[str, Dict[str, List[Tuple[int, int]]]] = {
    "CC": {
        # Higher complexity example: ER -> CC stays longer.
        "ER": [(4, 1), (5, 2), (6, 3), (7, 2), (8, 1)],
        "Surgery": [(3, 1), (4, 2), (5, 2), (6, 2), (7, 1)],
        "Direct": [(3, 1), (4, 2), (5, 2), (6, 1)],
    },
    "SD": {
        # Direct SD arrivals have shorter stays.
        "Direct": [(1, 3), (2, 3), (3, 1), (4, 1)],
        "ER": [(2, 2), (3, 3), (4, 2), (5, 1)],
        "Surgery": [(2, 2), (3, 3), (4, 2), (5, 1)],
        "CC": [(3, 2), (4, 3), (5, 2), (6, 1)],
    },
}

# External arrivals: user provided qualitative info.
# To run immediately, we implement a simple "high early, lower later" hourly distribution.
def truncated_poisson_pmf(lam: float, k_max: int):
    # unnormalized pmf for k=0..k_max
    ps = [math.exp(-lam) * (lam**k) / math.factorial(k) for k in range(k_max + 1)]
    Z = sum(ps)
    return [(k, p / Z) for k, p in enumerate(ps)]

ARRIVAL_PROFILE_BY_BLOCK = {
    "ER": {
        "early": truncated_poisson_pmf(5.5, 7),
        "mid":  truncated_poisson_pmf(4.2, 7),
        "late": truncated_poisson_pmf(3.2, 7),
    },
    "Surgery": {
        "early": truncated_poisson_pmf(0.35, 2),
        "mid":  truncated_poisson_pmf(0.20, 2),
        "late": truncated_poisson_pmf(0.10, 2),
    },
    "CC": {
        "early": truncated_poisson_pmf(0.30, 2),
        "mid":  truncated_poisson_pmf(0.15, 2),
        "late": truncated_poisson_pmf(0.10, 2),
    },
    "SD": {
        "early": truncated_poisson_pmf(0.60, 3),
        "mid":  truncated_poisson_pmf(0.40, 3),
        "late": truncated_poisson_pmf(0.25, 3),
    },
}

def hour_block(t: int) -> str:
    """1-indexed hour -> block name."""
    if 1 <= t <= 8:
        return "early"
    if 9 <= t <= 16:
        return "mid"
    return "late"

@dataclass(frozen=True)
class Policy:
    """
    Policy parameters.

    lambda_d:
      Penalizes taking long expected stays in the receiving dept (bed-clog penalty).
      If you want a pure "cost of waiting" priority, set lambda_d = 0 for all depts.
    staff_threshold:
      If total waiting in a dept exceeds this, we hire extra staff (up to max).
    staff_max_extra:
      Maximum extra staff units we can add per hour in that dept.
    staff_step:
      Every additional 'staff_step' patients waiting above threshold adds another extra staff unit.
    diversion_queue_threshold:
      If ER beds are full AND ER direct queue >= this threshold, new ER arrivals are diverted.
      (Transfers are never diverted.)
    """
    lambda_d: Dict[str, float]
    staff_threshold: Dict[str, int]
    staff_max_extra: Dict[str, int]
    staff_step: Dict[str, int]
    diversion_queue_threshold: int


# Fixed non-decision policy components for experiments.
# Setting max extra staff to 0 disables extra staffing actions.
FIXED_STAFF_THRESHOLD: Dict[str, int] = {d: 0 for d in DEPARTMENTS}
FIXED_STAFF_MAX_EXTRA: Dict[str, int] = {d: 0 for d in DEPARTMENTS}
FIXED_STAFF_STEP: Dict[str, int] = {d: 5 for d in DEPARTMENTS}
FIXED_DIVERSION_QUEUE_THRESHOLD: int = 10
