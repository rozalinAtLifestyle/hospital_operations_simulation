"""
Generate sensitivity-analysis figures from outputs/sensitivity/sensitivity_results.csv.

Outputs:
1) outputs/sensitivity/sensitivity_tornado_total_cost.png
2) outputs/sensitivity/sensitivity_cost_decomposition_selected.png
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List

import matplotlib.pyplot as plt


OUTDIR = Path("outputs") / "sensitivity"
INPUT_CSV = OUTDIR / "sensitivity_results.csv"
OUT_TORNADO = OUTDIR / "sensitivity_tornado_total_cost.png"
OUT_STACKED = OUTDIR / "sensitivity_cost_decomposition_selected.png"


def _read_rows(path: Path) -> List[Dict[str, float | str]]:
    rows: List[Dict[str, float | str]] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for r in reader:
            rows.append(
                {
                    "scenario": r["scenario"],
                    "description": r["description"],
                    "mean_total_cost": float(r["mean_total_cost"]),
                    "delta_total_vs_baseline": float(r["delta_total_vs_baseline"]),
                    "delta_total_pct_vs_baseline": float(r["delta_total_pct_vs_baseline"]),
                    "mean_waiting_cost": float(r["mean_waiting_cost"]),
                    "mean_staff_cost": float(r["mean_staff_cost"]),
                    "mean_diversion_cost": float(r["mean_diversion_cost"]),
                    "mean_diversions": float(r["mean_diversions"]),
                }
            )
    return rows


def _label_for_scenario(name: str) -> str:
    return name.replace("_", " ")


def make_tornado(rows: List[Dict[str, float | str]], out_path: Path) -> None:
    non_baseline = [r for r in rows if r["scenario"] != "baseline"]
    ranked = sorted(non_baseline, key=lambda r: abs(float(r["delta_total_vs_baseline"])), reverse=True)

    # Keep the plot readable.
    top_n = 12
    ranked = ranked[:top_n]
    labels = [_label_for_scenario(str(r["scenario"])) for r in ranked]
    deltas = [float(r["delta_total_vs_baseline"]) for r in ranked]
    colors = ["#B2182B" if d > 0 else "#2166AC" for d in deltas]

    plt.figure(figsize=(10, 6))
    y = list(range(len(labels)))
    plt.barh(y, deltas, color=colors)
    plt.yticks(y, labels)
    plt.axvline(0.0, color="black", linewidth=1.0)
    plt.gca().invert_yaxis()
    plt.xlabel("Change in Mean Total Cost vs Baseline ($)")
    plt.title("Sensitivity Tornado: Mean Total Cost Impact")
    plt.grid(axis="x", alpha=0.25)
    plt.tight_layout()
    plt.savefig(out_path, dpi=240)
    plt.close()


def make_stacked(rows: List[Dict[str, float | str]], out_path: Path) -> None:
    selected_order = [
        "baseline",
        "arrival_all_high",
        "arrival_all_low",
        "diversion_penalty_high",
        "wait_costs_high",
    ]
    by_name = {str(r["scenario"]): r for r in rows}
    selected = [by_name[s] for s in selected_order if s in by_name]

    labels = [_label_for_scenario(str(r["scenario"])) for r in selected]
    waiting = [float(r["mean_waiting_cost"]) for r in selected]
    staff = [float(r["mean_staff_cost"]) for r in selected]
    diversion = [float(r["mean_diversion_cost"]) for r in selected]

    x = list(range(len(labels)))
    plt.figure(figsize=(10, 5.5))
    plt.bar(x, waiting, label="Waiting cost", color="#4C78A8")
    plt.bar(x, staff, bottom=waiting, label="Staff cost", color="#72B7B2")
    bottom2 = [waiting[i] + staff[i] for i in range(len(waiting))]
    plt.bar(x, diversion, bottom=bottom2, label="Diversion cost", color="#F58518")

    plt.xticks(x, labels, rotation=15, ha="right")
    plt.ylabel("Mean Cost ($)")
    plt.title("Cost Decomposition Across Selected Sensitivity Scenarios")
    plt.legend()
    plt.grid(axis="y", alpha=0.25)
    plt.tight_layout()
    plt.savefig(out_path, dpi=240)
    plt.close()


def main() -> None:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    if not INPUT_CSV.exists():
        raise FileNotFoundError(f"Missing input file: {INPUT_CSV}")

    rows = _read_rows(INPUT_CSV)
    make_tornado(rows, OUT_TORNADO)
    make_stacked(rows, OUT_STACKED)

    print(f"Wrote: {OUT_TORNADO.resolve()}")
    print(f"Wrote: {OUT_STACKED.resolve()}")


if __name__ == "__main__":
    main()
