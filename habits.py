from datetime import date, timedelta
import os
import sqlite3

from flask import Blueprint, jsonify, request

habits_bp = Blueprint("habits", __name__)
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "habits.db")
FREQUENCIES = ("daily", "weekly", "monthly", "yearly")


def connect():
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    return db


def setup():
    db = connect()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS habits (
            id        INTEGER PRIMARY KEY,
            name      TEXT NOT NULL,
            frequency TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS checkins (
            habit_id INTEGER NOT NULL REFERENCES habits(id),
            period   TEXT NOT NULL,
            UNIQUE (habit_id, period)
        );
    """)
    db.close()


def period_start(frequency, day):
    """The first day of the day/week/month/year that `day` falls in."""
    if frequency == "weekly":
        day = day - timedelta(days=day.weekday())   # back to Monday
    elif frequency == "monthly":
        day = day.replace(day=1)
    elif frequency == "yearly":
        day = day.replace(month=1, day=1)
    return day.isoformat()


@habits_bp.route("/habits", methods=["POST"])
def add_habit():
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    frequency = data.get("frequency")
    if not name or frequency not in FREQUENCIES:
        return jsonify({"error": "add a name and a valid frequency"}), 400
    db = connect()
    cur = db.execute("INSERT INTO habits (name, frequency) VALUES (?, ?)", (name, frequency))
    db.commit()
    db.close()
    return jsonify({"id": cur.lastrowid, "name": name, "frequency": frequency}), 201


@habits_bp.route("/habits")
def list_habits():
    db = connect()
    habits = [dict(row) for row in db.execute("SELECT * FROM habits ORDER BY id")]
    db.close()
    return jsonify(habits)

@habits_bp.route("/habits/<int:habit_id>/check", methods=["POST"])
def check_habit(habit_id):
    db = connect()
    habit = db.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
    # 1. if habit is None: close db and return a 404
    # 2. work out the period (habit["frequency"] gives you the frequency)
    # 3. INSERT OR IGNORE a row into checkins, then commit and close
    # 4. return the habit_id and period as JSON

setup()
