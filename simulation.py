"""
Hourly simulation engine.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Tuple
import random

from config import (
    DEPARTMENTS, BEDS, INITIAL_OCCUPANCY, BASE_STAFF,
    WAIT_COST_RATE, EXTRA_STAFF_UNIT_COST, DIVERSION_COST,
    ROUTING, BASE_COMPLETION_CAPACITY, SERVICE_HOURS, SERVICE_HOURS_BY_SOURCE,
    ARRIVAL_PROFILE_BY_BLOCK, hour_block, Policy
)
from policies import (
    Candidate, rank_candidates, extra_staff_for_dept, should_divert_er
)

@dataclass
class Request:
    """Transfer request created by a sending dept, destined for dest dept, eligible after 1 hour."""
    req_id: str
    source: str
    dest: str
    count: int
    severity_points: int
    request_time: int          # hour t when created
    eligible_time: int         # t+1


@dataclass
class Cohort:
    """A group of direct arrivals waiting for a department, tracked with an integer wait age."""
    cohort_id: str
    count: int
    wait_hours: int            # increments each hour they remain waiting


@dataclass
class Inpatient:
    """Patient currently occupying a bed in a department."""
    patient_id: str
    admitted_from: str
    severity_points: int
    hours_in_dept: int
    required_service_hours: int


@dataclass
class SimResult:
    total_cost: float
    cost_waiting: float
    cost_staff: float
    cost_diversion: float
    diversions: int
    # exposures
    waiting_exposure: Dict[str, float]      # patient-hours
    avg_queue_length: Dict[str, float]      # patients
    avg_wait_time: Dict[str, float]         # hours (Little's law estimate)
    admissions: Dict[str, int]              # number admitted into beds
    occupancy_trace: Dict[str, List[int]]   # occupancy each hour
    queue_trace: Dict[str, List[int]]       # total waiting each hour


def _sample_from_weighted(values: List[Tuple[int, float]], rng: random.Random) -> int:
    xs = [v for v, _ in values]
    ws = [w for _, w in values]
    return rng.choices(xs, weights=ws, k=1)[0]


def _mean_from_weighted_int(values: List[Tuple[int, int]]) -> float:
    total = sum(w for _, w in values)
    return sum(v * w for v, w in values) / total


def _service_hours_for_source(dept: str, admitted_from: str) -> List[Tuple[int, int]]:
    by_source = SERVICE_HOURS_BY_SOURCE.get(dept, {})
    return by_source.get(admitted_from, SERVICE_HOURS[dept])


def _expected_los_for_candidate(
    dest: str,
    admitted_from: str,
    severity_points: int,
    occupancy_ratio: float,
) -> float:
    """
    Candidate-specific expected LOS with added complexity:
    - base LOS depends on admitted source
    - higher severity implies longer expected LOS
    - higher destination congestion implies longer effective LOS
    """
    base = _mean_from_weighted_int(_service_hours_for_source(dest, admitted_from))
    sev_mult = 1.0 + 0.04 * max(0, severity_points)
    cong_mult = 1.0 + 0.5 * min(max(occupancy_ratio, 0.0), 1.5)
    return base * sev_mult * cong_mult


def _sample_required_service_hours(dept: str, admitted_from: str, rng: random.Random) -> int:
    """
    Sample integer service hours required for this patient in this department.
    """
    choices = _service_hours_for_source(dept, admitted_from)
    xs = [h for h, _ in choices]
    ws = [w for _, w in choices]
    return int(rng.choices(xs, weights=ws, k=1)[0])


def _severity_adjusted_routes(
    src: str,
    base_routes: List[Tuple[str, float]],
    severity_points: int,
) -> List[Tuple[str, float]]:
    """
    Shift routing probability toward the most acute available downstream destination
    as severity increases (feedback from admission/boarding delay).
    """
    p_by_dest: Dict[str, float] = {dest: p for dest, p in base_routes}
    total_p = sum(p_by_dest.values())
    if total_p < 1.0:
        p_by_dest["Exit"] = p_by_dest.get("Exit", 0.0) + (1.0 - total_p)

    acuity = {"Exit": 0, "SD": 1, "Surgery": 2, "ER": 2, "CC": 3}
    non_exit = [d for d in p_by_dest if d != "Exit"]
    if not non_exit:
        return list(p_by_dest.items())

    target = max(non_exit, key=lambda d: acuity.get(d, 0))
    if acuity.get(target, 0) <= 0:
        return list(p_by_dest.items())

    # Up to 50% of mass can be reallocated under severe delay.
    shift_frac = min(0.5, 0.03 * max(0, severity_points))
    take_candidates = [d for d in p_by_dest if d != target and p_by_dest[d] > 0]
    removable = sum(p_by_dest[d] for d in take_candidates)
    delta = min(removable, shift_frac)

    if delta <= 0:
        return list(p_by_dest.items())

    for d in take_candidates:
        p_by_dest[d] -= delta * (p_by_dest[d] / removable)
    p_by_dest[target] += delta
    return list(p_by_dest.items())


def simulate(policy: Policy, seed: int = 0, horizon_hours: int = 24) -> SimResult:
    rng = random.Random(seed)

    # State
    # Direct queues (list of cohorts)
    direct_q: Dict[str, List[Cohort]] = {d: [] for d in DEPARTMENTS}

    # Transfer requests waiting to be accepted (by destination)
    incoming: Dict[str, List[Request]] = {d: [] for d in DEPARTMENTS}
    # Outgoing boarding counts (by source) are implied by requests not yet accepted;
    # we keep them by source for waiting cost accounting.
    outgoing_by_source: Dict[str, Dict[str, int]] = {d: {} for d in DEPARTMENTS}  # req_id -> count remaining

    # Bookkeeping
    req_counter = 0
    cohort_counter = 0
    patient_counter = 0

    diversions_total = 0

    waiting_exposure = {d: 0.0 for d in DEPARTMENTS}  # patient-hours
    admissions = {d: 0 for d in DEPARTMENTS}

    occupancy_trace = {d: [] for d in DEPARTMENTS}
    queue_trace = {d: [] for d in DEPARTMENTS}

    # In-bed patients with explicit service ages.
    inpatients: Dict[str, List[Inpatient]] = {d: [] for d in DEPARTMENTS}
    for d in DEPARTMENTS:
        for _ in range(INITIAL_OCCUPANCY[d]):
            patient_counter += 1
            req = _sample_required_service_hours(d, admitted_from="Initial", rng=rng)
            # Initial beds are already mid-service at t=1.
            elapsed = rng.randrange(0, req)
            inpatients[d].append(Inpatient(f"pt_{patient_counter}", "Initial", 0, elapsed, req))

    cost_waiting = 0.0
    cost_staff = 0.0
    cost_diversion = 0.0

    # Helper: compute total waiting in dept (direct + boarding in that dept)
    def total_waiting_in_dept(dept: str) -> int:
        direct = sum(c.count for c in direct_q[dept])
        boarding = sum(outgoing_by_source[dept].values())
        return direct + boarding

    # Helper: increment wait ages for direct cohorts
    def age_direct_queues():
        for d in DEPARTMENTS:
            for c in direct_q[d]:
                c.wait_hours += 1

    # Helper: remove zero-count cohorts/requests
    def cleanup():
        for d in DEPARTMENTS:
            direct_q[d] = [c for c in direct_q[d] if c.count > 0]
            incoming[d] = [r for r in incoming[d] if r.count > 0]

    # Main hourly loop
    for t in range(1, horizon_hours + 1):
        # 1) Age direct queues (they waited through the previous hour)
        if t > 1:
            age_direct_queues()

        # 2) External arrivals
        block = hour_block(t)
        for d in DEPARTMENTS:
            arrivals = _sample_from_weighted(ARRIVAL_PROFILE_BY_BLOCK[d][block], rng)
            if arrivals <= 0:
                continue

            if d == "ER":
                # apply diversion decision per arriving patient (simple, sequential)
                for _ in range(arrivals):
                    er_direct = sum(c.count for c in direct_q["ER"])
                    if should_divert_er(len(inpatients["ER"]), er_direct, policy):
                        diversions_total += 1
                        cost_diversion += DIVERSION_COST
                    else:
                        cohort_counter += 1
                        direct_q["ER"].append(Cohort(f"direct_{cohort_counter}", 1, 0))
            else:
                cohort_counter += 1
                direct_q[d].append(Cohort(f"direct_{cohort_counter}", arrivals, 0))

        # 3) Decide extra staff (per dept) for this hour based on current total waiting
        extra_staff: Dict[str, int] = {}
        for d in DEPARTMENTS:
            extra = extra_staff_for_dept(total_waiting_in_dept(d), policy, d)
            extra_staff[d] = extra
            cost_staff += EXTRA_STAFF_UNIT_COST * extra  # per hour

        # 4) Service completions via required-hours readiness + completion capacity
        exiting_patients_by_src: Dict[str, List[Inpatient]] = {d: [] for d in DEPARTMENTS}
        for d in DEPARTMENTS:
            for p in inpatients[d]:
                p.hours_in_dept += 1

            # Throughput cap for this hour from configured department capacity.
            throughput_cap = BASE_COMPLETION_CAPACITY[d] + extra_staff[d]
            ready = [p for p in inpatients[d] if p.hours_in_dept >= p.required_service_hours]
            exits = min(throughput_cap, len(ready))
            if exits > 0:
                ready.sort(key=lambda p: p.hours_in_dept, reverse=True)
                exiting_patients = ready[:exits]
                exiting_patients_by_src[d] = exiting_patients
                exiting_ids = {p.patient_id for p in exiting_patients}
                inpatients[d] = [p for p in inpatients[d] if p.patient_id not in exiting_ids]

        # 5) Create transfer requests from exits using routing
        for src in DEPARTMENTS:
            exiting_patients = exiting_patients_by_src[src]
            if not exiting_patients:
                continue

            base_routes = ROUTING[src]
            for patient in exiting_patients:
                routes = _severity_adjusted_routes(src, base_routes, patient.severity_points)
                dest = rng.choices([to for to, _ in routes], weights=[p for _, p in routes], k=1)[0]
                if dest == "Exit":
                    continue
                req_counter += 1
                req_id = f"req_{req_counter}"
                r = Request(
                    req_id=req_id,
                    source=src,
                    dest=dest,
                    count=1,
                    severity_points=patient.severity_points,
                    request_time=t,
                    eligible_time=t+1,
                )
                incoming[dest].append(r)
                outgoing_by_source[src][req_id] = 1  # boarding until accepted

        # 6) Admissions / acceptance decisions (fill free beds)
        # We do each dept independently, filling beds using its candidate ranking.
        for dest in DEPARTMENTS:
            free = BEDS[dest] - len(inpatients[dest])
            if free <= 0:
                continue

            # We'll fill beds one-by-one so the policy can compare across sources with different waits.
            for _ in range(free):
                # Build candidate list: top of each queue type
                candidates: List[Candidate] = []

                # Direct arrival candidate: oldest cohort (max wait)
                if direct_q[dest]:
                    # choose cohort with max wait_hours; if tie, earlier cohort order doesn't matter much
                    oldest = max(direct_q[dest], key=lambda c: c.wait_hours)
                    direct_severity = max(0, oldest.wait_hours)
                    occupancy_ratio = len(inpatients[dest]) / max(1, BEDS[dest])
                    direct_expected_los = _expected_los_for_candidate(
                        dest=dest,
                        admitted_from="Direct",
                        severity_points=direct_severity,
                        occupancy_ratio=occupancy_ratio,
                    )
                    candidates.append(Candidate(
                        kind="direct",
                        source=dest,
                        dest=dest,
                        wait_hours=oldest.wait_hours,
                        severity_points=direct_severity,
                        expected_los=direct_expected_los,
                        ref_id=oldest.cohort_id,
                    ))

                # Transfer candidates: for each eligible request, consider it
                # We'll effectively take the highest-scoring eligible transfer request available.
                for r in incoming[dest]:
                    if r.count <= 0:
                        continue
                    if r.eligible_time > t:
                        continue
                    wait = t - r.request_time  # hours since request
                    transfer_severity = max(0, r.severity_points + wait)
                    occupancy_ratio = len(inpatients[dest]) / max(1, BEDS[dest])
                    transfer_expected_los = _expected_los_for_candidate(
                        dest=dest,
                        admitted_from=r.source,
                        severity_points=transfer_severity,
                        occupancy_ratio=occupancy_ratio,
                    )
                    candidates.append(Candidate(
                        kind="transfer",
                        source=r.source,    # waiting cost belongs to source (boarding)
                        dest=dest,
                        wait_hours=wait,
                        severity_points=transfer_severity,
                        expected_los=transfer_expected_los,
                        ref_id=r.req_id,
                    ))

                if not candidates:
                    break  # nothing to admit

                chosen = rank_candidates(candidates, policy, receiving_dept=dest)[0]

                # Apply admission
                if chosen.kind == "direct":
                    # Remove 1 from that cohort
                    for c in direct_q[dest]:
                        if c.cohort_id == chosen.ref_id:
                            c.count -= 1
                            break
                    patient_counter += 1
                    severity_points = max(0, chosen.wait_hours)
                    inpatients[dest].append(Inpatient(
                        patient_id=f"pt_{patient_counter}",
                        admitted_from="Direct",
                        severity_points=severity_points,
                        hours_in_dept=0,
                        required_service_hours=_sample_required_service_hours(dest, admitted_from="Direct", rng=rng),
                    ))
                    admissions[dest] += 1

                else:
                    # transfer: decrement request count and clear boarding from source
                    selected_req: Request | None = None
                    for r in incoming[dest]:
                        if r.req_id == chosen.ref_id:
                            selected_req = r
                            r.count -= 1
                            break
                    src = chosen.source
                    outgoing_by_source[src][chosen.ref_id] = max(0, outgoing_by_source[src].get(chosen.ref_id, 0) - 1)
                    if outgoing_by_source[src].get(chosen.ref_id, 0) == 0:
                        outgoing_by_source[src].pop(chosen.ref_id, None)
                    patient_counter += 1
                    base_severity = selected_req.severity_points if selected_req is not None else 0
                    severity_points = max(0, base_severity + chosen.wait_hours)
                    inpatients[dest].append(Inpatient(
                        patient_id=f"pt_{patient_counter}",
                        admitted_from=src,
                        severity_points=severity_points,
                        hours_in_dept=0,
                        required_service_hours=_sample_required_service_hours(dest, admitted_from=src, rng=rng),
                    ))
                    admissions[dest] += 1

            cleanup()

        # 7) Waiting exposure and waiting-cost for this hour (patients waiting during hour t)
        for d in DEPARTMENTS:
            q_direct = sum(c.count for c in direct_q[d])
            q_boarding = sum(outgoing_by_source[d].values())
            q_total = q_direct + q_boarding

            waiting_exposure[d] += q_total  # patient-hours (since step=1 hour)
            cost_waiting += WAIT_COST_RATE[d] * q_total

            occupancy_trace[d].append(len(inpatients[d]))
            queue_trace[d].append(q_total)

    total_cost = cost_waiting + cost_staff + cost_diversion

    avg_queue_length = {d: waiting_exposure[d] / horizon_hours for d in DEPARTMENTS}
    avg_wait_time = {
        d: (waiting_exposure[d] / admissions[d]) if admissions[d] > 0 else float("nan")
        for d in DEPARTMENTS
    }

    return SimResult(
        total_cost=total_cost,
        cost_waiting=cost_waiting,
        cost_staff=cost_staff,
        cost_diversion=cost_diversion,
        diversions=diversions_total,
        waiting_exposure=waiting_exposure,
        avg_queue_length=avg_queue_length,
        avg_wait_time=avg_wait_time,
        admissions=admissions,
        occupancy_trace=occupancy_trace,
        queue_trace=queue_trace,
    )
