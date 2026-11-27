import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

load_dotenv()
app = Flask(__name__)
app.config["DATABASE"] = Path(app.instance_path) / "imara.sqlite3"
Path(app.instance_path).mkdir(parents=True, exist_ok=True)


def connect_db():
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    return connection


def initialize_db():
    with connect_db() as db:
        db.execute("CREATE TABLE IF NOT EXISTS booking (id INTEGER PRIMARY KEY CHECK (id = 1), preferences TEXT NOT NULL)")
        db.execute("""CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT NOT NULL CHECK (sender IN ('guest', 'company')),
            message TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")


initialize_db()


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/booking")
def get_booking():
    with closing(connect_db()) as db:
        row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()
    return jsonify({"preferences": json.loads(row["preferences"]) if row else None})


@app.put("/api/booking")
def save_booking():
    preferences = request.get_json(silent=True)
    if not isinstance(preferences, dict):
        return jsonify({"error": "A booking object is required."}), 400
    required = ("name", "language", "checkIn", "checkOut")
    if any(not str(preferences.get(key, "")).strip() for key in required):
        return jsonify({"error": "Name, language, check-in, and check-out are required."}), 400
    if preferences["checkOut"] <= preferences["checkIn"]:
        return jsonify({"error": "Check-out must be after check-in."}), 400
    occasion, occasion_date = preferences.get("occasion"), preferences.get("occasionDate")
    if bool(occasion) != bool(occasion_date):
        return jsonify({"error": "Provide both an occasion and its date."}), 400
    if occasion_date and not (preferences["checkIn"] <= occasion_date < preferences["checkOut"]):
        return jsonify({"error": "The celebration date must fall during the stay."}), 400
    with closing(connect_db()) as db:
        with db:
            db.execute("INSERT INTO booking (id, preferences) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET preferences = excluded.preferences", (json.dumps(preferences),))
    return jsonify({"preferences": preferences})


@app.get("/api/messages")
def get_messages():
    with closing(connect_db()) as db:
        rows = db.execute("SELECT id, sender, message, created_at FROM messages ORDER BY id").fetchall()
    return jsonify({"messages": [dict(row) for row in rows]})


@app.post("/api/messages")
def send_message():
    payload = request.get_json(silent=True) or {}
    sender, message = payload.get("sender"), str(payload.get("message", "")).strip()
    if sender not in ("guest", "company"):
        return jsonify({"error": "Sender must be guest or company."}), 400
    if not message or len(message) > 2000:
        return jsonify({"error": "Message must contain 1 to 2000 characters."}), 400
    with closing(connect_db()) as db:
        with db:
            cursor = db.execute("INSERT INTO messages (sender, message) VALUES (?, ?)", (sender, message))
        row = db.execute("SELECT id, sender, message, created_at FROM messages WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return jsonify({"message": dict(row)}), 201


@app.post("/api/translate")
def translate_text():
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("text", "")).strip()
    direction = payload.get("direction")
    if not text or len(text) > 500:
        return jsonify({"error": "Enter a phrase of 1 to 500 characters."}), 400
    if direction not in ("to-local", "to-english"):
        return jsonify({"error": "Choose a translation direction."}), 400
    token = os.getenv("SUNBIRD_API_KEY")
    if not token:
        return jsonify({"error": "Free-text Swahili translation needs SUNBIRD_API_KEY in your .env file. The phrasebook still works without it."}), 503
    source, target = ("eng", "swa") if direction == "to-local" else ("swa", "eng")
    try:
        response = requests.post(
            "https://api.sunbird.ai/tasks/translate",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            json={"source_language": source, "target_language": target, "text": text},
            timeout=25,
        )
        response.raise_for_status()
        result = response.json().get("output", {}).get("translated_text")
        if not result:
            return jsonify({"error": "The translation service returned no translation."}), 502
        return jsonify({"translation": result})
    except requests.RequestException:
        return jsonify({"error": "The translation service is unavailable right now. Please try again."}), 502


if __name__ == "__main__":
    app.run(debug=True)
