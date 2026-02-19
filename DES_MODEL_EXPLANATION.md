# Hospital of Waterloo - Discrete Event Simulation Model

## 1. Model Overview

**Simulation Type**: Discrete Time Simulation (DTS) with 1-hour time steps  
**Time Horizon**: 24 hours (t = 1 to 24)  
**Four Hospital Departments**: ER, Surgery, Critical Care (CC), Step Down (SD)

---

## 2. Entities

### Patient Types
- **Direct Arrivals**: Patients coming directly to a department from outside
- **Transfer Requests**: Patients already in one department, waiting to move to another
- **Inpatients**: Patients currently occupying beds in departments

### Data Structures
```
Entity: Cohort
- cohort_id: group identifier
- count: number of patients in this arrival group
- wait_hours: how long they've been waiting

Entity: Request (Transfer)
- req_id: request identifier
- source: sending department
- dest: receiving department
- count: number of patients
- request_time: when request created
- eligible_time: earliest time it can be accepted (request_time + 1)

Entity: Inpatient
- patient_id: unique identifier
- admitted_from: source (Direct, or another dept)
- hours_in_dept: time spent in current department
- required_service_hours: total service time needed
- severity_points: acuity level
```

---

## 3. System State at Each Hour

At each time step t, the system tracks:

### For Each Department:
1. **Inpatients** (in beds)
   - Count: occupancy
   - Ages: how many hours each has been in department
   - Service needs: hours remaining for each patient

2. **Direct Queue** (waiting for admission)
   - List of cohorts
   - Total count waiting
   - Wait ages (in hours)

3. **Incoming Transfer Requests** (from other departments)
   - List of pending requests
   - Which source departments they come from
   - Wait times since request creation

4. **Costs Accumulated**
   - Waiting cost (cost_rate × patient-hours waiting)
   - Staff cost (extra hires needed)
   - Diversion cost (ER patients diverted due to capacity)

---

## 4. Hourly Event Sequence

Each hour t (from 1 to 24), the following events occur **in order**:

### Event 1: Age Waiting Patients
```
For each department:
    For each cohort in direct queue:
        increment wait_hours by 1
```
**Effect**: Tracks how long patients have been waiting (increases urgency)

---

### Event 2: External Arrivals
```
For each department d:
    Sample arrivals ~ ARRIVAL_PROFILE[d][time_block]
    
    If d == "ER":
        For each arrival:
            If (diversion_threshold met):
                Divert patient (cost += DIVERSION_COST)
            Else:
                Add to ER direct queue
    Else:
        Add all arrivals to direct queue
```

**Note**: Diversion depends on:
- ER occupancy ≥ 25 (full)
- ER direct queue length ≥ threshold
- Policy parameter: diversion_queue_threshold

---

### Event 3: Staffing Decision
```
For each department d:
    total_waiting = direct_queue_count[d] + boarding_count[d]
    extra_staff[d] = compute_extra_staff(total_waiting, policy)
    cost_staff += EXTRA_STAFF_UNIT_COST × extra_staff[d]
```

**Logic**: More waiting patients → hire extra staff  
**Effect**: Increases bed throughput capacity

---

### Event 4: Service Completions
```
For each department d:
    For each inpatient:
        increment hours_in_dept by 1
    
    # Find patients ready to exit
    ready = patients where hours_in_dept ≥ required_service_hours
    
    # Throughput capacity
    capacity = BASE_COMPLETION_CAPACITY[d] + extra_staff[d]
    
    # Process exits (limited by capacity)
    exits = min(capacity, length(ready))
    Remove top 'exits' patients (oldest first)
    Store them in exiting_patients_by_src[d]
```

**Effect**: Service completions create downstream demand & free bed capacity

---

### Event 5: Create Transfer Requests
```
For each exiting patient from department src:
    Sample next_destination ~ ROUTING[src]
    
    If next_destination != "Exit":
        Create Request:
            - dest = next_destination
            - source = src
            - request_time = t
            - eligible_time = t + 1  (1-hour lead time for transfers)
        Add to incoming[dest]
    Else:
        Patient leaves hospital
```

**Effect**: Exiting patients create demand for downstream beds

---

### Event 6: Admission Decisions (Fill Free Beds)
```
For each department dest (in order):
    free_beds = BEDS[dest] - occupancy[dest]
    
    For each free bed:
        # Build candidate list
        candidates = []
        
        # Direct arrival candidate (oldest cohort)
        If direct_q[dest] not empty:
            oldest_cohort = max by wait_hours
            Add Direct Candidate:
                - wait_hours = oldest_cohort.wait_hours
                - expected_los = function of source, severity, congestion
        
        # Transfer request candidates (eligible ones only)
        For each request in incoming[dest]:
            If request.eligible_time ≤ t:
                Add Transfer Candidate:
                    - wait_hours = t - request.request_time
                    - source = request.source
                    - expected_los = function of source, severity, congestion
        
        # Rank candidates using POLICY
        chosen = rank_candidates(candidates, policy, dest)[0]
        
        # Admit!
        If chosen is direct_arrival:
            Remove 1 from chosen cohort
            Create inpatient in dest
            Sample required_service_hours
        Else (transfer):
            Decrement request count
            Mark boarding complete (remove from source)
            Create inpatient in dest with request details
```

