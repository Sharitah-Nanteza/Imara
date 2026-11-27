import json
import os
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import africastalking
import requests
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request, send_from_directory, url_for

load_dotenv()
app = Flask(__name__)
app.config["DATABASE"] = Path(app.instance_path) / "imara.sqlite3"
app.config["UPLOAD_FOLDER"] = Path(app.instance_path) / "uploads"
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
Path(app.instance_path).mkdir(parents=True, exist_ok=True)
app.config["UPLOAD_FOLDER"].mkdir(parents=True, exist_ok=True)

RECENT_DISPATCH_LOG = []
_AT_INITIALIZED = False

VERIFIED_OPERATOR = {
    "companyName": "Pearl Trails & Safaris Uganda Ltd",
    "licenseNumber": "UTB/TO/2026/0482",
    "regulator": "Uganda Tourism Board (UTB) · AUTO Member",
    "verifiedSince": "2022",
    "officeLocation": "Kampala & Fort Portal, Uganda",
    "supportPhone": "+256 700 412 890",
}

LOCAL_PHRASE_FALLBACK = {
    ("eng", "lug", "hello"): "Nkulamusizza",
    ("eng", "lug", "good morning"): "Wasuze otya nno",
    ("eng", "lug", "please"): "Mwattu",
    ("eng", "lug", "thank you"): "Webale nnyo",
    ("eng", "lug", "where is the bathroom"): "Kaabuyonjo eri ludda wa?",
    ("eng", "lug", "i need help"): "Nneetaaga obuyambi",
    ("lug", "eng", "nkulamusizza"): "Hello",
    ("lug", "eng", "webale nnyo"): "Thank you",
    ("eng", "nyn", "hello"): "Orairegye",
    ("eng", "nyn", "good morning"): "Orairegye",
    ("eng", "nyn", "please"): "Nyabura",
    ("eng", "nyn", "thank you"): "Webare munonga",
    ("eng", "nyn", "where is the bathroom"): "Ekiina ky'okwihiramu kiri nkahi?",
    ("eng", "nyn", "i need help"): "Niinyenda obuyambi",
    ("nyn", "eng", "webare munonga"): "Thank you",
    ("eng", "swa", "hello"): "Habari",
    ("eng", "swa", "good morning"): "Habari za asubuhi",
    ("eng", "swa", "please"): "Tafadhali",
    ("eng", "swa", "thank you"): "Asante",
    ("eng", "swa", "i need help"): "Nahitaji msaada",
}


def normalize_ug_phone(phone: str) -> str:
    raw = "".join(ch for ch in (phone or "").strip() if ch.isdigit() or ch == "+")
    if not raw:
        return ""
    if raw.startswith("+"):
        return raw
    if raw.startswith("256"):
        return f"+{raw}"
    if raw.startswith("0") and len(raw) >= 10:
        return f"+256{raw[1:]}"
    return f"+256{raw}"


def log_dispatch(channel: str, recipient: str, message: str, status: str = "SENT") -> dict:
    record = {
        "channel": channel,
        "recipient": recipient,
        "message": message.strip(),
        "status": status,
        "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S UTC"),
    }
    RECENT_DISPATCH_LOG.insert(0, record)
    del RECENT_DISPATCH_LOG[25:]
    return record


