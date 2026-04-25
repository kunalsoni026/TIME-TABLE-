"""
AI Smart Timetable Generator
Flask backend with constraint-based scheduling engine
"""

from flask import Flask, request, jsonify, render_template_string, send_from_directory
import json, random, copy, itertools
from collections import defaultdict
import os

app = Flask(__name__, static_folder="static")

# ─────────────────────────────────────────────
#  SCHEDULING ENGINE
# ─────────────────────────────────────────────

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
SLOTS = ["8:00-9:00", "9:00-10:00", "10:00-11:00", "11:00-12:00",
         "12:00-1:00", "2:00-3:00", "3:00-4:00", "4:00-5:00"]
LUNCH = "1:00-2:00"


def generate_timetable(data: dict) -> dict:
    """
    Core scheduling algorithm using backtracking + constraint propagation.
    Returns a timetable dict or raises ValueError on infeasibility.
    """
    teachers   = data["teachers"]          # [{name, subjects, availability, max_hours}]
    subjects   = data["subjects"]          # [{name, hours_per_week, needs_lab}]
    classrooms = data["classrooms"]        # [{name, is_lab, capacity}]
    sections   = data["sections"]          # ["A","B","C", ...]
    constraints = data.get("constraints", {})

    # Build quick-lookup structures
    teacher_by_name = {t["name"]: t for t in teachers}
    room_by_name    = {r["name"]: r for r in classrooms}
    subject_by_name = {s["name"]: s for s in subjects}

    labs    = [r["name"] for r in classrooms if r.get("is_lab")]
    rooms   = [r["name"] for r in classrooms if not r.get("is_lab")]

    # Slot indices (day, slot_idx) — lunch slot excluded
    all_slots = [(d, s) for d in DAYS for s in range(len(SLOTS))]

    # ── State: timetable[section][day][slot] = {subject, teacher, room}
    timetable = {sec: {d: [None]*len(SLOTS) for d in DAYS} for sec in sections}

    # Tracking hours per teacher per day (for max-daily-hours constraint)
    teacher_day_hours   = defaultdict(lambda: defaultdict(int))
    teacher_total_hours = defaultdict(int)
    teacher_slot_used   = set()   # (teacher, day, slot)
    room_slot_used      = set()   # (room, day, slot)

    # ── Build required sessions list
    sessions = []  # (section, subject, teacher_name, needs_lab, session_type)
    for sec in sections:
        for subj in subjects:
            sname = subj["name"]
            hrs   = subj.get("hours_per_week", 2)
            needs_lab = subj.get("needs_lab", False)

            # Pick a teacher who teaches this subject
            eligible = [t for t in teachers if sname in t.get("subjects", [])]
            if not eligible:
                raise ValueError(f"No teacher available for subject '{sname}'")

            for _ in range(hrs):
                sessions.append({
                    "section": sec,
                    "subject": sname,
                    "eligible_teachers": [t["name"] for t in eligible],
                    "needs_lab": needs_lab,
                })

    # Shuffle for variety
    random.shuffle(sessions)

    def can_place(session, day, slot_idx, teacher_name, room_name):
        sec = session["section"]
        # Section already has a class at this slot
        if timetable[sec][day][slot_idx] is not None:
            return False
        # Teacher busy
        if (teacher_name, day, slot_idx) in teacher_slot_used:
            return False
        # Room busy
        if (room_name, day, slot_idx) in room_slot_used:
            return False
        # Teacher availability
        t = teacher_by_name[teacher_name]
        avail = t.get("availability", DAYS)
        if day not in avail:
            return False
        # Max hours per day for teacher
        max_daily = constraints.get("max_teacher_daily_hours", 4)
        if teacher_day_hours[teacher_name][day] >= max_daily:
            return False
        # Max total hours for teacher
        max_total = t.get("max_hours", 20)
        if teacher_total_hours[teacher_name] >= max_total:
            return False
        # Lab requirement
        r = room_by_name[room_name]
        if session["needs_lab"] and not r.get("is_lab"):
            return False
        if not session["needs_lab"] and r.get("is_lab"):
            return False
        return True

    def place(session, day, slot_idx, teacher_name, room_name):
        sec = session["section"]
        timetable[sec][day][slot_idx] = {
            "subject": session["subject"],
            "teacher": teacher_name,
            "room": room_name,
            "is_lab": session["needs_lab"],
        }
        teacher_slot_used.add((teacher_name, day, slot_idx))
        room_slot_used.add((room_name, day, slot_idx))
        teacher_day_hours[teacher_name][day] += 1
        teacher_total_hours[teacher_name] += 1

    def unplace(session, day, slot_idx, teacher_name, room_name):
        sec = session["section"]
        timetable[sec][day][slot_idx] = None
        teacher_slot_used.discard((teacher_name, day, slot_idx))
        room_slot_used.discard((room_name, day, slot_idx))
        teacher_day_hours[teacher_name][day] -= 1
        teacher_total_hours[teacher_name] -= 1

    # ── Backtracking solver
    def solve(idx):
        if idx == len(sessions):
            return True
        session = sessions[idx]
        pool_rooms = labs if session["needs_lab"] else rooms
        if not pool_rooms:
            pool_rooms = [r["name"] for r in classrooms]

        slots_shuffled = list(all_slots)
        random.shuffle(slots_shuffled)

        for (day, slot_idx) in slots_shuffled:
            teachers_shuffled = list(session["eligible_teachers"])
            random.shuffle(teachers_shuffled)
            rooms_shuffled = list(pool_rooms)
            random.shuffle(rooms_shuffled)
            for teacher_name in teachers_shuffled:
                for room_name in rooms_shuffled:
                    if can_place(session, day, slot_idx, teacher_name, room_name):
                        place(session, day, slot_idx, teacher_name, room_name)
                        if solve(idx + 1):
                            return True
                        unplace(session, day, slot_idx, teacher_name, room_name)
        return False

    # Try up to 5 random orderings
    for attempt in range(5):
        random.shuffle(sessions)
        # Reset state
        timetable = {sec: {d: [None]*len(SLOTS) for d in DAYS} for sec in sections}
        teacher_day_hours.clear()
        teacher_total_hours.clear()
        teacher_slot_used.clear()
        room_slot_used.clear()
        if solve(0):
            break
    else:
        raise ValueError("Could not generate a feasible timetable. Try relaxing constraints or adding more teachers/rooms.")

    # ── Build output
    output = {}
    for sec in sections:
        output[sec] = {}
        for day in DAYS:
            output[sec][day] = []
            for si, slot_label in enumerate(SLOTS):
                entry = timetable[sec][day][si]
                output[sec][day].append({
                    "slot": slot_label,
                    "data": entry,   # None or {subject, teacher, room, is_lab}
                })
            # Insert lunch
            output[sec][day].insert(4, {
                "slot": LUNCH,
                "data": {"subject": "LUNCH BREAK", "teacher": "", "room": "", "is_lab": False, "is_lunch": True}
            })

    return {
        "timetable": output,
        "days": DAYS,
        "slots": SLOTS,
        "sections": sections,
        "stats": build_stats(timetable, teachers, subjects, sections),
    }


