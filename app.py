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
    ("lug", "eng", "nneetaaga obuyambi"): "I need help",
    ("lug", "eng", "twetaaga obuyambi"): "We need help",
    ("lug", "eng", "mmotoka yaffe eyonoonese"): "Our vehicle has broken down",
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
    ("swa", "eng", "nahitaji msaada"): "I need help",
    ("swa", "eng", "tunahitaji msaada"): "We need help",
    ("swa", "eng", "gari limeharibika"): "Our vehicle has broken down",
    ("fra", "eng", "bonjour"): "Hello",
    ("fra", "eng", "merci"): "Thank you",
    ("fra", "eng", "j ai besoin d aide"): "I need help",
    ("fra", "eng", "nous avons besoin d aide"): "We need help",
    ("fra", "eng", "notre voiture est en panne"): "Our vehicle has broken down",
    ("spa", "eng", "hola"): "Hello",
    ("spa", "eng", "gracias"): "Thank you",
    ("spa", "eng", "necesito ayuda"): "I need help",
    ("spa", "eng", "necesitamos ayuda"): "We need help",
    ("spa", "eng", "nuestro coche esta averiado"): "Our vehicle has broken down",
    ("deu", "eng", "hallo"): "Hello",
    ("deu", "eng", "danke"): "Thank you",
    ("deu", "eng", "ich brauche hilfe"): "I need help",
    ("deu", "eng", "wir brauchen hilfe"): "We need help",
    ("deu", "eng", "unser auto hat eine panne"): "Our vehicle has broken down",
}

