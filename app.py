"""
Flask web app for Hospital of Waterloo dashboard.
Serves real-time simulation data and provides an interactive department interface.
"""

from flask import Flask, render_template, jsonify, request
from config import DEPARTMENTS, BEDS, Policy
from simulation import simulate, SimResult
import threading
from typing import Dict

app = Flask(__name__)

# Global state for current simulation
current_simulation = None
current_policy = None
simulation_lock = threading.Lock()

def get_department_display_name(dept_code: str) -> str:
    """Convert department code to user-friendly name."""
    mapping = {
        "ER": "Emergency Department",
        "Surgery": "Surgery",
        "CC": "Critical Care",
        "SD": "Step Down",
    }
    return mapping.get(dept_code, dept_code)

def get_department_color(dept_code: str) -> str:
    """Get CSS color for department."""
    colors = {
        "ER": "#ffcccc",  # light red
        "Surgery": "#ccf0f0",  # light teal
        "CC": "#e6ccf0",  # light purple
        "SD": "#7a9bd1",  # light dark blue
    }
    return colors.get(dept_code, "#ffffff")

def get_health_status(occupancy_ratio: float, queue_length: float) -> tuple:
    """
    Determine department health status based on occupancy and queue length.
    Returns: (status, color) where status is 'red', 'yellow', or 'green'
    """
    # Red: occupancy > 90% or queue > 5
    if occupancy_ratio > 0.9 or queue_length > 5:
        return ("red", "#ff4444")
    # Yellow: occupancy > 70% or queue > 2
    elif occupancy_ratio > 0.7 or queue_length > 2:
        return ("yellow", "#ffaa00")
    # Green: running smoothly
    else:
        return ("green", "#44ff44")

def run_simulation(policy: Policy, seed: int = 1) -> SimResult:
    """Run a single simulation with the given policy."""
    return simulate(policy, seed=seed)

@app.route('/')
def index():
    """Serve the main dashboard page."""
    return render_template('index.html', departments=DEPARTMENTS)

@app.route('/api/departments', methods=['GET'])
def get_departments():
    """Get list of all departments with their metadata."""
    depts = []
    for dept_code in DEPARTMENTS:
        depts.append({
            'code': dept_code,
            'display_name': get_department_display_name(dept_code),
            'color': get_department_color(dept_code),
            'beds': BEDS[dept_code],
        })
    return jsonify(depts)

@app.route('/api/simulation/start', methods=['POST'])
def start_simulation():
    """Start a new simulation with optional policy parameters."""
    global current_simulation, current_policy
    
    data = request.get_json() or {}
    
    # Create policy from request parameters
    lambda_d = {
        "ER": data.get('lambda_er', 0.0),
        "Surgery": data.get('lambda_surgery', 50.0),
        "CC": data.get('lambda_cc', 100.0),
        "SD": data.get('lambda_sd', 50.0),
    }
    
    policy = Policy(
        lambda_d=lambda_d,
        staff_threshold={"ER": 5, "Surgery": 5, "CC": 5, "SD": 5},
        staff_max_extra={"ER": 1, "Surgery": 1, "CC": 1, "SD": 1},
        staff_step={"ER": 5, "Surgery": 5, "CC": 5, "SD": 5},
        diversion_queue_threshold=5,
    )
    
    seed = data.get('seed', 1)
    
    with simulation_lock:
        current_policy = policy
        current_simulation = run_simulation(policy, seed=seed)
    
    return jsonify({
        'success': True,
        'message': 'Simulation started',
        'total_cost': current_simulation.total_cost,
    })

@app.route('/api/simulation/status/<dept_code>')
def get_sim_status(dept_code: str):
    """Get current status for a specific department during the simulation."""
    global current_simulation
    
    if current_simulation is None:
        return jsonify({
            'error': 'No simulation running',
            'occupancy': 0,
            'beds': BEDS.get(dept_code, 0),
            'queue_length': 0,
            'health': 'green',
            'next_patient': None,
        }), 404
    
    with simulation_lock:
        if current_simulation is None:
            return jsonify({'error': 'No simulation running'}), 404
        
        beds_total = BEDS.get(dept_code, 0)
        occupancy_traces = current_simulation.occupancy_trace.get(dept_code, [])
        queue_traces = current_simulation.queue_trace.get(dept_code, [])
        
        occupancy = occupancy_traces[-1] if occupancy_traces else 0
        queue_len = queue_traces[-1] if queue_traces else 0
        
        occupancy_ratio = occupancy / beds_total if beds_total > 0 else 0
        health_status, health_color = get_health_status(occupancy_ratio, queue_len)
        
        # Determine which departments can send transfers to this dept
        transfer_sources = []
        from config import ROUTING
        for src_dept in DEPARTMENTS:
            routes = ROUTING.get(src_dept, [])
            for dest, prob in routes:
                if dest == dept_code and prob > 0:
                    transfer_sources.append(src_dept)
        
        return jsonify({
            'dept_code': dept_code,
            'occupancy': occupancy,
            'beds': beds_total,
            'occupancy_ratio': occupancy_ratio,
            'queue_length': queue_len,
            'health': health_status,
            'health_color': health_color,
            'admissions': current_simulation.admissions.get(dept_code, 0),
            'transfer_sources': transfer_sources,
        })

@app.route('/api/simulation/trace/<dept_code>')
def get_sim_trace(dept_code: str):
    """Get full time-series trace for a department."""
    global current_simulation
    
    if current_simulation is None:
        return jsonify({'error': 'No simulation running'}), 404
    
    with simulation_lock:
        return jsonify({
            'occupancy_trace': current_simulation.occupancy_trace.get(dept_code, []),
            'queue_trace': current_simulation.queue_trace.get(dept_code, []),
        })

@app.route('/api/simulation/summary', methods=['GET'])
def get_simulation_summary():
    """Get full simulation summary."""
    global current_simulation
    
    if current_simulation is None:
        return jsonify({'error': 'No simulation running'}), 404
    
    with simulation_lock:
        return jsonify({
            'total_cost': current_simulation.total_cost,
            'cost_waiting': current_simulation.cost_waiting,
            'cost_staff': current_simulation.cost_staff,
            'cost_diversion': current_simulation.cost_diversion,
            'diversions': current_simulation.diversions,
            'avg_queue_length': current_simulation.avg_queue_length,
            'avg_wait_time': current_simulation.avg_wait_time,
            'admissions': current_simulation.admissions,
        })

if __name__ == '__main__':
    # Start with a default simulation
    default_policy = Policy(
        lambda_d={"ER": 0.0, "Surgery": 50.0, "CC": 100.0, "SD": 50.0},
        staff_threshold={"ER": 5, "Surgery": 5, "CC": 5, "SD": 5},
        staff_max_extra={"ER": 1, "Surgery": 1, "CC": 1, "SD": 1},
        staff_step={"ER": 5, "Surgery": 5, "CC": 5, "SD": 5},
        diversion_queue_threshold=5,
    )
    current_simulation = run_simulation(default_policy, seed=1)
    current_policy = default_policy
    
    app.run(debug=True, host='0.0.0.0', port=5000)