def build_stats(timetable, teachers, subjects, sections):
    stats = {"teacher_load": {}, "section_summary": {}}
    for t in teachers:
        count = sum(
            1
            for sec in sections
            for day in DAYS
            for slot in timetable[sec][day]
            if slot and slot.get("teacher") == t["name"]
        )
        stats["teacher_load"][t["name"]] = count

    for sec in sections:
        subj_count = defaultdict(int)
        for day in DAYS:
            for slot in timetable[sec][day]:
                if slot:
                    subj_count[slot["subject"]] += 1
        stats["section_summary"][sec] = dict(subj_count)

    return stats


# ─────────────────────────────────────────────
#  API ROUTES
# ─────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("static", "index.html")

@app.route("/api/generate", methods=["POST"])
def api_generate():
    try:
        data = request.get_json(force=True)
        result = generate_timetable(data)
        return jsonify({"success": True, "data": result})
    except ValueError as e:
        return jsonify({"success": False, "error": str(e)}), 400
    except Exception as e:
        return jsonify({"success": False, "error": f"Internal error: {str(e)}"}), 500

@app.route("/api/sample", methods=["GET"])
def api_sample():
    """Return a sample payload for quick testing."""
    sample = {
        "teachers": [
            {"name": "Dr. Sharma",  "subjects": ["Mathematics", "Statistics"], "availability": ["Monday","Tuesday","Wednesday","Thursday","Friday"], "max_hours": 18},
            {"name": "Prof. Gupta", "subjects": ["Physics", "Electronics"],    "availability": ["Monday","Tuesday","Wednesday","Thursday","Friday"], "max_hours": 18},
            {"name": "Ms. Verma",   "subjects": ["Chemistry", "Chem Lab"],     "availability": ["Monday","Wednesday","Friday"],                        "max_hours": 12},
            {"name": "Mr. Singh",   "subjects": ["English", "Communication"],  "availability": ["Monday","Tuesday","Wednesday","Thursday","Friday"], "max_hours": 16},
            {"name": "Dr. Patel",   "subjects": ["Computer Science", "CS Lab"],"availability": ["Monday","Tuesday","Wednesday","Thursday","Friday"], "max_hours": 20},
        ],
        "subjects": [
            {"name": "Mathematics",    "hours_per_week": 4, "needs_lab": False},
            {"name": "Physics",        "hours_per_week": 3, "needs_lab": False},
            {"name": "Chemistry",      "hours_per_week": 3, "needs_lab": False},
            {"name": "English",        "hours_per_week": 2, "needs_lab": False},
            {"name": "Computer Science","hours_per_week": 2,"needs_lab": False},
            {"name": "CS Lab",         "hours_per_week": 2, "needs_lab": True},
            {"name": "Chem Lab",       "hours_per_week": 2, "needs_lab": True},
        ],
        "classrooms": [
            {"name": "Room 101", "is_lab": False, "capacity": 60},
            {"name": "Room 102", "is_lab": False, "capacity": 60},
            {"name": "Room 103", "is_lab": False, "capacity": 60},
            {"name": "CS Lab",   "is_lab": True,  "capacity": 40},
            {"name": "Chem Lab", "is_lab": True,  "capacity": 30},
        ],
        "sections": ["Section A", "Section B"],
        "constraints": {
            "max_teacher_daily_hours": 4,
        }
    }
    return jsonify(sample)

if __name__ == "__main__":
    os.makedirs("static", exist_ok=True)
    print("\n🎓 AI Smart Timetable Generator")
    print("   → http://localhost:5000\n")
    app.run(debug=True, port=5000)
