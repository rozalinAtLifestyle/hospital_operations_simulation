# Policy Comparison: Results and Interpretation

## Setup
- Horizon: 24 hours
- Replications: 30 seeds (`0..29`)
- Staffing controls fixed:
  - `staff_threshold = 0` for all departments
  - `staff_max_extra = 0` for all departments (no extra hiring)
  - `staff_step = 5`
- Diversion control fixed:
  - `diversion_queue_threshold = 10`

## Results (means over replications)

| Policy | Mean Total Cost | Mean Waiting Cost | Mean Staff Cost | Mean Diversion Cost | Mean Diversions |
|---|---:|---:|---:|---:|---:|
| A (ER-first) | 832,748.33 | 533,915.00 | 0.00 | 298,833.33 | 59.77 |
| B (FIFO) | 693,790.00 | 395,290.00 | 0.00 | 298,500.00 | 59.70 |
| C (Cost-only, lambda=0) | 602,483.33 | 298,150.00 | 0.00 | 304,333.33 | 60.87 |
| D (Chosen: ER0,Surgery0,CC50,SD100) | 588,671.67 | 289,005.00 | 0.00 | 299,666.67 | 59.93 |

## Ranking by Mean Total Cost (best to worst)
1. D (Chosen: ER0,Surgery0,CC50,SD100): 588,671.67
2. C (Cost-only, lambda=0): 602,483.33
3. B (FIFO): 693,790.00
4. A (ER-first): 832,748.33
