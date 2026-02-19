# 🏥 Hospital of Waterloo Frontend - Quick Start Guide

## ⚡ Quick Start (2 Steps)

### Step 1: Install Flask
```bash
pip install -r requirements.txt
```

### Step 2: Run the Dashboard
```bash
python app.py
```

Then open your browser to: **http://localhost:5000**

---

## 🎯 Using the Dashboard

### Department Selection
- **Emergency Department** (Light Red) - ER
- **Surgery** (Light Teal) - Surgical dept
- **Critical Care** (Light Purple) - CCU
- **Step Down** (Light Dark Blue) - Recovery

### Reading the Metrics

When you click a department, you'll see:

1. **Arrivals Waiting** - Direct patients in the queue
2. **Requests Waiting** - Pending transfer requests from other departments
3. **Total Admissions** - Number of patients admitted to this dept
4. **Bed Occupancy** - Visual bar showing bed usage

### Status Light 🚨

The blinking status light shows your department's health:

- 🔴 **RED** (Blinking fast) - Critical condition
  - Over 90% bed occupancy, OR
  - More than 5 requests waiting
  - → Need to accept patients urgently

- 🟡 **YELLOW** (Blinking medium) - Caution
  - 70-90% bed occupancy, OR
  - 2-5 requests waiting
  - → Monitor closely

- 🟢 **GREEN** (Blinking slow) - Healthy
  - Under 70% occupancy AND
  - Less than 2 requests waiting
  - → Operating smoothly

### Controls

- **Refresh Data** - Manually update all metrics
- **New Simulation** - Run a fresh simulation with a different random seed
- **Auto-refresh** - Toggle automatic 5-second updates

---

## 🚀 Features

✅ Click department tabs to instantly switch views  
✅ Real-time metrics for arrivals and transfer requests  
✅ Visual bed occupancy progress bar  
✅ Blinking health indicator light (red/yellow/green)  
✅ Next patient recommendation when beds open  
✅ Run new simulations with random seeds  
✅ Auto-refresh every 5 seconds  
✅ Fully responsive design  

Enjoy managing your Hospital of Waterloo! 🏥✨
