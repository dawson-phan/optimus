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


@habits_bp.route("/habits/<int:habit_id>", methods=["PATCH"])
def rename_habit(habit_id):
    name = ((request.get_json(silent=True) or {}).get("name") or "").strip()
    if not name:
        return jsonify({"error": "a habit needs a name"}), 400
    db = connect()
    cur = db.execute("UPDATE habits SET name = ? WHERE id = ?", (name, habit_id))
    db.commit()
    db.close()
    if cur.rowcount == 0:
        return jsonify({"error": "that habit doesn't exist"}), 404
    return jsonify({"id": habit_id, "name": name})


@habits_bp.route("/habits/<int:habit_id>", methods=["DELETE"])
def delete_habit(habit_id):
    """Deletes the habit and its whole history."""
    db = connect()
    db.execute("DELETE FROM checkins WHERE habit_id = ?", (habit_id,))
    db.execute("DELETE FROM habits WHERE id = ?", (habit_id,))
    db.commit()
    db.close()
    return jsonify({"status": "deleted"})


@habits_bp.route("/habits/<int:habit_id>/check", methods=["DELETE"])
def uncheck_habit(habit_id):
    """Undo a check-off for the current day/week/month/year."""
    db = connect()
    habit = db.execute("SELECT frequency FROM habits WHERE id = ?", (habit_id,)).fetchone()
    if habit is None:
        db.close()
        return jsonify({"error": "that habit doesn't exist"}), 404
    period = period_start(habit["frequency"], date.today())
    db.execute("DELETE FROM checkins WHERE habit_id = ? AND period = ?", (habit_id, period))
    db.commit()
    db.close()
    return jsonify({"habit_id": habit_id, "period": period})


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
    for h in habits:
        rows = db.execute("SELECT period FROM checkins WHERE habit_id = ? ORDER BY period", (h["id"],))
        h["checkins"] = [row["period"] for row in rows]
        h["done"] = period_start(h["frequency"], date.today()) in h["checkins"]
    db.close()
    return jsonify(habits)


@habits_bp.route("/habits/<int:habit_id>/check", methods=["POST"])
def check_habit(habit_id):
    db = connect()
    habit = db.execute("SELECT * FROM habits WHERE id = ?", (habit_id,)).fetchone()
    if habit is None:
        db.close()
        return jsonify({"error": "that habit doesn't exist"}), 404
    period = period_start(habit["frequency"], date.today())
    # OR IGNORE: checking it twice in the same period does nothing instead of crashing
    db.execute("INSERT OR IGNORE INTO checkins (habit_id, period) VALUES (?, ?)", (habit_id, period))
    db.commit()
    db.close()
    return jsonify({"habit_id": habit_id, "period": period})


setup()
