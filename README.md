# Hospital of Waterloo Operations Simulation

This repository contains a reproducible 24-hour hospital operations simulation (1-hour time steps) with:
- inter-department patient flow (`ER`, `Surgery`, `CC`, `SD`)
- policy-based admission decisions
- ER diversion logic
- cost-based evaluation (waiting, staffing, diversion)
- EDA and sensitivity-analysis outputs
- a frontend dashboard (`Flask` + single-file UI)

---

## Quick Start (Fastest)

From project root:

### Windows (PowerShell)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python reproduce_all.py
```

### macOS/Linux (bash)
```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python reproduce_all.py
```

All generated report artifacts will be created under `outputs/`.

---

## Environment (Reproducibility)

- Python: `3.11.x` recommended
- OS: Windows/macOS/Linux
- Pinned dependencies are in `requirements.txt`:
  - `Flask==2.3.3`
  - `Werkzeug==2.3.7`
  - `matplotlib==3.8.4`
  - `pandas==2.2.2`

Determinism notes:
- Policy/sensitivity scripts use fixed seed sets (`0..29`).
- If code, config, and package versions are unchanged, outputs should be reproducible.

---

## Repository Structure

Core model:
- `config.py`: model parameters + `Policy` dataclass
- `policies.py`: ranking/scoring + staffing/diversion logic
- `simulation.py`: simulation engine and `SimResult`

### What `policies.py` is doing

`policies.py` defines how the model chooses which patient/request to admit when a bed opens, plus helper rules for staffing and ER diversion.

- Candidate ranking score (for score-based policies):
  - `Score_d(j) = c_source * wait_hours - lambda_d * expected_los`
  - `c_source`: waiting-cost rate of the patient's source department
  - `wait_hours`: how long the candidate has waited
  - `lambda_d`: destination-department LOS penalty weight
  - `expected_los`: expected length of stay in the destination

- Interpretation:
  - Higher score = higher admission priority.
  - Higher `lambda_d` makes the department more cautious about long-stay candidates.

- Related rules in the same module:
  - Extra staffing trigger rule (`extra_staff_for_dept`)
  - ER diversion trigger rule (`should_divert_er`)

- Policies used in this project:
  - A (`ER-first`): heuristic (ER transfer priority in CC/SD, then FIFO)
  - B (`FIFO`): longest-waiting first
  - C (`Cost-only`): score-based with `lambda_d = 0` for all departments
  - D (`Chosen`): score-based with `lambda = {ER:0, Surgery:0, CC:50, SD:100}`

Reproducible analyses:
- `policy_comparison.py`: A/B/C/D comparison with fixed setup
- `run_experiments.py`: optional full lambda grid search
- `eda_figures.py`: generates EDA figures + routing CSV
- `sensitivity_analysis.py`: one-way sensitivity scenarios
- `sensitivity_figures.py`: sensitivity plots from sensitivity CSV
- `reproduce_all.py`: one-command pipeline runner

App/UI:
- `app.py`: Flask server
- `templates/index.html`: dashboard frontend

Generated outputs:
- `outputs/policy/`
- `outputs/eda/`
- `outputs/sensitivity/`

---

## Full Reproduction Workflow (Step-by-Step)

You can run everything via `python reproduce_all.py`, or run each step manually:

1. Policy comparison:
```bash
python policy_comparison.py
```
Writes:
- `outputs/policy/policy_results.csv`
- `outputs/policy/policy_results.md`
- `outputs/policy/policy_results_by_department.md`

2. EDA figures:
```bash
python eda_figures.py
```
Writes:
- `outputs/eda/figure1_arrival_distributions_by_department.png`
- `outputs/eda/figure2_service_time_and_clearance_by_department.png`
- `outputs/eda/figure3_routing_matrix_heatmap.png`
- `outputs/eda/routing_matrix.csv`

3. Sensitivity tables:
```bash
python sensitivity_analysis.py
```
Writes:
- `outputs/sensitivity/sensitivity_results.csv`
- `outputs/sensitivity/sensitivity_results.md`

4. Sensitivity plots:
```bash
python sensitivity_figures.py
```
Writes:
- `outputs/sensitivity/sensitivity_tornado_total_cost.png`
- `outputs/sensitivity/sensitivity_cost_decomposition_selected.png`

Optional (longer run):
```bash
python run_experiments.py
```
This evaluates the full lambda grid (`4^4 = 256` policies x 30 replications).

---

## Verification Checklist

After running the full pipeline, verify these files exist:

- `outputs/policy/policy_results.csv`
- `outputs/policy/policy_results.md`
- `outputs/policy/policy_results_by_department.md`
- `outputs/eda/figure1_arrival_distributions_by_department.png`
- `outputs/eda/figure2_service_time_and_clearance_by_department.png`
- `outputs/eda/figure3_routing_matrix_heatmap.png`
- `outputs/eda/routing_matrix.csv`
- `outputs/sensitivity/sensitivity_results.csv`
- `outputs/sensitivity/sensitivity_results.md`
- `outputs/sensitivity/sensitivity_tornado_total_cost.png`
- `outputs/sensitivity/sensitivity_cost_decomposition_selected.png`

---

## Running the Dashboard

```bash
python app.py
```

Open:
- `http://localhost:5000`

Note:
- Current UI is mock-data-driven for patient-table interactions.
- Backend simulation endpoints remain available in the Flask app.

---

## Troubleshooting

- `ModuleNotFoundError`:
  - Ensure virtual environment is activated.
  - Reinstall dependencies: `pip install -r requirements.txt`

- Port `5000` already in use:
  - Stop the existing process using that port, then rerun `python app.py`.

- Output values differ from expected:
  - Confirm Python/package versions.
  - Confirm no edits to `config.py`, `policies.py`, `simulation.py`.
