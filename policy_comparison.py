"""
Reproducible policy comparison for the four report policies (A/B/C/D).

Outputs:
1) outputs/policy/policy_results.csv
2) outputs/policy/policy_results.md
3) outputs/policy/policy_results_by_department.md
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List
import csv
import statistics as stats

import config as cfg
import policies as pol
import simulation as sim_mod
from simulation import SimResult

OUTDIR = Path("outputs") / "policy"


@dataclass(frozen=True)
class PolicySpec:
    name: str
    description: str
    policy: cfg.Policy
    ranking_mode: str  # one of: "er_first", "fifo", "score"


def _rank_fifo(candidates, _policy, receiving_dept=None):
    # Longest waiting first; deterministic tie-breakers.
    return sorted(
        candidates,
        key=lambda c: (c.wait_hours, c.kind == "transfer", -c.expected_los),
        reverse=True,
    )


def _rank_er_first_then_fifo(candidates, policy, receiving_dept):
    # In CC/SD, prioritize ER transfer requests first; otherwise FIFO.
    if receiving_dept in {"CC", "SD"}:
        er_transfers = [c for c in candidates if c.kind == "transfer" and c.source == "ER"]
        if er_transfers:
            return _rank_fifo(er_transfers, policy, receiving_dept)
    return _rank_fifo(candidates, policy, receiving_dept)


def _evaluate(policy: cfg.Policy, seeds: List[int]) -> Dict[str, float]:
    results: List[SimResult] = [sim_mod.simulate(policy, seed=s) for s in seeds]
    out: Dict[str, float] = {
        "mean_total_cost": stats.mean(r.total_cost for r in results),
        "mean_waiting_cost": stats.mean(r.cost_waiting for r in results),
        "mean_staff_cost": stats.mean(r.cost_staff for r in results),
        "mean_diversion_cost": stats.mean(r.cost_diversion for r in results),
        "mean_diversions": stats.mean(r.diversions for r in results),
    }
    for d in cfg.DEPARTMENTS:
        out[f"mean_avg_queue_{d}"] = stats.mean(r.avg_queue_length[d] for r in results)
        out[f"mean_avg_wait_{d}"] = stats.mean(r.avg_wait_time[d] for r in results)
        out[f"mean_admissions_{d}"] = stats.mean(r.admissions[d] for r in results)
    return out


def _with_ranking(mode: str):
    if mode == "score":
        return pol.rank_candidates
    if mode == "fifo":
        return _rank_fifo
    if mode == "er_first":
        return _rank_er_first_then_fifo
    raise ValueError(f"Unknown ranking mode: {mode}")


def _policy_specs() -> List[PolicySpec]:
    fixed = dict(
        staff_threshold=cfg.FIXED_STAFF_THRESHOLD,
        staff_max_extra=cfg.FIXED_STAFF_MAX_EXTRA,
        staff_step=cfg.FIXED_STAFF_STEP,
        diversion_queue_threshold=cfg.FIXED_DIVERSION_QUEUE_THRESHOLD,
    )
    return [
        PolicySpec(
            name="A (ER-first)",
            description="In CC/SD, prioritize ER transfers first; otherwise FIFO.",
            policy=cfg.Policy(lambda_d={d: 0.0 for d in cfg.DEPARTMENTS}, **fixed),
            ranking_mode="er_first",
        ),
        PolicySpec(
            name="B (FIFO)",
            description="Always admit longest-waiting candidate regardless of source.",
            policy=cfg.Policy(lambda_d={d: 0.0 for d in cfg.DEPARTMENTS}, **fixed),
            ranking_mode="fifo",
        ),
        PolicySpec(
            name="C (Cost-only, lambda=0)",
            description="Score-based ranking with lambda=0 for all departments.",
            policy=cfg.Policy(lambda_d={d: 0.0 for d in cfg.DEPARTMENTS}, **fixed),
            ranking_mode="score",
        ),
        PolicySpec(
            name="D (Chosen: ER0,Surgery0,CC50,SD100)",
            description="Score-based ranking with LOS penalties in CC/SD.",
            policy=cfg.Policy(
                lambda_d={"ER": 0.0, "Surgery": 0.0, "CC": 50.0, "SD": 100.0},
                **fixed,
            ),
            ranking_mode="score",
        ),
    ]


def _write_csv(rows: List[Dict[str, float]], out_path: Path) -> None:
    fields = [
        "policy",
        "mean_total_cost",
        "mean_waiting_cost",
        "mean_staff_cost",
        "mean_diversion_cost",
        "mean_diversions",
    ] + [f"mean_avg_queue_{d}" for d in cfg.DEPARTMENTS] + [f"mean_avg_wait_{d}" for d in cfg.DEPARTMENTS] + [
        f"mean_admissions_{d}" for d in cfg.DEPARTMENTS
    ]

    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _write_markdown_summary(rows: List[Dict[str, float]], out_path: Path, n_rep: int) -> None:
    lines = [
        "# Policy Comparison: Results and Interpretation",
        "",
        "## Setup",
        "- Horizon: 24 hours",
        f"- Replications: {n_rep} seeds (`0..{n_rep - 1}`)",
        "- Staffing controls fixed:",
        "  - `staff_threshold = 0` for all departments",
        "  - `staff_max_extra = 0` for all departments (no extra hiring)",
        "  - `staff_step = 5`",
        "- Diversion control fixed:",
        "  - `diversion_queue_threshold = 10`",
        "",
        "## Results (means over replications)",
        "",
        "| Policy | Mean Total Cost | Mean Waiting Cost | Mean Staff Cost | Mean Diversion Cost | Mean Diversions |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {r['policy']} | {r['mean_total_cost']:,.2f} | {r['mean_waiting_cost']:,.2f} | "
            f"{r['mean_staff_cost']:,.2f} | {r['mean_diversion_cost']:,.2f} | {r['mean_diversions']:.2f} |"
        )

    ranked = sorted(rows, key=lambda x: x["mean_total_cost"])
    lines += ["", "## Ranking by Mean Total Cost (best to worst)"]
    for i, r in enumerate(ranked, start=1):
        lines.append(f"{i}. {r['policy']}: {r['mean_total_cost']:,.2f}")

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_markdown_by_department(rows: List[Dict[str, float]], out_path: Path, n_rep: int) -> None:
    lines = [f"# Policy Results by Department (Means over {n_rep} replications)", ""]

    lines += [
        "## System-level",
        "",
        "| Policy | Mean Total Cost | Mean Waiting Cost | Mean Staff Cost | Mean Diversion Cost | Mean Diversions |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        lines.append(
            f"| {r['policy']} | {r['mean_total_cost']:,.2f} | {r['mean_waiting_cost']:,.2f} | "
            f"{r['mean_staff_cost']:,.2f} | {r['mean_diversion_cost']:,.2f} | {r['mean_diversions']:.2f} |"
        )

    for d in cfg.DEPARTMENTS:
        lines += [
            "",
            f"## {d}",
            "",
            "| Policy | Avg Queue Length | Avg Wait Time (hours) | Mean Admissions |",
            "|---|---:|---:|---:|",
        ]
        for r in rows:
            lines.append(
                f"| {r['policy']} | {r[f'mean_avg_queue_{d}']:.2f} | "
                f"{r[f'mean_avg_wait_{d}']:.2f} | {r[f'mean_admissions_{d}']:.2f} |"
            )

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    seeds = list(range(30))
    original_rank = sim_mod.rank_candidates
    rows: List[Dict[str, float]] = []
    OUTDIR.mkdir(parents=True, exist_ok=True)

    try:
        for spec in _policy_specs():
            sim_mod.rank_candidates = _with_ranking(spec.ranking_mode)
            summary = _evaluate(spec.policy, seeds)
            summary["policy"] = spec.name
            rows.append(summary)
            print(f"{spec.name}: mean_total_cost={summary['mean_total_cost']:,.2f}")
    finally:
        sim_mod.rank_candidates = original_rank

    out_csv = OUTDIR / "policy_results.csv"
    out_md = OUTDIR / "policy_results.md"
    out_dept_md = OUTDIR / "policy_results_by_department.md"
    _write_csv(rows, out_csv)
    _write_markdown_summary(rows, out_md, len(seeds))
    _write_markdown_by_department(rows, out_dept_md, len(seeds))

    print(f"Wrote: {out_csv.resolve()}")
    print(f"Wrote: {out_md.resolve()}")
    print(f"Wrote: {out_dept_md.resolve()}")


if __name__ == "__main__":
    main()