**Key Detail**: Decision is based on **POLICY** parameters:
- `lambda_d`: weight for expected length of stay (bed clog penalty)
- `staff_threshold`: triggers extra staff hiring
- `diversion_queue_threshold`: triggers ER diversion

---

### Event 7: Calculate Waiting Costs
```
For each department d:
    total_waiting = direct_queue_count[d] + boarding_count[d]
    cost_waiting += WAIT_COST_RATE[d] × total_waiting
    waiting_exposure[d] += total_waiting
    
Record traces:
    occupancy_trace[d].append(len(inpatients[d]))
    queue_trace[d].append(total_waiting)
```

---

### Event 8: Cleanup
```
Remove empty cohorts and requests (count = 0)
```

---

## 5. Candidate Ranking (Admission Priority)

When a bed opens, the POLICY ranks candidates:

### Scoring Function
```
score = c_source × wait_hours - lambda_d × expected_los_destination

Where:
  c_source = WAIT_COST_RATE[source_dept]
  lambda_d = policy parameter
  expected_los = function of department, source, severity, occupancy
```

### Tie-breakers (in order)
1. Higher `c_source` (higher waiting cost = higher priority)
2. Longer `wait_hours` (longer waiting = higher priority)
3. Shorter `expected_los` (less bed-clogging = higher priority)

---

## 6. Output Metrics

At end of 24-hour simulation:

```
Results:
  - total_cost = cost_waiting + cost_staff + cost_diversion
  - cost_waiting: patient-hours waiting × cost rate
  - cost_staff: extra staff units hired × hourly rate
  - cost_diversion: number diverted × diversion penalty
  
  - diversions: total patients diverted from ER
  - waiting_exposure[d]: total patient-hours waiting in dept d
  - avg_queue_length[d]: average waiting count per hour
  - avg_wait_time[d]: average time spent waiting (Little's Law)
  - admissions[d]: total patients admitted to dept d
  
  Time Series:
  - occupancy_trace[d]: occupancy each hour (for plots)
  - queue_trace[d]: waiting count each hour (for plots)
```

---

## 7. Model Flow Diagram

```
START (t=1)
    ↓
[1] Age waiting patients
    ↓
[2] Sample external arrivals → Direct queue (or divert ER)
    ↓
[3] Decide extra staffing based on total waiting
    ↓
[4] Service completions (ready patients exit, limited by capacity)
    ↓
[5] Create transfer requests (exiting patients route to next dept)
    ↓
[6] ADMISSION DECISIONS (fill free beds using policy rankings)
    ↓
[7] Calculate hourly costs (waiting, staff, diversion)
    ↓
[8] Record occupancy & queue traces
    ↓
[9] Cleanup empty queues
    ↓
t = t + 1
    ↓
If t ≤ 24: GO TO [1]
Else: END → Return SimResult
```

---

## 8. Key Model Parameters (from config.py)

### Capacities
- ER: 25 beds
- Surgery: 9 beds
- CC: 18 beds
- SD: 30 beds

### Initial Occupancy (t=1)
- ER: 16 patients
- Surgery: 4 patients
- CC: 12 patients
- SD: 22 patients

### Service Times (in hours)
- **By department**: Different distributions for each dept
- **By source**: Different distributions depending on origin
  - e.g., ER→CC stays longer than Surgery→CC

### Arrival Patterns
- **Three time blocks**: early (hours 1-8), mid (9-16), late (17-24)
- **Poisson distributions**: Different intensities per block and department

### Costs
- Waiting cost: varies by department ($150/hr for ER, $3,750/hr for others)
- Extra staff: $40 per staff unit per hour
- Diversion: $5,000 per diverted ER patient

### Routing Probabilities (after service)
Example for ER completions:
- Surgery: 6% probability
- CC: 14% probability
- SD: 14% probability
- Exit: 67% probability (leave hospital)

---

## 9. Policy-Driven Decision Making

The simulation's behavior is controlled by a **Policy** with:

```python
@dataclass
class Policy:
    lambda_d: Dict[str, float]              # Bed-clog penalty per dept
    staff_threshold: Dict[str, int]         # Queue size to trigger hiring
    staff_max_extra: Dict[str, int]         # Max extra staff per dept
    staff_step: Dict[str, int]              # Patients per extra staff unit
    diversion_queue_threshold: int          # ER queue size to trigger diversion
```

Different policy parameters create **different outcomes**:
- Low `lambda_d` → accept longest-waiting patients
- High `lambda_d` → avoid overcrowding destinations
- Higher `staff_threshold` → hire staff only when queue is long
- Higher `diversion_queue_threshold` → tolerate more ER queue before diverting

---

## 10. Stochasticity Sources

The simulation is **random** due to:
1. External arrival counts (sampled from Poisson)
2. Service hours required (sampled per patient)
3. Routing decisions (sampled from probability distributions)
4. Patient ordering in ready lists (random seed)

**Result**: Different random seeds produce different outcomes.  
**Policy Evaluation**: Run each policy multiple times, average the costs.

---

## Summary

This is a **discrete time, stochastic, process-based hospital simulation**:

- **Discrete Time**: Events occur at 1-hour intervals
- **Stochastic**: Random arrivals, service times, routing
- **Process-Based**: Tracks individual patient flows through system
- **Policy-Driven**: Hospital decisions controlled by optimization parameters
- **Multi-Objective**: Minimizes waiting cost, reduces overcrowding, manages diversion

The goal is to **find optimal policies** that minimize total cost while maintaining quality of care.
