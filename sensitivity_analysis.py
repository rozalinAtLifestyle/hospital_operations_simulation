"""
One-way sensitivity analysis for key simulation assumptions.

This script evaluates a baseline policy and then perturbs one assumption at a time
(low/high cases) to quantify impact on outcomes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List
import copy
import csv
import statistics as stats

import config as cfg
import simulation as sim_mod
from simulation import SimResult, simulate


BASE_ARRIVAL_LAM: Dict[str, Dict[str, float]] = {
    "ER": {"early": 5.5, "mid": 4.2, "late": 3.2},
    "Surgery": {"early": 0.35, "mid": 0.20, "late": 0.10},
    "CC": {"early": 0.30, "mid": 0.15, "late": 0.10},
    "SD": {"early": 0.60, "mid": 0.40, "late": 0.25},
}
ARRIVAL_KMAX = {"ER": 7, "Surgery": 2, "CC": 2, "SD": 3}


@dataclass
class Scenario:
    name: str
    description: str
    apply: Callable[[cfg.Policy], cfg.Policy]


def _copy_policy(p: cfg.Policy) -> cfg.Policy:
    return cfg.Policy(
        lambda_d=dict(p.lambda_d),
        staff_threshold=dict(p.staff_threshold),
        staff_max_extra=dict(p.staff_max_extra),
        staff_step=dict(p.staff_step),
        diversion_queue_threshold=p.diversion_queue_threshold,
    )


def _scale_weighted_hours(dist: List[tuple[int, int]], factor: float) -> List[tuple[int, int]]:
    return [(max(1, int(round(h * factor))), w) for h, w in dist]


def _evaluate(policy: cfg.Policy, seeds: List[int], horizon_hours: int) -> Dict[str, float]:
    results: List[SimResult] = [simulate(policy, seed=s, horizon_hours=horizon_hours) for s in seeds]
    return {
        "mean_total_cost": stats.mean(r.total_cost for r in results),
        "mean_waiting_cost": stats.mean(r.cost_waiting for r in results),
        "mean_staff_cost": stats.mean(r.cost_staff for r in results),
        "mean_diversion_cost": stats.mean(r.cost_diversion for r in results),
        "mean_diversions": stats.mean(r.diversions for r in results),
    }


def _set_arrival_multiplier_for_all(mult: float) -> None:
    for d in cfg.DEPARTMENTS:
        for block in ("early", "mid", "late"):
            lam = BASE_ARRIVAL_LAM[d][block] * mult
            cfg.ARRIVAL_PROFILE_BY_BLOCK[d][block] = cfg.truncated_poisson_pmf(lam, ARRIVAL_KMAX[d])


def _set_arrival_multiplier_for_dept(dept: str, mult: float) -> None:
    for block in ("early", "mid", "late"):
        lam = BASE_ARRIVAL_LAM[dept][block] * mult
        cfg.ARRIVAL_PROFILE_BY_BLOCK[dept][block] = cfg.truncated_poisson_pmf(lam, ARRIVAL_KMAX[dept])


def _scale_all_service_hours(mult: float) -> None:
    for d in cfg.DEPARTMENTS:
        cfg.SERVICE_HOURS[d] = _scale_weighted_hours(cfg.SERVICE_HOURS[d], mult)
    for dest, by_source in cfg.SERVICE_HOURS_BY_SOURCE.items():
        for src, dist in by_source.items():
            cfg.SERVICE_HOURS_BY_SOURCE[dest][src] = _scale_weighted_hours(dist, mult)


def _scale_service_hours_for_dest(dest: str, mult: float) -> None:
    cfg.SERVICE_HOURS[dest] = _scale_weighted_hours(cfg.SERVICE_HOURS[dest], mult)
    if dest in cfg.SERVICE_HOURS_BY_SOURCE:
        for src, dist in cfg.SERVICE_HOURS_BY_SOURCE[dest].items():
            cfg.SERVICE_HOURS_BY_SOURCE[dest][src] = _scale_weighted_hours(dist, mult)


def _scale_wait_costs(mult: float) -> None:
    for d in cfg.DEPARTMENTS:
        cfg.WAIT_COST_RATE[d] *= mult


def _scale_completion_capacity(mult: float) -> None:
    for d in cfg.DEPARTMENTS:
        base = cfg.BASE_COMPLETION_CAPACITY[d]
        cfg.BASE_COMPLETION_CAPACITY[d] = max(1, int(round(base * mult)))


def _change_er_beds(delta: int) -> None:
    cfg.BEDS["ER"] = max(1, cfg.BEDS["ER"] + delta)


def _set_diversion_cost(mult: float) -> None:
    cfg.DIVERSION_COST *= mult
    sim_mod.DIVERSION_COST *= mult


def _set_extra_staff_cost(mult: float) -> None:
    cfg.EXTRA_STAFF_UNIT_COST *= mult
    sim_mod.EXTRA_STAFF_UNIT_COST *= mult


def _scenarios() -> List[Scenario]:
    return [
        Scenario(
            name="arrival_all_low",
            description="All department arrival rates -20%",
            apply=lambda p: (_set_arrival_multiplier_for_all(0.8), p)[1],
        ),
        Scenario(
            name="arrival_all_high",
            description="All department arrival rates +20%",
            apply=lambda p: (_set_arrival_multiplier_for_all(1.2), p)[1],
        ),
        Scenario(
            name="arrival_er_low",
            description="ER arrival rates -20%",
            apply=lambda p: (_set_arrival_multiplier_for_dept("ER", 0.8), p)[1],
        ),
        Scenario(
            name="arrival_er_high",
            description="ER arrival rates +20%",
            apply=lambda p: (_set_arrival_multiplier_for_dept("ER", 1.2), p)[1],
        ),
        Scenario(
            name="service_all_shorter",
            description="All service-time distributions -15%",
            apply=lambda p: (_scale_all_service_hours(0.85), p)[1],
        ),
        Scenario(
            name="service_all_longer",
            description="All service-time distributions +15%",
            apply=lambda p: (_scale_all_service_hours(1.15), p)[1],
        ),
        Scenario(
            name="service_cc_shorter",
            description="CC service-time distributions -15%",
            apply=lambda p: (_scale_service_hours_for_dest("CC", 0.85), p)[1],
        ),
        Scenario(
            name="service_cc_longer",
            description="CC service-time distributions +15%",
            apply=lambda p: (_scale_service_hours_for_dest("CC", 1.15), p)[1],
        ),
        Scenario(
            name="wait_costs_low",
            description="All waiting costs -20%",
            apply=lambda p: (_scale_wait_costs(0.8), p)[1],
        ),
        Scenario(
            name="wait_costs_high",
            description="All waiting costs +20%",
            apply=lambda p: (_scale_wait_costs(1.2), p)[1],
        ),
        Scenario(
            name="diversion_penalty_low",
            description="Diversion penalty -20%",
            apply=lambda p: (_set_diversion_cost(0.8), p)[1],
        ),
        Scenario(
            name="diversion_penalty_high",
            description="Diversion penalty +20%",
            apply=lambda p: (_set_diversion_cost(1.2), p)[1],
        ),
        Scenario(
            name="staff_cost_low",
            description="Extra staff unit cost -20%",
            apply=lambda p: (_set_extra_staff_cost(0.8), p)[1],
        ),
        Scenario(
            name="staff_cost_high",
            description="Extra staff unit cost +20%",
            apply=lambda p: (_set_extra_staff_cost(1.2), p)[1],
        ),
        Scenario(
            name="er_capacity_low",
            description="ER beds -3",
            apply=lambda p: (_change_er_beds(-3), p)[1],
        ),
        Scenario(
            name="er_capacity_high",
            description="ER beds +3",
            apply=lambda p: (_change_er_beds(+3), p)[1],
        ),
        Scenario(
            name="completion_capacity_low",
            description="All base completion capacities -15%",
            apply=lambda p: (_scale_completion_capacity(0.85), p)[1],
        ),
        Scenario(
            name="completion_capacity_high",
            description="All base completion capacities +15%",
            apply=lambda p: (_scale_completion_capacity(1.15), p)[1],
        ),
        Scenario(
            name="diversion_threshold_low",
            description="Diversion queue threshold -2",
            apply=lambda p: cfg.Policy(
                lambda_d=dict(p.lambda_d),
                staff_threshold=dict(p.staff_threshold),
                staff_max_extra=dict(p.staff_max_extra),
                staff_step=dict(p.staff_step),
                diversion_queue_threshold=max(0, p.diversion_queue_threshold - 2),
            ),
        ),
        Scenario(
            name="diversion_threshold_high",
            description="Diversion queue threshold +2",
            apply=lambda p: cfg.Policy(
                lambda_d=dict(p.lambda_d),
                staff_threshold=dict(p.staff_threshold),
                staff_max_extra=dict(p.staff_max_extra),
                staff_step=dict(p.staff_step),
                diversion_queue_threshold=p.diversion_queue_threshold + 2,
            ),
        ),
    ]


def _snapshot_state() -> Dict[str, object]:
    return {
        "WAIT_COST_RATE": copy.deepcopy(cfg.WAIT_COST_RATE),
        "BEDS": copy.deepcopy(cfg.BEDS),
        "BASE_COMPLETION_CAPACITY": copy.deepcopy(cfg.BASE_COMPLETION_CAPACITY),
        "SERVICE_HOURS": copy.deepcopy(cfg.SERVICE_HOURS),
        "SERVICE_HOURS_BY_SOURCE": copy.deepcopy(cfg.SERVICE_HOURS_BY_SOURCE),
        "ARRIVAL_PROFILE_BY_BLOCK": copy.deepcopy(cfg.ARRIVAL_PROFILE_BY_BLOCK),
        "EXTRA_STAFF_UNIT_COST_cfg": cfg.EXTRA_STAFF_UNIT_COST,
        "DIVERSION_COST_cfg": cfg.DIVERSION_COST,
        "EXTRA_STAFF_UNIT_COST_sim": sim_mod.EXTRA_STAFF_UNIT_COST,
        "DIVERSION_COST_sim": sim_mod.DIVERSION_COST,
    }


def _restore_state(snapshot: Dict[str, object]) -> None:
    cfg.WAIT_COST_RATE.clear()
    cfg.WAIT_COST_RATE.update(snapshot["WAIT_COST_RATE"])  # type: ignore[arg-type]

    cfg.BEDS.clear()
    cfg.BEDS.update(snapshot["BEDS"])  # type: ignore[arg-type]

    cfg.BASE_COMPLETION_CAPACITY.clear()
    cfg.BASE_COMPLETION_CAPACITY.update(snapshot["BASE_COMPLETION_CAPACITY"])  # type: ignore[arg-type]

    cfg.SERVICE_HOURS.clear()
    cfg.SERVICE_HOURS.update(snapshot["SERVICE_HOURS"])  # type: ignore[arg-type]

    cfg.SERVICE_HOURS_BY_SOURCE.clear()
    cfg.SERVICE_HOURS_BY_SOURCE.update(snapshot["SERVICE_HOURS_BY_SOURCE"])  # type: ignore[arg-type]

    cfg.ARRIVAL_PROFILE_BY_BLOCK.clear()
    cfg.ARRIVAL_PROFILE_BY_BLOCK.update(snapshot["ARRIVAL_PROFILE_BY_BLOCK"])  # type: ignore[arg-type]

    cfg.EXTRA_STAFF_UNIT_COST = float(snapshot["EXTRA_STAFF_UNIT_COST_cfg"])
    cfg.DIVERSION_COST = float(snapshot["DIVERSION_COST_cfg"])
    sim_mod.EXTRA_STAFF_UNIT_COST = float(snapshot["EXTRA_STAFF_UNIT_COST_sim"])
    sim_mod.DIVERSION_COST = float(snapshot["DIVERSION_COST_sim"])


def _write_csv(rows: List[Dict[str, object]], out_csv: Path) -> None:
    fieldnames = [
        "scenario",
        "description",
        "mean_total_cost",
        "delta_total_vs_baseline",
        "delta_total_pct_vs_baseline",
        "mean_waiting_cost",
        "mean_staff_cost",
        "mean_diversion_cost",
        "mean_diversions",
    ]
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _write_markdown(rows: List[Dict[str, object]], out_md: Path) -> None:
    lines = [
        "# Sensitivity Analysis Results",
        "",
        "| Scenario | Mean Total Cost | Delta vs Baseline | Delta % | Mean Waiting | Mean Staff | Mean Diversion | Mean Diversions |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {r['scenario']} | {r['mean_total_cost']:,.2f} | {r['delta_total_vs_baseline']:,.2f} | "
            f"{r['delta_total_pct_vs_baseline']:+.2f}% | {r['mean_waiting_cost']:,.2f} | "
            f"{r['mean_staff_cost']:,.2f} | {r['mean_diversion_cost']:,.2f} | {r['mean_diversions']:.2f} |"
        )
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    seeds = list(range(30))
    horizon = 24
    outdir = Path("outputs") / "sensitivity"
    outdir.mkdir(parents=True, exist_ok=True)

    baseline_policy = cfg.Policy(
        lambda_d={"ER": 0.0, "Surgery": 0.0, "CC": 50.0, "SD": 100.0},
        staff_threshold=cfg.FIXED_STAFF_THRESHOLD,
        staff_max_extra=cfg.FIXED_STAFF_MAX_EXTRA,
        staff_step=cfg.FIXED_STAFF_STEP,
        diversion_queue_threshold=cfg.FIXED_DIVERSION_QUEUE_THRESHOLD,
    )

    baseline_summary = _evaluate(baseline_policy, seeds, horizon)
    baseline_total = baseline_summary["mean_total_cost"]

    rows: List[Dict[str, object]] = []
    rows.append(
        {
            "scenario": "baseline",
            "description": "Chosen policy with base assumptions",
            "mean_total_cost": baseline_summary["mean_total_cost"],
            "delta_total_vs_baseline": 0.0,
            "delta_total_pct_vs_baseline": 0.0,
            "mean_waiting_cost": baseline_summary["mean_waiting_cost"],
            "mean_staff_cost": baseline_summary["mean_staff_cost"],
            "mean_diversion_cost": baseline_summary["mean_diversion_cost"],
            "mean_diversions": baseline_summary["mean_diversions"],
        }
    )

    for scenario in _scenarios():
        snapshot = _snapshot_state()
        try:
            policy_for_run = scenario.apply(_copy_policy(baseline_policy))
            summary = _evaluate(policy_for_run, seeds, horizon)
        finally:
            _restore_state(snapshot)

        delta = summary["mean_total_cost"] - baseline_total
        pct = (delta / baseline_total * 100.0) if baseline_total != 0 else float("nan")
        rows.append(
            {
                "scenario": scenario.name,
                "description": scenario.description,
                "mean_total_cost": summary["mean_total_cost"],
                "delta_total_vs_baseline": delta,
                "delta_total_pct_vs_baseline": pct,
                "mean_waiting_cost": summary["mean_waiting_cost"],
                "mean_staff_cost": summary["mean_staff_cost"],
                "mean_diversion_cost": summary["mean_diversion_cost"],
                "mean_diversions": summary["mean_diversions"],
            }
        )

    out_csv = outdir / "sensitivity_results.csv"
    out_md = outdir / "sensitivity_results.md"
    _write_csv(rows, out_csv)
    _write_markdown(rows, out_md)

    # Print compact summary to console.
    print("Baseline mean total cost:", f"{baseline_total:,.2f}")
    ranked = sorted(rows[1:], key=lambda r: abs(float(r["delta_total_vs_baseline"])), reverse=True)
    print("Top 5 most impactful assumptions (by |delta total cost|):")
    for r in ranked[:5]:
        print(
            f"  - {r['scenario']}: delta={float(r['delta_total_vs_baseline']):,.2f} "
            f"({float(r['delta_total_pct_vs_baseline']):+.2f}%)"
        )
    print(f"Wrote: {out_csv.resolve()}")
    print(f"Wrote: {out_md.resolve()}")


if __name__ == "__main__":
    main()