USSD_LANG_CONFIG = {
    "1": {
        "code": "eng",
        "name": "English",
        "menu": (
            "CON Imara Companion (English)\n"
            "1. View My Stay & Operator License\n"
            "2. Quick Comfort Check-In\n"
            "3. Type a Concern / Message to Host"
        ),
        "comfort_prompt": "CON How is your stay going?\n1. Loving it!\n2. Need quick help",
        "great_end": "END Thank you! Glad you are enjoying your Ugandan stay with Imara.",
        "help_end": "END Help alert sent! Your licensed host will reach out shortly.",
        "type_prompt": "CON Type your concern or request in English:",
        "typed_end": "END Message received! Your licensed host has been alerted.",
        "sms_ack": "Imara ({lic}): We received your concern and your Ugandan host coordinator is reviewing it now.",
        "invalid": "END Invalid option. Dial again to use Imara.",
    },
    "2": {
        "code": "fra",
        "name": "French",
        "menu": (
            "CON Imara Compagnon (Français)\n"
            "1. Voir mon séjour et la licence\n"
            "2. Bilan confort rapide\n"
            "3. Écrire un message à l'hôte"
        ),
        "comfort_prompt": "CON Comment se passe votre séjour ?\n1. Tout est parfait !\n2. Besoin d'aide rapide",
        "great_end": "END Merci ! Profitez bien de votre séjour en Ouganda avec Imara.",
        "help_end": "END Alerte envoyée ! Votre hôte agréé va vous contacter.",
        "type_prompt": "CON Écrivez votre message en français (traduit en anglais pour l'hôte) :",
        "typed_end": "END Message envoyé et traduit en anglais pour votre hôte !",
        "sms_ack": "Imara ({lic}): Votre message a bien été transmis en anglais à votre coordinateur en Ouganda.",
        "invalid": "END Option invalide. Recomposez le code Imara.",
    },
    "3": {
        "code": "spa",
        "name": "Spanish",
        "menu": (
            "CON Imara Asistente (Español)\n"
            "1. Ver mi estancia y licencia\n"
            "2. Revisión rápida de comodidad\n"
            "3. Escribir un mensaje al anfitrión"
        ),
        "comfort_prompt": "CON ¿Cómo va su estancia?\n1. ¡Todo excelente!\n2. Necesito ayuda rápida",
        "great_end": "END ¡Gracias! Disfrute su estancia en Uganda con Imara.",
        "help_end": "END ¡Alerta enviada! Su anfitrión autorizado se comunicará pronto.",
        "type_prompt": "CON Escriba su mensaje en español (se traducirá al inglés):",
        "typed_end": "END ¡Mensaje enviado y traducido al inglés para su anfitrión!",
        "sms_ack": "Imara ({lic}): Su mensaje ha sido traducido al inglés y enviado a su coordinador en Uganda.",
        "invalid": "END Opción no válida. Marque de nuevo para usar Imara.",
    },
    "4": {
        "code": "deu",
        "name": "German",
        "menu": (
            "CON Imara Begleiter (Deutsch)\n"
            "1. Aufenthalt & Lizenz ansehen\n"
            "2. Schneller Komfort-Check-in\n"
            "3. Nachricht an Gastgeber schreiben"
        ),
        "comfort_prompt": "CON Wie verläuft Ihr Aufenthalt?\n1. Alles wunderbar!\n2. Schnelle Hilfe benötigt",
        "great_end": "END Vielen Dank! Genießen Sie Ihren Aufenthalt in Uganda mit Imara.",
        "help_end": "END Hilfe-Meldung gesendet! Ihr Gastgeber meldet sich in Kürze.",
        "type_prompt": "CON Schreiben Sie Ihr Anliegen auf Deutsch (wird ins Englische übersetzt):",
        "typed_end": "END Nachricht gesendet und für Ihren Gastgeber ins Englische übersetzt!",
        "sms_ack": "Imara ({lic}): Ihre Nachricht wurde ins Englische übersetzt und an Ihren Koordinator gesendet.",
        "invalid": "END Ungültige Auswahl. Bitte wählen Sie Imara erneut.",
    },
    "5": {
        "code": "swa",
        "name": "Swahili",
        "menu": (
            "CON Imara Msaidizi (Kiswahili)\n"
            "1. Angalia Safari na Leseni\n"
            "2. Hali ya Safari Yako\n"
            "3. Andika Ujumbe kwa Mwenyeji"
        ),
        "comfort_prompt": "CON Safari yako inaendeleaje?\n1. Nzuri sana!\n2. Nahitaji msaada wa haraka",
        "great_end": "END Asante! Furahia safari yako Uganda na Imara.",
        "help_end": "END Taarifa imetumwa! Mwenyeji wako atawasiliana nawe hivi punde.",
        "type_prompt": "CON Andika ujumbe wako kwa Kiswahili (utatafsiriwa kwa Kiingereza):",
        "typed_end": "END Ujumbe umetumwa na kutafsiriwa kwa Kiingereza kwa mwenyeji wako!",
        "sms_ack": "Imara ({lic}): Ujumbe wako umepokelewa na kutafsiriwa kwa Kiingereza kwa mwenyeji wako.",
        "invalid": "END Chaguo si sahihi. Piga tena kutumia Imara.",
    },
    "6": {
        "code": "lug",
        "name": "Luganda",
        "menu": (
            "CON Imara Omuyambi (Luganda)\n"
            "1. Laba Olugendo ne Layisinsi\n"
            "2. Embeera y'Olugendo\n"
            "3. Wandiika Obubaka eri Omukwanaganya"
        ),
        "comfort_prompt": "CON Olugendo lwo lutambula lutya?\n1. Luli bulungi nnyo!\n2. Nneetaaga obuyambi mangu",
        "great_end": "END Webale nnyo! Nyumirwa olugendo lwo mu Uganda ne Imara.",
        "help_end": "END Obubaka buweerezeddwa! Omukwanaganya wo ajja kukutuukirira mangu.",
        "type_prompt": "CON Wandiika ekikweraliikiriza mu Luganda (kijja kuvvuunulwa mu Lungereza):",
        "typed_end": "END Obubaka buweerezeddwa era buvvuunuddwa eri omukwanaganya wo!",
        "sms_ack": "Imara ({lic}): Webale! Obubaka bwo buvvuunuddwa ne buweerezebwa eri omukwanaganya wo.",
        "invalid": "END Okozesazza nnamba etali ntuufu. Ddamu okube.",
    },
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


def translate_to_english_helper(text: str, source_code: str) -> str:
    clean = text.strip()
    if not clean or source_code == "eng":
        return clean

    cleaned_key = "".join(ch.lower() if ch.isalnum() or ch.isspace() else " " for ch in clean)
    cleaned_key = " ".join(cleaned_key.split())
    if (source_code, "eng", cleaned_key) in LOCAL_PHRASE_FALLBACK:
        return LOCAL_PHRASE_FALLBACK[(source_code, "eng", cleaned_key)]

    token = (os.getenv("SUNBIRD_API_KEY") or "").strip()
    if token and not token.startswith("your_") and source_code in ("lug", "nyn", "swa"):
        try:
            response = requests.post(
                "https://api.sunbird.ai/tasks/translate",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                json={"source_language": source_code, "target_language": "eng", "text": clean},
                timeout=8,
            )
            response.raise_for_status()
            translated = response.json().get("output", {}).get("translated_text")
            if translated:
                return translated.strip()
        except requests.RequestException:
            pass

    word_map = {
        "fra": {
            "aide": "help", "besoin": "need", "voiture": "vehicle", "panne": "broken down",
            "retard": "delay", "hôtel": "hotel", "hotel": "hotel", "repas": "meal",
            "végétarien": "vegetarian", "malade": "sick", "guide": "guide", "urgence": "urgent",
            "chambre": "room", "eau": "water", "froid": "cold",
        },
        "spa": {
            "ayuda": "help", "necesito": "I need", "necesitamos": "we need", "coche": "vehicle",
            "averiado": "broken down", "retraso": "delay", "hotel": "hotel", "comida": "meal",
            "vegetariano": "vegetarian", "enfermo": "sick", "guía": "guide", "guia": "guide",
            "urgente": "urgent", "habitación": "room", "habitacion": "room",
        },
        "deu": {
            "hilfe": "help", "brauche": "need", "brauchen": "need", "auto": "vehicle",
            "panne": "broken down", "verspätung": "delay", "hotel": "hotel", "essen": "meal",
            "vegetarisch": "vegetarian", "krank": "sick", "führer": "guide", "dringend": "urgent",
            "zimmer": "room",
        },
        "swa": {
            "msaada": "help", "nahitaji": "I need", "tunahitaji": "we need", "gari": "vehicle",
            "imeharibika": "broken down", "chakula": "food", "hoteli": "hotel", "chelewa": "delayed",
            "mgonjwa": "sick", "haraka": "urgent", "chumba": "room",
        },
        "lug": {
            "obuyambi": "help", "nneetaaga": "I need", "twetaaga": "we need", "mmotoka": "vehicle",
            "eyonoonese": "broken down", "emmere": "food", "wooteeri": "hotel", "mulwadde": "sick",
            "mangu": "urgent", "ekisenge": "room",
        },
    }
    tokens = cleaned_key.split()
    mapped = [word_map.get(source_code, {}).get(tok) for tok in tokens]
    hits = [m for m in mapped if m]
    if hits:
        return f"{clean} [Translated keywords: {', '.join(dict.fromkeys(hits))}]"
    return clean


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
        db.execute("""CREATE TABLE IF NOT EXISTS active_session (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            phone TEXT NOT NULL DEFAULT '',
            lang_code TEXT NOT NULL DEFAULT 'eng',
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")


initialize_db()


def remember_guest_phone(phone: str, lang_code: str = "eng"):
    formatted = normalize_ug_phone(phone)
    if not formatted:
        return
    with closing(connect_db()) as db:
        with db:
            db.execute(
                "INSERT INTO active_session (id, phone, lang_code, updated_at) VALUES (1, ?, ?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(id) DO UPDATE SET phone = excluded.phone, lang_code = excluded.lang_code, updated_at = CURRENT_TIMESTAMP",
                (formatted, lang_code),
            )
            row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()
            if row:
                prefs = json.loads(row["preferences"])
                if not str(prefs.get("phone", "")).strip():
                    prefs["phone"] = formatted
                    db.execute("UPDATE booking SET preferences = ? WHERE id = 1", (json.dumps(prefs),))


def resolve_guest_phone() -> str:
    with closing(connect_db()) as db:
        row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()
        if row:
            prefs = json.loads(row["preferences"])
            phone = str(prefs.get("phone", "")).strip()
            if phone:
                return phone
        sess = db.execute("SELECT phone FROM active_session WHERE id = 1").fetchone()
        if sess and str(sess["phone"]).strip():
            return str(sess["phone"]).strip()
    return ""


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
            "phone": existing.get("phone", "") or resolve_guest_phone(),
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

    guest_phone = str(preferences.get("phone", "")).strip() or resolve_guest_phone()
    if guest_phone:
        preferences["phone"] = guest_phone
        remember_guest_phone(guest_phone)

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

    sms_record = None
    if sender == "company":
        guest_phone = resolve_guest_phone()
        if guest_phone:
            sms_record = send_at_sms(guest_phone, f"Imara ({VERIFIED_OPERATOR['companyName']}): {message}")

    return jsonify({"message": dict(row), "sms": sms_record}), 201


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

    sms_record = None
    guest_phone = resolve_guest_phone()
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
    if not token or token.startswith("your_"):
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

    if phone_number:
        remember_guest_phone(phone_number)

    with closing(connect_db()) as db:
        row = db.execute("SELECT preferences FROM booking WHERE id = 1").fetchone()
    prefs = json.loads(row["preferences"]) if row else None

    if not parts:
        lang_menu = (
            "CON Welcome to Imara Guest Companion\n"
            "Choose your language:\n"
            "1. English\n"
            "2. Français (French)\n"
            "3. Español (Spanish)\n"
            "4. Deutsch (German)\n"
            "5. Kiswahili\n"
            "6. Luganda"
        )
        return Response(lang_menu, mimetype="text/plain")

    lang = USSD_LANG_CONFIG.get(parts[0])
    if not lang:
        return Response("END Invalid language selection. Dial again to use Imara.", mimetype="text/plain")

    if phone_number:
        remember_guest_phone(phone_number, lang["code"])

    if len(parts) == 1:
        return Response(lang["menu"], mimetype="text/plain")

    action = parts[1]

    if action == "1":
        if not prefs:
            return Response(
                f"END Licensed Host: {VERIFIED_OPERATOR['companyName']} ({VERIFIED_OPERATOR['licenseNumber']}). Complete your Imara pass online.",
                mimetype="text/plain",
            )
        occ = f"\nSpecial Date: {prefs['occasion']} ({prefs['occasionDate']})" if prefs.get("occasion") else ""
        reply = (
            f"END Guest: {prefs['name']} | Ref: {prefs.get('bookingRef', 'N/A')}\n"
            f"Host: {VERIFIED_OPERATOR['companyName']} ({VERIFIED_OPERATOR['licenseNumber']})\n"
            f"Dates: {prefs['checkIn']} to {prefs['checkOut']}{occ}"
        )
        return Response(reply, mimetype="text/plain")

    if action == "2":
        if len(parts) == 2:
            return Response(lang["comfort_prompt"], mimetype="text/plain")
        if parts[2] == "2":
            with closing(connect_db()) as db:
                with db:
                    db.execute("INSERT INTO pulse_checks (status, note) VALUES ('HELP', ?)", (f"Requested via USSD ({lang['name']})",))
                    db.execute(
                        "INSERT INTO messages (sender, message) VALUES ('guest', ?)",
                        (f"Hi, I need a little assistance with my stay (sent via USSD in {lang['name']}).",),
                    )
            if phone_number:
                send_at_sms(phone_number, lang["sms_ack"].format(lic=VERIFIED_OPERATOR["licenseNumber"]))
            return Response(lang["help_end"], mimetype="text/plain")
        with closing(connect_db()) as db:
            with db:
                db.execute("INSERT INTO pulse_checks (status, note) VALUES ('GREAT', ?)", (f"Confirmed via USSD ({lang['name']})",))
        return Response(lang["great_end"], mimetype="text/plain")

    if action == "3":
        if len(parts) == 2:
            return Response(lang["type_prompt"], mimetype="text/plain")
        raw_concern = "*".join(parts[2:]).strip()
        if not raw_concern:
            return Response(lang["type_prompt"], mimetype="text/plain")

        english_concern = translate_to_english_helper(raw_concern, lang["code"])
        if lang["code"] == "eng":
            inbox_msg = f"[USSD · English] {english_concern}"
        else:
            inbox_msg = f"[USSD · {lang['name']} → English] {english_concern} (Original: \"{raw_concern}\")"

        with closing(connect_db()) as db:
            with db:
                db.execute("INSERT INTO pulse_checks (status, note) VALUES ('HELP', ?)", (english_concern[:200],))
                db.execute("INSERT INTO messages (sender, message) VALUES ('guest', ?)", (inbox_msg,))

        if phone_number:
            send_at_sms(phone_number, lang["sms_ack"].format(lic=VERIFIED_OPERATOR["licenseNumber"]))
        return Response(lang["typed_end"], mimetype="text/plain")

    return Response(lang["invalid"], mimetype="text/plain")


@app.post("/sms/incoming")
def incoming_sms_callback():
    sender_phone = (request.values.get("from") or "").strip()
    body = (request.values.get("text") or "").strip()
    if sender_phone:
        remember_guest_phone(sender_phone)
    if body:
        with closing(connect_db()) as db:
            with db:
                db.execute("INSERT INTO pulse_checks (status, note) VALUES ('HELP', ?)", (body[:200],))
                db.execute("INSERT INTO messages (sender, message) VALUES ('guest', ?)", (f"[SMS · {sender_phone}] {body}",))
        if sender_phone:
            send_at_sms(
                sender_phone,
                f"Imara ({VERIFIED_OPERATOR['licenseNumber']}): Message received! Your Ugandan host coordinator is reviewing it now.",
            )
    return Response("OK", mimetype="text/plain")


if __name__ == "__main__":
    app.run(debug=True)
