# 🎓 AI Smart Timetable Generator

A full-stack web application that **automatically generates optimized class timetables** 
using a constraint-based backtracking solver — no manual scheduling needed.

## Features

| Module | What it handles |
|--------|----------------|
| 👨‍🏫 Teachers | Name, subjects taught, availability days, max weekly hours |
| 📚 Subjects | Name, hours per week, lab/lecture flag |
| 🏫 Classrooms | Normal rooms and lab rooms with capacity |
| 👥 Sections | Multiple class sections, each gets its own timetable |
| ⚙️ Constraints | Max teacher daily hours, lab assignment rules |
| 📊 Results | Interactive timetable grid + teacher load chart + CSV export |

## Quick Start

### 1. Install dependencies
```bash
pip install flask pandas numpy
```

### 2. Run the app
```bash
cd timetable_app
python app.py
```

### 3. Open your browser
```
http://localhost:5000
```

### 4. Try sample data
Click **"Load sample data"** on the Constraints page to instantly populate 
5 teachers, 7 subjects, 5 rooms, and 2 sections — then hit Generate.

---

## How the Solver Works

The backend uses a **backtracking constraint-satisfaction algorithm**:

1. All required sessions are computed (section × subject × hours_per_week)
2. Sessions are shuffled randomly (for variety across runs)
3. For each session, the solver tries every (day, slot, teacher, room) combination
4. A placement is valid only if:
   - The section slot is free
   - The teacher is available and not over their daily/weekly limit
   - The room is free and matches the lab/lecture requirement
5. If no placement works, it backtracks and tries different combinations
6. Up to 5 random orderings are attempted before raising an infeasibility error

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/` | Serves the web UI |
| POST | `/api/generate` | Accepts JSON payload, returns timetable |
| GET | `/api/sample` | Returns sample input data |

## Project Structure

```
timetable_app/
├── app.py           ← Flask backend + scheduling engine
├── static/
│   └── index.html   ← Full frontend (single-file SPA)
└── README.md
```