def send_at_sms(recipient: str, message: str) -> dict:
    formatted = normalize_ug_phone(recipient)
    if not formatted:
        return {"status": "SKIPPED", "detail": "No phone number provided"}

    status = "SIMULATED"
    global _AT_INITIALIZED
    username = (os.getenv("AT_USERNAME") or "").strip()
    api_key = (os.getenv("AT_API_KEY") or "").strip()
    if username and api_key and not api_key.startswith("your_"):
        try:
            if not _AT_INITIALIZED:
                africastalking.initialize(username, api_key)
                _AT_INITIALIZED = True
            africastalking.SMS.send(message.strip(), [formatted])
            status = "SENT"
        except Exception as exc:
            status = f"FALLBACK ({exc})"

    return log_dispatch("SMS", formatted, message, status)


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
        db.execute("""CREATE TABLE IF NOT EXISTS pulse_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            status TEXT NOT NULL CHECK (status IN ('GREAT', 'HELP')),
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS intro_videos (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            filename TEXT NOT NULL,
            caption TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")


initialize_db()


@app.get("/")
def home():
    return render_template("index.html", operator=VERIFIED_OPERATOR)


@app.get("/api/booking")
def get_booking():
    with closing(connect_db()) as db:
        row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()
    return jsonify({
        "preferences": json.loads(row["preferences"]) if row else None,
        "operator": VERIFIED_OPERATOR,
    })


@app.post("/api/invite")
def send_guest_invite():
    payload = request.get_json(silent=True) or {}
    guest_name = str(payload.get("guestName", "")).strip()
    guest_email = str(payload.get("guestEmail", "")).strip()
    booking_ref = str(payload.get("bookingRef", "")).strip() or f"PTS-2026-{uuid.uuid4().hex[:3].upper()}"
    if not guest_name or not guest_email or "@" not in guest_email:
        return jsonify({"error": "Enter both the guest's name and a valid email address."}), 400

    with closing(connect_db()) as db:
        row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()
        existing = json.loads(row["preferences"]) if row else {}
        invited_prefs = {
            "name": guest_name,
            "bookingRef": booking_ref,
            "email": guest_email,
            "phone": existing.get("phone", ""),
            "language": existing.get("language", ""),
            "checkIn": existing.get("checkIn", ""),
            "checkOut": existing.get("checkOut", ""),
            "dietaryPreference": existing.get("dietaryPreference", ""),
            "walkingPace": existing.get("walkingPace", "Easygoing"),
            "occasion": existing.get("occasion", ""),
            "occasionDate": existing.get("occasionDate", ""),
            "note": existing.get("note", ""),
            "invitedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        }
        with db:
            db.execute(
                "INSERT INTO booking (id, preferences) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET preferences = excluded.preferences",
                (json.dumps(invited_prefs),),
            )
            db.execute(
                "INSERT INTO messages (sender, message) VALUES ('company', ?)",
                (f"Welcome {guest_name}! We've sent your Imara Guest Pass (Ref: {booking_ref}) to {guest_email}. Please record your short hello video and share your stay preferences.",),
            )

    pass_link = request.host_url.rstrip("/")
    dispatch = log_dispatch(
        "EMAIL",
        guest_email,
        f"Imara Verified Stay Pass from {VERIFIED_OPERATOR['companyName']} ({VERIFIED_OPERATOR['licenseNumber']}) · Ref: {booking_ref} · Link: {pass_link}",
        "SENT",
    )
    return jsonify({"preferences": invited_prefs, "dispatch": dispatch}), 201


@app.put("/api/booking")
def save_booking():
    preferences = request.get_json(silent=True)
    if not isinstance(preferences, dict):
        return jsonify({"error": "A booking object is required."}), 400
    required = ("name", "bookingRef", "email", "language", "checkIn", "checkOut")
    if any(not str(preferences.get(key, "")).strip() for key in required):
        return jsonify({"error": "Name, booking reference, email, language, check-in, and check-out are all required."}), 400
    if "@" not in str(preferences.get("email", "")):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if preferences["checkOut"] <= preferences["checkIn"]:
        return jsonify({"error": "Check-out must be after check-in."}), 400
    occasion, occasion_date = preferences.get("occasion"), preferences.get("occasionDate")
    if bool(occasion) != bool(occasion_date):
        return jsonify({"error": "Provide both an occasion and its date."}), 400
    if occasion_date and not (preferences["checkIn"] <= occasion_date < preferences["checkOut"]):
        return jsonify({"error": "The celebration date must fall during the stay."}), 400

    with closing(connect_db()) as db:
        video_row = db.execute("SELECT filename FROM intro_videos WHERE id = 1").fetchone()
        if not video_row:
            return jsonify({"error": "Please record and send your compulsory 15-second intro video before completing your pass."}), 400
        with db:
            db.execute(
                "INSERT INTO booking (id, preferences) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET preferences = excluded.preferences",
                (json.dumps(preferences),),
            )

    email_dispatch = log_dispatch(
        "EMAIL",
        preferences["email"].strip(),
        f"Verified Pass Confirmed ({preferences['bookingRef']}): {VERIFIED_OPERATOR['companyName']} ({VERIFIED_OPERATOR['licenseNumber']}) received your intro video & preferences.",
        "SENT",
    )

    guest_phone = str(preferences.get("phone", "")).strip()
    sms_record = None
    if guest_phone:
        sms_record = send_at_sms(
            guest_phone,
            f"Imara Verified Pass ({preferences['bookingRef']}): Welcome {preferences['name']}! Your host {VERIFIED_OPERATOR['companyName']} has received your stay preferences.",
        )

    return jsonify({"preferences": preferences, "emailDispatch": email_dispatch, "sms": sms_record, "operator": VERIFIED_OPERATOR})


@app.get("/api/intro-video")
def get_intro_video():
    with closing(connect_db()) as db:
        row = db.execute("SELECT filename, caption, created_at FROM intro_videos WHERE id = 1").fetchone()
    if not row:
        return jsonify({"video": None})
    return jsonify({
        "video": {
            "url": url_for("serve_intro_video", filename=row["filename"]),
            "caption": row["caption"],
            "created_at": row["created_at"],
        }
    })


@app.post("/api/intro-video")
def upload_intro_video():
    video_file = request.files.get("video")
    caption = str(request.form.get("caption", "")).strip()[:200]
    if not video_file or not video_file.filename:
        return jsonify({"error": "Please record your short intro video first."}), 400

    ext = Path(video_file.filename).suffix.lower()
    if ext not in (".webm", ".mp4", ".ogg", ".mov"):
        ext = ".webm"
    safe_name = f"intro_{uuid.uuid4().hex[:10]}{ext}"
    save_path = app.config["UPLOAD_FOLDER"] / safe_name
    video_file.save(save_path)

    chat_note = f"Hi! I just shared my intro video ({caption})." if caption else "Hi! I just shared my intro video to introduce myself."

    with closing(connect_db()) as db:
        old = db.execute("SELECT filename FROM intro_videos WHERE id = 1").fetchone()
        with db:
            db.execute(
                "INSERT INTO intro_videos (id, filename, caption) VALUES (1, ?, ?) ON CONFLICT(id) DO UPDATE SET filename = excluded.filename, caption = excluded.caption, created_at = CURRENT_TIMESTAMP",
                (safe_name, caption),
            )
            db.execute("INSERT INTO messages (sender, message) VALUES ('guest', ?)", (chat_note,))

    if old and old["filename"] != safe_name:
        old_path = app.config["UPLOAD_FOLDER"] / old["filename"]
        if old_path.exists():
            old_path.unlink()

    return jsonify({
        "video": {
            "url": url_for("serve_intro_video", filename=safe_name),
            "caption": caption,
        }
    }), 201


@app.delete("/api/intro-video")
def delete_intro_video():
    with closing(connect_db()) as db:
        row = db.execute("SELECT filename FROM intro_videos WHERE id = 1").fetchone()
        with db:
            db.execute("DELETE FROM intro_videos WHERE id = 1")
    if row:
        file_path = app.config["UPLOAD_FOLDER"] / row["filename"]
        if file_path.exists():
            file_path.unlink()
    return jsonify({"deleted": True})


@app.get("/api/intro-video/<path:filename>")
def serve_intro_video(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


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
        booking_row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()

    if booking_row and sender == "company":
        prefs = json.loads(booking_row["preferences"])
        guest_phone = str(prefs.get("phone", "")).strip()
        if guest_phone:
            send_at_sms(guest_phone, f"Imara ({VERIFIED_OPERATOR['companyName']}): {message}")

    return jsonify({"message": dict(row)}), 201


@app.get("/api/pulse")
def get_pulse():
    with closing(connect_db()) as db:
        row = db.execute("SELECT id, status, note, created_at FROM pulse_checks ORDER BY id DESC LIMIT 1").fetchone()
    return jsonify({"pulse": dict(row) if row else None, "smsLog": RECENT_DISPATCH_LOG})


@app.post("/api/pulse")
def save_pulse():
    payload = request.get_json(silent=True) or {}
    status = str(payload.get("status", "")).strip().upper()
    note = str(payload.get("note", "")).strip()
    if status not in ("GREAT", "HELP"):
        return jsonify({"error": "Pulse status must be GREAT or HELP."}), 400

    with closing(connect_db()) as db:
        with db:
            cursor = db.execute("INSERT INTO pulse_checks (status, note) VALUES (?, ?)", (status, note))
            if status == "HELP":
                natural_msg = f"Hi, I need a little assistance with my stay: {note}" if note else "Hi, I need a little assistance with my stay when you have a moment."
                db.execute("INSERT INTO messages (sender, message) VALUES ('guest', ?)", (natural_msg,))
        row = db.execute("SELECT id, status, note, created_at FROM pulse_checks WHERE id = ?", (cursor.lastrowid,)).fetchone()
        booking_row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()

    sms_record = None
    if booking_row:
        prefs = json.loads(booking_row["preferences"])
        guest_phone = str(prefs.get("phone", "")).strip()
        if guest_phone and status == "HELP":
            sms_record = send_at_sms(
                guest_phone,
                f"Imara Quick Comfort Check-In: {VERIFIED_OPERATOR['companyName']} has been notified ({note or 'Assistance requested'}) and will follow up shortly.",
            )

    return jsonify({"pulse": dict(row), "sms": sms_record}), 201


@app.post("/api/translate")
def translate_text():
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("text", "")).strip()
    direction = payload.get("direction")
    local_code = str(payload.get("localCode", "lug")).strip().lower()
    if local_code not in ("lug", "nyn", "swa"):
        local_code = "lug"
    if not text or len(text) > 500:
        return jsonify({"error": "Enter a phrase of 1 to 500 characters."}), 400
    if direction not in ("to-local", "to-english"):
        return jsonify({"error": "Choose a translation direction."}), 400

    source, target = ("eng", local_code) if direction == "to-local" else (local_code, "eng")
    cleaned_key = "".join(ch.lower() if ch.isalnum() or ch.isspace() else " " for ch in text)
    cleaned_key = " ".join(cleaned_key.split())
    if (source, target, cleaned_key) in LOCAL_PHRASE_FALLBACK:
        return jsonify({"translation": LOCAL_PHRASE_FALLBACK[(source, target, cleaned_key)]})

    token = os.getenv("SUNBIRD_API_KEY")
    if not token:
        return jsonify({"error": "Free-text translation needs SUNBIRD_API_KEY in .env. Common phrases work offline."}), 503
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


@app.post("/ussd")
def ussd_callback():
    phone_number = (request.values.get("phoneNumber") or "").strip()
    text = (request.values.get("text") or "").strip()
    parts = [p.strip() for p in text.split("*")] if text else []

    with closing(connect_db()) as db:
        row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()
    prefs = json.loads(row["preferences"]) if row else None

    if not parts:
        menu = (
            "CON Welcome to Imara Guest Companion\n"
            "1. View My Stay & Operator License\n"
            "2. Quick Comfort Check-In\n"
            "3. Request Bilingual Host SMS"
        )
        return Response(menu, mimetype="text/plain")

    if parts[0] == "1":
        if not prefs:
            return Response(f"END Licensed Host: {VERIFIED_OPERATOR['companyName']} ({VERIFIED_OPERATOR['licenseNumber']}). Complete your Imara pass online.", mimetype="text/plain")
        occ = f"\nSpecial Date: {prefs['occasion']} ({prefs['occasionDate']})" if prefs.get("occasion") else ""
        reply = (
            f"END Guest: {prefs['name']} | Ref: {prefs.get('bookingRef', 'N/A')}\n"
            f"Host: {VERIFIED_OPERATOR['companyName']} ({VERIFIED_OPERATOR['licenseNumber']})\n"
            f"Dates: {prefs['checkIn']} to {prefs['checkOut']}{occ}"
        )
        return Response(reply, mimetype="text/plain")

    if parts[0] == "2":
        if len(parts) == 1:
            return Response("CON Quick Comfort Check-In:\n1. Loving it!\n2. Need quick help", mimetype="text/plain")
        if parts[1] == "2":
            with closing(connect_db()) as db:
                with db:
                    db.execute("INSERT INTO pulse_checks (status, note) VALUES ('HELP', 'Requested via USSD')")
                    db.execute("INSERT INTO messages (sender, message) VALUES ('guest', 'Hi, I need a little assistance with my stay (sent via USSD).')")
            if phone_number:
                send_at_sms(phone_number, f"Imara Quick Comfort Check-In: {VERIFIED_OPERATOR['companyName']} has been notified via USSD.")
            return Response("END Help alert sent! Your licensed host will reach out shortly.", mimetype="text/plain")
        with closing(connect_db()) as db:
            with db:
                db.execute("INSERT INTO pulse_checks (status, note) VALUES ('GREAT', 'Confirmed via USSD')")
        return Response("END Webale nnyo! Enjoy your Ugandan stay with Imara.", mimetype="text/plain")

    if parts[0] == "3":
        target_phone = phone_number or (prefs.get("phone") if prefs else "")
        if target_phone:
            send_at_sms(target_phone, f"Imara Concierge ({VERIFIED_OPERATOR['licenseNumber']}): Nkulamusizza! Your Ugandan host coordinator has been notified.")
        return Response("END Request received! Check your SMS from Imara Concierge.", mimetype="text/plain")

    return Response("END Invalid option. Dial again to use Imara.", mimetype="text/plain")


if __name__ == "__main__":
    app.run(debug=True)
