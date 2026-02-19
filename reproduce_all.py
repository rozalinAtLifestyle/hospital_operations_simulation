"""
Run the full reproducibility pipeline in order.

This script executes:
1) policy_comparison.py
2) eda_figures.py
3) sensitivity_analysis.py
4) sensitivity_figures.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


STEPS = [
    ("policy_comparison.py", "Policy comparison (A/B/C/D)"),
    ("eda_figures.py", "EDA figures"),
    ("sensitivity_analysis.py", "Sensitivity tables"),
    ("sensitivity_figures.py", "Sensitivity figures"),
]


def _run(script: str, label: str) -> None:
    print(f"\n=== {label}: {script} ===")
    subprocess.run([sys.executable, script], check=True)


def main() -> None:
    root = Path(__file__).resolve().parent
    print(f"Project root: {root}")
    for script, label in STEPS:
        _run(script, label)
    print("\nAll reproducibility steps completed successfully.")


if __name__ == "__main__":
    main()
