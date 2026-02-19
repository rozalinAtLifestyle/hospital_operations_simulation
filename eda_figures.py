#!/usr/bin/env python3
"""
Generate the 3 core EDA figures for slides.

Outputs:
1) outputs/eda/figure1_arrival_distributions_by_department.png
2) outputs/eda/figure2_service_time_and_clearance_by_department.png
3) outputs/eda/figure3_routing_matrix_heatmap.png

Optional appendix output:
- outputs/eda/routing_matrix.csv
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

import matplotlib.pyplot as plt
import pandas as pd

import config as cfg


BLOCKS = ["early", "mid", "late"]


def _savefig(path: Path) -> None:
    plt.tight_layout()
    plt.savefig(path, dpi=240)
    plt.close()


def _expected_value(dist: List[Tuple[int, float]]) -> float:
    return sum(k * p for k, p in dist)


def _mean_from_weighted_int(dist: List[Tuple[int, int]]) -> float:
    total = sum(w for _, w in dist)
    return (sum(v * w for v, w in dist) / total) if total > 0 else 0.0


def figure1_arrivals(outdir: Path) -> None:
    """ER vs others: expected arrivals per block (early/mid/late)."""
    plt.figure(figsize=(8.0, 4.8))
    for dept in cfg.DEPARTMENTS:
        means = [_expected_value(cfg.ARRIVAL_PROFILE_BY_BLOCK[dept][b]) for b in BLOCKS]
        linewidth = 3.0 if dept == "ER" else 2.0
        plt.plot(BLOCKS, means, marker="o", linewidth=linewidth, label=dept)
    plt.title("Figure 1: Arrival Distributions by Department")
    plt.xlabel("Time block")
    plt.ylabel("Expected arrivals per hour")
    plt.grid(alpha=0.25)
    plt.legend(title="Department")
    _savefig(outdir / "figure1_arrival_distributions_by_department.png")


def figure2_service_and_clearance(outdir: Path) -> None:
    """Downstream bottlenecks: mean service hours and base clearance capacity."""
    depts = cfg.DEPARTMENTS
    mean_service_hours = [_mean_from_weighted_int(cfg.SERVICE_HOURS[d]) for d in depts]
    if hasattr(cfg, "BASE_COMPLETION_CAPACITY"):
        clearance = [cfg.BASE_COMPLETION_CAPACITY[d] for d in depts]
        clearance_label = "Base completion capacity (patients/hour)"
    else:
        clearance = [cfg.BASE_STAFF[d] for d in depts]
        clearance_label = "Base staff"

    x = list(range(len(depts)))
    w = 0.36

    fig, ax1 = plt.subplots(figsize=(8.2, 5.0))
    ax1.bar([i - w / 2 for i in x], mean_service_hours, width=w, label="Mean service hours", color="#4C78A8")
    ax1.set_ylabel("Mean service hours")
    ax1.set_xticks(x)
    ax1.set_xticklabels(depts)
    ax1.set_xlabel("Department")

    ax2 = ax1.twinx()
    ax2.bar([i + w / 2 for i in x], clearance, width=w, label=clearance_label, color="#F58518")
    ax2.set_ylabel(clearance_label)

    ax1.set_title("Figure 2: Service Time / Clearance by Department")

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right")

    fig.tight_layout()
    fig.savefig(outdir / "figure2_service_time_and_clearance_by_department.png", dpi=240)
    plt.close(fig)


def _routing_dataframe() -> pd.DataFrame:
    cols = ["ER", "Surgery", "CC", "SD", "Exit"]
    rows = []
    for src in cfg.DEPARTMENTS:
        row = {c: 0.0 for c in cols}
        for dest, p in cfg.ROUTING[src]:
            row[dest] = row.get(dest, 0.0) + p
        rows.append(row)
    return pd.DataFrame(rows, index=cfg.DEPARTMENTS)[cols]


def figure3_routing(outdir: Path) -> None:
    """Routing heatmap: source -> destination including Exit."""
    df = _routing_dataframe()
    df.to_csv(outdir / "routing_matrix.csv", index=True)

    plt.figure(figsize=(7.6, 4.8))
    im = plt.imshow(df.values, aspect="auto")
    plt.colorbar(im, label="Probability")
    plt.xticks(range(len(df.columns)), df.columns)
    plt.yticks(range(len(df.index)), df.index)
    plt.title("Figure 3: Routing Matrix Heatmap")
    plt.xlabel("Destination")
    plt.ylabel("Source")
    _savefig(outdir / "figure3_routing_matrix_heatmap.png")


def main() -> None:
    outdir = (Path("outputs") / "eda").resolve()
    outdir.mkdir(parents=True, exist_ok=True)

    figure1_arrivals(outdir)
    figure2_service_and_clearance(outdir)
    figure3_routing(outdir)

    print(f"Saved 3 core EDA figures to: {outdir}")


if __name__ == "__main__":
    main()
