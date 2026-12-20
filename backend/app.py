import time
import os
import threading
import uuid
import mysql.connector
from mysql.connector.pooling import MySQLConnectionPool
import re
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import smtplib
import random
import cloudinary
import cloudinary.uploader
from email.message import EmailMessage
from dotenv import load_dotenv
from datetime import datetime, timedelta

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

app = Flask(__name__)
cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET")
)
CORS(app)
# Temporary password reset storage
reset_codes = {}
def send_reset_email(receiver_email, code):
    try:
        msg = EmailMessage()
        msg["Subject"] = "FOUNDIT - Password Reset Code"
        msg["From"] = os.getenv("EMAIL_ADDRESS")
        msg["To"] = receiver_email

        msg.set_content(
            f"""Your FOUNDIT password reset code is: {code}

This code is valid for 5 minutes.
"""
        )

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=5) as smtp:
            smtp.login(
                os.getenv("EMAIL_ADDRESS"),
                os.getenv("EMAIL_APP_PASSWORD")
            )
            smtp.send_message(msg)

        return True

    except Exception as e:
        print("Email error:", e)
        return False
    # ADMIN NOTIFICATION EMAIL
def send_admin_notification_email(receiver_email, subject, message):
    try:
        msg = EmailMessage()
        msg["Subject"] = "FOUNDIT - " + subject
        msg["From"] = os.getenv("EMAIL_ADDRESS")
        msg["To"] = receiver_email
        msg.set_content(message)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as smtp:
            smtp.login(
                os.getenv("EMAIL_ADDRESS"),
                os.getenv("EMAIL_APP_PASSWORD")
            )
            smtp.send_message(msg)

        return True

    except Exception as e:
        print("Admin notification email error:", e)
        return False


# CREATE NOTIFICATIONS FOR ALL ADMINS
def create_admin_notifications(cursor, item_id, message):
    cursor.execute("""
        SELECT user_id, email
        FROM Users
        WHERE LOWER(role) = 'admin'
    """)

    admins = cursor.fetchall()
    admin_emails = []

    for admin in admins:
        admin_id = admin["user_id"] if isinstance(admin, dict) else admin[0]
        admin_email = admin["email"] if isinstance(admin, dict) else admin[1]

        cursor.execute("""
            INSERT INTO Notifications (user_id, item_id, message)
            VALUES (%s, %s, %s)
        """, (admin_id, item_id, message))

        admin_emails.append(admin_email)

    return admin_emails


def send_admin_emails(admin_emails, subject, message):
    # Send in a background thread so a slow/blocked SMTP server
    # never makes the user's request hang or fail.
    def _worker():
        for email in admin_emails:
            try:
                send_admin_notification_email(email, subject, message)
            except Exception as e:
                print("Admin email failed for", email, ":", e)

    threading.Thread(target=_worker, daemon=True).start()
    return True

        # SAVE CLAIM STATUS HISTORY
def record_claim_status(cursor, claim_id, status, description):
    cursor.execute("""
        INSERT INTO ClaimStatusHistory
        (claim_id, status, description)
        VALUES (%s, %s, %s)
    """, (claim_id, status, description))

# DATABASE CONNECTION
connection_pool = None

def init_pool():
    global connection_pool
    db_config = {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "user": os.getenv("MYSQL_USER"),
        "password": os.getenv("MYSQL_PASSWORD"),
        "database": os.getenv("MYSQL_DATABASE", "foundit_db"),
        "port": int(os.getenv("MYSQL_PORT", 4000)),   # TiDB uses 4000
        "connection_timeout": 15,
    }

    ssl_ca = os.getenv("MYSQL_SSL_CA")
    if ssl_ca:
        db_config["ssl_ca"] = os.path.join(os.path.dirname(__file__), ssl_ca)
        db_config["ssl_verify_cert"] = True
        db_config["ssl_verify_identity"] = True

    connection_pool = MySQLConnectionPool(
        pool_name="foundit_pool",
        pool_size=10,
        pool_reset_session=False,
        **db_config
    )
    print("FOUNDIT: pool ready")

def get_db_connection():
    conn = connection_pool.get_connection()
    try:
        # Reconnect if the idle connection was dropped (common after Render sleeps)
        conn.ping(reconnect=True, attempts=3, delay=1)
        # End any old transaction left on this pooled connection. Without this,
        # the connection keeps showing an OLD snapshot of the data, so newly
        # added reports do not appear in Browse Items.
        conn.rollback()
    except Exception:
        pass
    return conn
init_pool()


# SMART MATCH SCORING (shared by notifications and "Find Possible Matches")
STOP_WORDS = {
    "the", "and", "with", "for", "from", "this", "that", "was", "has", "have",
    "lost", "found", "near", "item", "left", "black", "white", "small", "big",
    "color", "colour", "one", "my", "a", "an", "in", "on", "of", "at", "is"
}

# Groups of words that mean the same thing for lost & found matching
SYNONYM_GROUPS = [
    ["bag", "backpack", "rucksack", "handbag", "satchel", "tote", "schoolbag", "sack"],
    ["phone", "mobile", "smartphone", "cellphone", "iphone", "android", "handset"],
    ["wallet", "purse", "billfold", "cardholder"],
    ["earphone", "earbud", "headphone", "headset", "airpod", "earpod", "neckband"],
    ["charger", "adapter", "adaptor", "cable"],
    ["laptop", "macbook", "chromebook", "computer"],
    ["bottle", "flask", "tumbler", "thermos", "sipper"],
    ["umbrella", "brolly"],
    ["key", "keychain", "keyring", "keybunch"],
    ["watch", "smartwatch", "wristwatch"],
    ["glass", "spectacle", "spec", "eyeglass", "sunglass", "eyewear"],
    ["jacket", "hoodie", "sweater", "sweatshirt", "coat", "jumper", "pullover"],
    ["calculator", "calc"],
    ["book", "textbook", "notebook", "copy", "diary"],
    ["bike", "bicycle", "cycle"],
    ["pendrive", "usb", "flashdrive", "thumbdrive"],
    ["powerbank", "battery"],
    ["lunchbox", "tiffin", "lunch"],
    ["shoe", "sneaker", "sandal", "slipper", "footwear", "chappal"],
    ["idcard", "identity", "badge", "lanyard"],
]

def _stem(word):
    # very light plural handling: bags -> bag, glasses -> glass
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("sses"):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word

SYNONYM_LOOKUP = {}
for _group in SYNONYM_GROUPS:
    for _word in _group:
        SYNONYM_LOOKUP[_stem(_word)] = _group[0]

def _tokens(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    result = set()
    for w in words:
        if len(w) < 3 or w in STOP_WORDS:
            continue
        stem = _stem(w)
        result.add(SYNONYM_LOOKUP.get(stem, stem))
    return result

def match_score(a, b):
    """Return a score for how likely two reports (lost vs found) are the same item.
    a and b are dicts with item_name, description, category, location."""
    name_a = (a.get("item_name") or "").lower().strip()
    name_b = (b.get("item_name") or "").lower().strip()

    # Text similarity is REQUIRED: same category alone is not a match
    text_score = 0
    if name_a and name_b and (name_a in name_b or name_b in name_a):
        text_score += 4
    elif _tokens(name_a) & _tokens(name_b):
        text_score += 4

    words_a = _tokens(name_a) | _tokens(a.get("description"))
    words_b = _tokens(name_b) | _tokens(b.get("description"))
    text_score += min(len(words_a & words_b), 3)

    if text_score == 0:
        return 0

    score = text_score
    if (a.get("category") or "") == (b.get("category") or ""):
        score += 2
    if (a.get("location") or "") == (b.get("location") or ""):
        score += 1
    return score

MATCH_THRESHOLD = 5


# CHECK DUPLICATE REPORTS
def find_duplicate_reports(cursor, item_name, category, location, item_type):
    cursor.execute("""
        SELECT item_id, item_name, item_type, location
        FROM Items
        WHERE item_type = %s
          AND status = 'reported'
          AND category = %s
          AND location = %s
          AND (
              LOWER(item_name) = LOWER(%s)
              OR LOWER(item_name) LIKE CONCAT('%%', LOWER(%s), '%%')
              OR LOWER(%s) LIKE CONCAT('%%', LOWER(item_name), '%%')
          )
        LIMIT 5
    """, (
        item_type, category, location,
        item_name, item_name, item_name
    ))

    duplicates = cursor.fetchall()

    return [
        {
            "item_id": row[0],
            "item_name": row[1],
            "item_type": row[2],
            "location": row[3]
        }
        for row in duplicates
    ]
# CREATE MATCH NOTIFICATIONS
def create_match_notifications(cursor, new_item_id, user_id,
                                item_name, category, location,
                                item_type, description=""):

    opposite_type = "found" if item_type == "lost" else "lost"

    cursor.execute("""
        SELECT item_id, user_id, item_name, category, location, description
        FROM Items
        WHERE item_type = %s
          AND status = 'reported'
          AND item_id != %s
    """, (opposite_type, new_item_id))

    candidates = cursor.fetchall()

    new_item = {
        "item_name": item_name, "description": description,
        "category": category, "location": location
    }

    for item in candidates:
        other = {
            "item_name": item[2], "category": item[3],
            "location": item[4], "description": item[5]
        }

        if match_score(new_item, other) >= MATCH_THRESHOLD:
            cursor.execute("""
                INSERT INTO Notifications (user_id, item_id, message)
                VALUES (%s, %s, %s)
            """, (
                item[1],
                new_item_id,
                "A possible match was found for your reported item: "
                + item[2]
            ))

            cursor.execute("""
                INSERT INTO Notifications (user_id, item_id, message)
                VALUES (%s, %s, %s)
            """, (
                user_id,
                item[0],
                "A possible match was found for your reported item: "
                + item_name
            ))


# HOME
@app.route("/")
def home():
    return jsonify({
        "message": "FOUNDIT Backend is running!",
        "database": "Connection checked separately"
    })
# REGISTER
@app.route("/register", methods=["POST"])
def register():
    data = request.get_json(silent=True) or {}

    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    student_id = data.get("student_id", "").strip()
    role = data.get("role", "").strip()
    password = data.get("password", "")

    if not all([name, email, student_id, role, password]):
        return jsonify({"error": "All fields are required"}), 400

    if role not in ["student", "staff"]:
        return jsonify({"error": "Invalid role"}), 400

    hashed_password = generate_password_hash(password)

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            """INSERT INTO Users
            (name, email, password, role, student_id)
            VALUES (%s, %s, %s, %s, %s)""",
            (name, email, hashed_password, role, student_id)
        )

        db.commit()
        cursor.close()
        db.close()

        return jsonify({"message": "Registration successful!"}), 201

    except mysql.connector.Error as e:
        print("REGISTER ERROR:", e.errno, e)

        # 1062 = duplicate email or student/staff ID
        if e.errno == 1062:
            return jsonify({
                "error": "An account with this email or ID already exists."
            }), 409

        # 1265 / 1366 = role value not accepted by the database column
        if e.errno in (1265, 1366):
            return jsonify({
                "error": "The database does not accept this role yet. "
                         "Please contact the administrator."
            }), 500

        return jsonify({
            "error": "Registration failed. Check your details or email."
        }), 400

# ADD ADMIN
@app.route("/add-admin", methods=["POST"])
def add_admin():
    data = request.get_json() or {}

    creator_id = data.get("creator_id")
    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    student_id = data.get("student_id", "").strip()
    password = data.get("password", "")

    if not all([creator_id, name, email, student_id, password]):
        return jsonify({"error": "All fields are required"}), 400

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        # Check whether the account creating this admin is an admin
        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (creator_id,)
        )
        creator = cursor.fetchone()

        if not creator or creator[0] != "admin":
            return jsonify({"error": "Only existing admins can add admins"}), 403

        hashed_password = generate_password_hash(password)

        cursor.execute(
            """INSERT INTO Users
            (name, email, password, role, student_id)
            VALUES (%s, %s, %s, %s, %s)""",
            (name, email, hashed_password, "admin", student_id)
        )

        db.commit()

        return jsonify({"message": "New admin account created successfully!"}), 201

    except mysql.connector.Error:
        if db:
            db.rollback()
        return jsonify({"error": "Could not create admin. Check email or ID."}), 400

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()



# LOGIN
@app.route("/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Enter email and password"}), 400

    try:
        start = time.time()

        db = get_db_connection()
        print("LOGIN connection time:", round(time.time() - start, 3))

        query_start = time.time()
        cursor = db.cursor()

        cursor.execute(
            "SELECT user_id, name, password, role FROM Users WHERE email = %s",
            (email,)
        )

        user = cursor.fetchone()
        print("LOGIN query time:", round(time.time() - query_start, 3))

        cursor.close()
        db.close()

        print("LOGIN database time:", round(time.time() - start, 3))

        check_start = time.time()

        password_valid = user and check_password_hash(user[2], password)

        print("LOGIN password check time:", round(time.time() - check_start, 3))

        if password_valid:
            return jsonify({
                "message": "Login successful!",
                "user_id": user[0],
                "name": user[1],
                "role": user[3]
            }), 200

        return jsonify({"error": "Invalid email or password"}), 401

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# REPORT LOST ITEM

@app.route("/items", methods=["POST"])
def report_item():
    db = None
    cursor = None

    try:
        user_id = request.form.get("user_id")
        item_name = request.form.get("item_name")
        description = request.form.get("description")
        category = request.form.get("category")
        location = request.form.get("location")
        item_date = request.form.get("item_date")

        reporter_name = request.form.get("reporter_name")
        reporter_phone = request.form.get("reporter_phone")
        reporter_email = request.form.get("reporter_email")

        if not all([
            user_id, item_name, description, category,
            location, item_date, reporter_name,
            reporter_phone, reporter_email
        ]):
            return jsonify({
                "error": "Please fill all required fields"
            }), 400

        # Database connection
        db = get_db_connection()
        cursor = db.cursor()

        # Check duplicate reports
        duplicates = find_duplicate_reports(
            cursor, item_name, category, location, "lost"
        )

        if duplicates:
            return jsonify({
                "duplicate_found": True,
                "message": "A similar lost item report already exists.",
                "duplicates": duplicates
            }), 409

               # Upload image to Cloudinary
        photo = request.files.get("image")
        image_path = None

        if photo and photo.filename:
            result = cloudinary.uploader.upload(
                photo,
                folder="foundit"
            )
            image_path = result["secure_url"]

        # Insert lost item
        # Insert lost item
        cursor.execute("""
            INSERT INTO Items
            (user_id, item_name, description, category,
             item_type, location, item_date, image, status)
            VALUES (%s, %s, %s, %s, 'lost', %s, %s, %s, 'reported')
        """, (
            user_id, item_name, description, category,
            location, item_date, image_path
        ))

        new_item_id = cursor.lastrowid

        # Save reporter contact
        cursor.execute("""
            INSERT INTO ReporterContacts
            (item_id, reporter_name, reporter_phone, reporter_email)
            VALUES (%s, %s, %s, %s)
        """, (
            new_item_id, reporter_name,
            reporter_phone, reporter_email
        ))

        # Match notifications
        create_match_notifications(
            cursor,
            new_item_id,
            int(user_id),
            item_name,
            category,
            location,
            "lost",
            description
        )

        # Admin notifications
        admin_message = f"New lost item reported: {item_name}"

        admin_emails = create_admin_notifications(
            cursor, new_item_id, admin_message
        )

        db.commit()

        # Send admin email
        send_admin_emails(
            admin_emails,
            "New Lost Item Report",
            admin_message
        )

        return jsonify({
            "message": "Lost item reported successfully!"
        }), 201

    except Exception as e:
        if db:
            db.rollback()

        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()

        if db:
            db.close()
# REPORT FOUND ITEM

@app.route("/items/found", methods=["POST"])
def report_found_item():
    db = None
    cursor = None

    try:
        user_id = request.form.get("user_id")
        item_name = request.form.get("item_name")
        description = request.form.get("description")
        category = request.form.get("category")
        location = request.form.get("location")
        item_date = request.form.get("item_date")

        reporter_name = request.form.get("reporter_name")
        reporter_phone = request.form.get("reporter_phone")
        reporter_email = request.form.get("reporter_email")

        if not all([
            user_id, item_name, description, category,
            location, item_date, reporter_name,
            reporter_phone, reporter_email
        ]):
            return jsonify({
                "error": "Please fill all required fields"
            }), 400

        db = get_db_connection()
        cursor = db.cursor()

        # DUPLICATE CHECK
        duplicates = find_duplicate_reports(
            cursor, item_name, category, location, "found"
        )

        print("DUPLICATE CHECK:", duplicates)

        if duplicates:
            return jsonify({
                "duplicate_found": True,
                "message": "A similar found item report already exists.",
                "duplicates": duplicates
            }), 409

               # IMAGE UPLOAD TO CLOUDINARY
        photo = request.files.get("image")
        image_path = None

        if photo and photo.filename:
            result = cloudinary.uploader.upload(
                photo,
                folder="foundit"
            )
            image_path = result["secure_url"]

        # INSERT ITEM
        cursor.execute("""
            INSERT INTO Items
            (user_id, item_name, description, category,
             item_type, location, item_date, image, status)
            VALUES (%s, %s, %s, %s, 'found', %s, %s, %s, 'reported')
        """, (
            user_id, item_name, description, category,
            location, item_date, image_path
        ))

        new_item_id = cursor.lastrowid

        # REPORTER CONTACT
        cursor.execute("""
            INSERT INTO ReporterContacts
            (item_id, reporter_name, reporter_phone, reporter_email)
            VALUES (%s, %s, %s, %s)
        """, (
            new_item_id, reporter_name,
            reporter_phone, reporter_email
        ))

        # MATCH NOTIFICATIONS
        create_match_notifications(
            cursor,
            new_item_id,
            int(user_id),
            item_name,
            category,
            location,
            "found",
            description
        )

        # ADMIN NOTIFICATIONS
        admin_message = f"New found item reported: {item_name}"

        admin_emails = create_admin_notifications(
            cursor, new_item_id, admin_message
        )

        db.commit()

        # ADMIN EMAIL
                # ADMIN EMAIL
        try:
            send_admin_emails(
                admin_emails,
                "New Found Item Report",
                admin_message
            )
        except Exception as email_error:
            print("ADMIN EMAIL ERROR:", email_error)

        return jsonify({
            "message": "Found item reported successfully!"
        }), 201

    except Exception as e:
        if db:
            db.rollback()

        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()

        if db:
            db.close()


# GET USER NOTIFICATIONS
@app.route("/notifications/<int:user_id>", methods=["GET"])
def get_notifications(user_id):
    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT notification_id, item_id, message,
                   is_read, created_at
            FROM Notifications
            WHERE user_id = %s
            ORDER BY created_at DESC
        """, (user_id,))

        notifications = cursor.fetchall()
        cursor.close()

        return jsonify(notifications), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

    finally:
        if db and db.is_connected():
            db.close()


# MARK NOTIFICATION AS READ
@app.route("/notifications/<int:notification_id>/read", methods=["PUT"])
def mark_notification_read(notification_id):
    data = request.get_json() or {}
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            UPDATE Notifications
            SET is_read = 1
            WHERE notification_id = %s
              AND user_id = %s
        """, (notification_id, user_id))

        if cursor.rowcount == 0:
            db.rollback()
            return jsonify({"error": "Notification not found or already read"}), 404

        db.commit()

        print("NOTIFICATION MARKED AS READ:", notification_id)

        return jsonify({
            "message": "Notification marked as read"
        }), 200

    except Exception as e:
        if db:
            db.rollback()
        return jsonify({"error": str(e)}), 500

    finally:
        if db and db.is_connected():
            db.close()
# ADMIN CAMPUS HOTSPOT ANALYTICS
@app.route("/admin/hotspots", methods=["GET"])
def admin_hotspots():
    user_id = request.args.get("user_id")
    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user["role"] != "admin":
            return jsonify({"error": "Access denied"}), 403

        cursor.execute("""
            SELECT
                location,
                COUNT(*) AS total,
                SUM(CASE WHEN item_type = 'lost' THEN 1 ELSE 0 END) AS lost,
                SUM(CASE WHEN item_type = 'found' THEN 1 ELSE 0 END) AS found
            FROM Items
            GROUP BY location
            ORDER BY total DESC
        """)

        hotspots = cursor.fetchall()

        return jsonify(hotspots), 200

    except Exception as e:
        print("ADMIN HOTSPOTS ERROR:", str(e))
        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if db and db.is_connected():
            db.close()
# DISPLAY ALL ITEMS



@app.route("/items", methods=["GET"])
def get_items():
    db = None
    cursor = None

    try:
        start = time.time()

        db = get_db_connection()
        connection_time = time.time() - start

        cursor = db.cursor(dictionary=True)

        query_start = time.time()

        cursor.execute("""
            SELECT item_id, user_id, item_name, description, category,
                   item_type, location, item_date, image, status
            FROM Items
            ORDER BY created_at DESC
        """)

        items = cursor.fetchall()
        query_time = time.time() - query_start

        print("Items connection time:", round(connection_time, 3))
        print("Items query time:", round(query_time, 3))
        print("Items fetched:", len(items))

        return jsonify(items), 200

    except Exception as e:
        if db:
            db.rollback()
        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


# SMART ITEM MATCHING
@app.route("/items/matches/<int:item_id>", methods=["GET"])
def get_item_matches(item_id):
    db = None
    cursor = None
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT item_name, description, category, item_type, location
            FROM Items
            WHERE item_id = %s
        """, (item_id,))

        target = cursor.fetchone()

        if not target:
            return jsonify({"error": "Item not found"}), 404

        opposite_type = "found" if target["item_type"] == "lost" else "lost"

        cursor.execute("""
            SELECT item_id, item_name, description, category,
                   item_type, location, item_date, image, status
            FROM Items
            WHERE item_type = %s
              AND status = 'reported'
              AND item_id != %s
        """, (opposite_type, item_id))

        matches = []

        for item in cursor.fetchall():
            score = match_score(target, item)
            if score >= MATCH_THRESHOLD:
                item["match_score"] = score
                matches.append(item)

        matches.sort(key=lambda x: x["match_score"], reverse=True)

        return jsonify(matches[:10]), 200

    except Exception as e:
        print("MATCH ERROR:", e)
        return jsonify({"error": "Unable to find matches"}), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()

# SUBMIT CLAIM

@app.route("/claims", methods=["POST"])
def create_claim():
    db = None
    cursor = None

    try:
        data = request.get_json() or {}

        item_id = data.get("item_id")
        user_id = data.get("user_id")
        claim_details = data.get("claim_details", "").strip()

        claimant_name = data.get("claimant_name", "").strip()
        claimant_phone = data.get("claimant_phone", "").strip()
        claimant_email = data.get("claimant_email", "").strip()

        if not all([
            item_id, user_id, claim_details,
            claimant_name, claimant_phone, claimant_email
        ]):
            return jsonify({"error": "Please fill all fields"}), 400

        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
                    SELECT user_id, item_type, status, item_name
            FROM Items
            WHERE item_id = %s
        """, (item_id,))

        item = cursor.fetchone()

        if not item:
            return jsonify({"error": "Item not found"}), 404

        if item["item_type"] != "found" or item["status"] != "reported":
            return jsonify({"error": "This item cannot be claimed"}), 400

        if str(item["user_id"]) == str(user_id):
            return jsonify({"error": "You cannot claim your own item"}), 400

        cursor.execute("""
            SELECT claim_id FROM Claims
            WHERE item_id = %s AND user_id = %s
              AND status IN ('pending', 'approved')
        """, (item_id, user_id))

        if cursor.fetchone():
            return jsonify({"error": "You have already claimed this item"}), 409

        cursor.execute("""
            INSERT INTO Claims
            (item_id, user_id, claim_details, status)
            VALUES (%s, %s, %s, 'pending')
        """, (item_id, user_id, claim_details))

        claim_id = cursor.lastrowid

        cursor.execute("""
            INSERT INTO ClaimantContacts
            (claim_id, claimant_name, claimant_phone, claimant_email)
            VALUES (%s, %s, %s, %s)
        """, (
            claim_id,
            claimant_name,
            claimant_phone,
            claimant_email
        ))
        admin_message = f"New claim submitted for: {item['item_name']}"

        admin_emails = create_admin_notifications(
            cursor, item_id, admin_message
        )
        record_claim_status(
    cursor,
    claim_id,
    "submitted",
    "Claim submitted successfully"
)

        db.commit()

        send_admin_emails(
            admin_emails,
            "New Claim Submitted",
            admin_message
        )

        return jsonify({
            "message": "Claim submitted successfully!",
            "status": "pending"
        }), 201
    except Exception as e:
        if db:
            db.rollback()
        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


# DISPLAY MY CLAIMS

# DISPLAY MY CLAIMS

@app.route("/claims/<int:user_id>", methods=["GET"])
def get_my_claims(user_id):
    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT
                c.claim_id,
                c.item_id,
                c.claim_details,
                c.status,
                c.created_at,
                i.item_name,
                i.image,
                i.location,
                i.category,
                rc.reporter_name,
                rc.reporter_phone,
                rc.reporter_email
            FROM Claims c
            JOIN Items i ON c.item_id = i.item_id
            LEFT JOIN ReporterContacts rc ON i.item_id = rc.item_id
            WHERE c.user_id = %s
            ORDER BY c.created_at DESC
        """, (user_id,))

        claims = cursor.fetchall()

        # Finder's contact details are private until the admin approves the claim
        for claim in claims:
            if claim["status"] != "approved":
                claim["reporter_name"] = None
                claim["reporter_phone"] = None
                claim["reporter_email"] = None

        # FETCH TIMELINE HISTORY
        for claim in claims:
            cursor.execute("""
                SELECT status, description, created_at
                FROM ClaimStatusHistory
                WHERE claim_id = %s
                ORDER BY created_at ASC
            """, (claim["claim_id"],))

            claim["history"] = cursor.fetchall()

        return jsonify(claims), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()

        if db:
            db.close()


# ADMIN STATISTICS

# ADMIN STATISTICS
@app.route("/admin/stats", methods=["GET"])
def admin_stats():
    user_id = request.args.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user[0].lower() != "admin":
            cursor.close()
            db.close()
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute("SELECT COUNT(*) FROM Items")
        total = cursor.fetchone()[0]

        cursor.execute(
            "SELECT COUNT(*) FROM Items WHERE item_type = 'lost'"
        )
        lost = cursor.fetchone()[0]

        cursor.execute(
            "SELECT COUNT(*) FROM Items WHERE item_type = 'found'"
        )
        found = cursor.fetchone()[0]

        cursor.close()
        db.close()

        return jsonify({
            "total": total,
            "lost": lost,
            "found": found
        }), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ADMIN VIEW ALL REPORTS
@app.route("/admin/reports", methods=["GET"])
def get_admin_reports():
    user_id = request.args.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user["role"].lower() != "admin":
            cursor.close()
            db.close()
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute("""
            SELECT item_id, item_name, description, category,
                   item_type, location, item_date, image, status
            FROM Items
            ORDER BY created_at DESC
        """)

        reports = cursor.fetchall()

        cursor.close()
        db.close()

        return jsonify(reports), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
@app.route("/admin/reporter-contacts", methods=["GET"])
def get_reporter_contacts():
    user_id = request.args.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # Check whether the user is an admin
        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user["role"].lower() != "admin":
            return jsonify({"error": "Admin access only"}), 403

        # Fetch reporter contacts with their item details
        cursor.execute("""
            SELECT
                RC.contact_id,
                RC.item_id,
                RC.reporter_name,
                RC.reporter_phone,
                RC.reporter_email,
                I.item_name,
                I.item_type,
                I.location,
                I.item_date
            FROM ReporterContacts RC
            JOIN Items I ON RC.item_id = I.item_id
            ORDER BY RC.created_at DESC
        """)

        contacts = cursor.fetchall()
        return jsonify(contacts), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()
# ADMIN MARK ITEM AS RETURNED
@app.route("/admin/reports/<int:item_id>", methods=["PUT"])
def mark_item_returned(item_id):
    data = request.get_json() or {}
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user[0].lower() != "admin":
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute("""
            UPDATE Items
            SET status = 'returned'
            WHERE item_id = %s
            AND status IN ('reported', 'claimed')
        """, (item_id,))

        if cursor.rowcount == 0:
            return jsonify({
                "error": "Report not found or already returned"
            }), 404

        db.commit()

        return jsonify({
            "message": "Item marked as returned successfully!"
        }), 200

    except Exception as e:
        if db:
            db.rollback()

        print("MARK RETURNED ERROR:", str(e))
        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()
# ADMIN REMOVE REPORT
@app.route("/admin/reports/<int:item_id>", methods=["DELETE"])
def delete_admin_report(item_id):
    data = request.get_json() or {}
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user[0].lower() != "admin":
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute(
            "SELECT item_id FROM Items WHERE item_id = %s",
            (item_id,)
        )

        if not cursor.fetchone():
            return jsonify({"error": "Report not found"}), 404

        # Delete dependent rows first (avoid foreign key errors)
        cursor.execute(
            "DELETE FROM ClaimStatusHistory WHERE claim_id IN "
            "(SELECT claim_id FROM Claims WHERE item_id = %s)", (item_id,))
        cursor.execute(
            "DELETE FROM ClaimantContacts WHERE claim_id IN "
            "(SELECT claim_id FROM Claims WHERE item_id = %s)", (item_id,))
        cursor.execute("DELETE FROM Claims WHERE item_id = %s", (item_id,))
        cursor.execute("DELETE FROM Returns WHERE item_id = %s", (item_id,))
        cursor.execute("DELETE FROM Notifications WHERE item_id = %s", (item_id,))
        cursor.execute(
            "DELETE FROM ReporterContacts WHERE item_id = %s",
            (item_id,)
        )

        # Delete report
        cursor.execute(
            "DELETE FROM Items WHERE item_id = %s",
            (item_id,)
        )

        db.commit()

        return jsonify({
            "message": "Report removed successfully!"
        }), 200

    except Exception as e:
        if db:
            db.rollback()

        print("DELETE REPORT ERROR:", str(e))
        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()
# ADMIN VIEW PENDING CLAIMS

@app.route("/admin/claims", methods=["GET"])
def get_admin_claims():
    user_id = request.args.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user["role"].lower() != "admin":
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute("""
            SELECT
                c.claim_id,
                c.item_id,
                c.user_id,
                c.claim_details,
                c.status,
                c.created_at,
                i.item_name,
                u.name AS student_name,
                cc.claimant_name,
                cc.claimant_phone,
                cc.claimant_email
            FROM Claims c
            JOIN Items i ON c.item_id = i.item_id
            JOIN Users u ON c.user_id = u.user_id
            LEFT JOIN ClaimantContacts cc
                ON c.claim_id = cc.claim_id
            WHERE c.status = 'pending'
            ORDER BY c.created_at DESC
        """)

        claims = cursor.fetchall()

        return jsonify(claims), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()
        if db:
            db.close()


# ADMIN APPROVE OR REJECT CLAIM
@app.route("/admin/claims/<int:claim_id>", methods=["PUT"])
def update_claim_status(claim_id):
    data = request.get_json() or {}

    user_id = data.get("user_id")
    action = data.get("status")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    if action not in ["approved", "rejected"]:
        return jsonify({"error": "Invalid status"}), 400

    db = None
    cursor = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user[0].lower() != "admin":
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute("""
            SELECT item_id, user_id FROM Claims
            WHERE claim_id = %s AND status = 'pending'
        """, (claim_id,))

        claim = cursor.fetchone()

        if not claim:
            return jsonify({"error": "Pending claim not found"}), 404

        item_id = claim[0]
        claim_user_id = claim[1]

        if action == "approved":
            cursor.execute("""
                UPDATE Items SET status = 'claimed'
                WHERE item_id = %s AND status = 'reported'
            """, (item_id,))

            if cursor.rowcount == 0:
                db.rollback()
                return jsonify({
                    "error": "Item is no longer available"
                }), 409

        cursor.execute(
            "UPDATE Claims SET status = %s WHERE claim_id = %s",
            (action, claim_id)
        )

        # RECORD CLAIM TIMELINE
        record_claim_status(
            cursor,
            claim_id,
            action,
            "Claim " + action + " by admin"
        )

        cursor.execute("SELECT item_name FROM Items WHERE item_id = %s", (item_id,))
        named = cursor.fetchone()
        claimed_item_name = named[0] if named else "your item"
        cursor.execute("""
            INSERT INTO Notifications (user_id, item_id, message)
            VALUES (%s, %s, %s)
        """, (
            claim_user_id, item_id,
            "Your claim for " + claimed_item_name + " was " + action + "."
        ))

        if action == "approved":
            record_claim_status(
                cursor,
                claim_id,
                "waiting",
                "Waiting for item handover"
            )

            cursor.execute("""
                SELECT user_id FROM Items WHERE item_id = %s
            """, (item_id,))

            finder = cursor.fetchone()

            if not finder:
                db.rollback()
                return jsonify({"error": "Finder not found"}), 404

            finder_id = finder[0]

            cursor.execute("""
                SELECT return_id FROM Returns WHERE item_id = %s
            """, (item_id,))

            existing_return = cursor.fetchone()

            if not existing_return:
                cursor.execute("""
                    INSERT INTO Returns
                    (item_id, finder_id, owner_id)
                    VALUES (%s, %s, %s)
                """, (item_id, finder_id, claim_user_id))

        db.commit()

        return jsonify({
            "message": "Claim " + action + " successfully"
        }), 200

    except Exception as e:
        if db:
            db.rollback()

        return jsonify({"error": str(e)}), 500

    finally:
        if cursor:
            cursor.close()

        if db and db.is_connected():
            db.close()

# ADMIN VIEW STUDENTS
@app.route("/admin/users", methods=["GET"])
def get_admin_users():
    user_id = request.args.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        admin = cursor.fetchone()

        if not admin or admin["role"].lower() != "admin":
            cursor.close()
            db.close()
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute("""
            SELECT user_id, name, email, student_id, role, created_at
            FROM Users
            WHERE LOWER(role) IN ('student', 'staff')
            ORDER BY created_at DESC
        """)

        students = cursor.fetchall()

        cursor.close()
        db.close()

        return jsonify(students), 200

    except Exception as e:
        if db:
            db.close()
        return jsonify({"error": str(e)}), 500


# ADMIN REMOVE STUDENT
@app.route("/admin/users/<int:student_id>", methods=["DELETE"])
def delete_admin_user(student_id):
    data = request.get_json() or {}
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        admin = cursor.fetchone()

        if not admin or admin[0].lower() != "admin":
            cursor.close()
            db.close()
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (student_id,)
        )
        student = cursor.fetchone()

        if not student or student[0].lower() == "admin":
            cursor.close()
            db.close()
            return jsonify({"error": "Student not found or cannot be removed"}), 404

        cursor.execute(
            "SELECT item_id FROM Items WHERE user_id = %s LIMIT 1",
            (student_id,)
        )

        if cursor.fetchone():
            cursor.close()
            db.close()
            return jsonify({
                "error": "This account has item reports and cannot be removed."
            }), 409

        cursor.execute(
            "SELECT claim_id FROM Claims WHERE user_id = %s LIMIT 1",
            (student_id,)
        )

        if cursor.fetchone():
            cursor.close()
            db.close()
            return jsonify({
                "error": "This account has claim records and cannot be removed."
            }), 409

        cursor.execute(
            "DELETE FROM Notifications WHERE user_id = %s",
            (student_id,)
        )

        cursor.execute(
            "DELETE FROM Users WHERE user_id = %s",
            (student_id,)
        )

        db.commit()
        cursor.close()
        db.close()

        return jsonify({
            "message": "Student account removed successfully!"
        }), 200

    except Exception as e:
        if db:
            db.rollback()
            db.close()
        return jsonify({"error": str(e)}), 500


# VIEW MY RETURN CONFIRMATIONS
@app.route("/returns/<int:user_id>", methods=["GET"])
def get_my_returns(user_id):
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT r.return_id, r.item_id, r.finder_id, r.owner_id,
                   r.finder_confirmed, r.owner_confirmed,
                   r.return_date, i.item_name, i.location
            FROM Returns r
            JOIN Items i ON r.item_id = i.item_id
            WHERE r.finder_id = %s OR r.owner_id = %s
            ORDER BY r.return_date DESC
        """, (user_id, user_id))

        returns = cursor.fetchall()

        cursor.close()
        db.close()

        return jsonify(returns), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# CONFIRM ITEM HANDOVER OR RECEIPT
@app.route("/returns/<int:return_id>/confirm", methods=["PUT"])
def confirm_return(return_id):
    data = request.get_json() or {}
    user_id = data.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            SELECT finder_id, owner_id, finder_confirmed, owner_confirmed,
                   item_id
            FROM Returns
            WHERE return_id = %s
        """, (return_id,))

        record = cursor.fetchone()

        if not record:
            return jsonify({"error": "Return record not found"}), 404

        finder_id, owner_id, finder_done, owner_done, item_id = record

        try:
            user_id = int(user_id)
        except (TypeError, ValueError):
            return jsonify({"error": "Invalid user"}), 400

        if user_id == finder_id:
            cursor.execute("""
                UPDATE Returns
                SET finder_confirmed = 1
                WHERE return_id = %s
            """, (return_id,))

        elif user_id == owner_id:
            cursor.execute("""
                UPDATE Returns
                SET owner_confirmed = 1
                WHERE return_id = %s
            """, (return_id,))

        else:
            return jsonify({"error": "You are not part of this return"}), 403

        # Check both confirmations
        cursor.execute("""
            SELECT finder_confirmed, owner_confirmed
            FROM Returns
            WHERE return_id = %s
        """, (return_id,))

        confirmations = cursor.fetchone()

        if confirmations[0] and confirmations[1]:
            cursor.execute("""
                UPDATE Items
                SET status = 'returned'
                WHERE item_id = %s
            """, (item_id,))

        db.commit()

        return jsonify({
            "message": "Confirmation saved successfully",
            "finder_confirmed": bool(confirmations[0]),
            "owner_confirmed": bool(confirmations[1]),
            "status": "returned" if confirmations[0] and confirmations[1]
                      else "waiting"
        }), 200

    except Exception as e:
        if db:
            db.rollback()

        return jsonify({"error": str(e)}), 500

    finally:
        if db and db.is_connected():
            db.close()

# CONTACT FORM
@app.route("/contact", methods=["POST"])
def contact():
    data = request.get_json() or {}

    name = data.get("name", "").strip()
    email = data.get("email", "").strip()
    message = data.get("message", "").strip()

    if not name or not email or not message:
        return jsonify({"error": "Please fill all fields"}), 400

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO ContactMessages (name, email, message)
            VALUES (%s, %s, %s)
        """, (name, email, message))

        db.commit()
        cursor.close()

        return jsonify({
            "message": "Your message was sent successfully!"
        }), 201

    except Exception as e:
        if db:
            db.rollback()
        return jsonify({"error": "Unable to send your message"}), 500

    finally:
        if db and db.is_connected():
            db.close()
# ADMIN VIEW CONTACT MESSAGES
# Make sure ContactMessages has an is_read column (safe to run many times)
def ensure_contact_read_column():
    db = None
    try:
        db = get_db_connection()
        cursor = db.cursor()
        cursor.execute(
            "ALTER TABLE ContactMessages "
            "ADD COLUMN is_read TINYINT(1) NOT NULL DEFAULT 0"
        )
        db.commit()
        cursor.close()
        print("ContactMessages.is_read column added")
    except mysql.connector.Error as e:
        # 1060 = column already exists (normal)
        if e.errno != 1060:
            print("Could not add is_read column:", e)
    except Exception as e:
        print("Could not add is_read column:", e)
    finally:
        if db and db.is_connected():
            db.close()

# Run in the background so a slow table change can never delay or block startup
threading.Thread(target=ensure_contact_read_column, daemon=True).start()


def _require_admin(cursor, user_id):
    cursor.execute("SELECT role FROM Users WHERE user_id = %s", (user_id,))
    row = cursor.fetchone()
    if not row:
        return False
    role = row["role"] if isinstance(row, dict) else row[0]
    return (role or "").lower() == "admin"


@app.route("/admin/contact-messages", methods=["GET"])
def get_contact_messages():
    user_id = request.args.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        if not _require_admin(cursor, user_id):
            return jsonify({"error": "Admin access only"}), 403

        try:
            cursor.execute("""
                SELECT message_id, name, email, message, created_at, is_read
                FROM ContactMessages
                ORDER BY created_at DESC
            """)
            messages = cursor.fetchall()
        except mysql.connector.Error:
            # is_read column missing: still show the messages
            cursor.execute("""
                SELECT message_id, name, email, message, created_at
                FROM ContactMessages
                ORDER BY created_at DESC
            """)
            messages = cursor.fetchall()
            for message in messages:
                message["is_read"] = 0

        return jsonify(messages), 200

    except Exception as e:
        print("CONTACT MESSAGES ERROR:", e)
        return jsonify({"error": "Unable to load messages"}), 500

    finally:
        if db and db.is_connected():
            db.close()


@app.route("/admin/contact-messages/<int:message_id>/read", methods=["PUT"])
def mark_contact_message_read(message_id):
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")
    is_read = 1 if data.get("is_read", True) else 0

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        if not _require_admin(cursor, user_id):
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute(
            "UPDATE ContactMessages SET is_read = %s WHERE message_id = %s",
            (is_read, message_id)
        )
        db.commit()

        return jsonify({
            "message": "Marked as read." if is_read else "Marked as unread."
        }), 200

    except Exception as e:
        print("MARK MESSAGE READ ERROR:", e)
        return jsonify({"error": "Unable to update message"}), 500

    finally:
        if db and db.is_connected():
            db.close()


@app.route("/admin/contact-messages/<int:message_id>", methods=["DELETE"])
def delete_contact_message(message_id):
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id") or request.args.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        if not _require_admin(cursor, user_id):
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute(
            "DELETE FROM ContactMessages WHERE message_id = %s",
            (message_id,)
        )
        db.commit()

        if cursor.rowcount == 0:
            return jsonify({"error": "Message not found"}), 404

        return jsonify({"message": "Message deleted."}), 200

    except Exception as e:
        print("DELETE MESSAGE ERROR:", e)
        return jsonify({"error": "Unable to delete message"}), 500

    finally:
        if db and db.is_connected():
            db.close()

# SERVE UPLOADED IMAGES
@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    upload_folder = os.path.join(
        os.path.dirname(__file__), "uploads"
    )

    return send_from_directory(upload_folder, filename)



    # SEND PASSWORD RESET CODE
@app.route("/forgot-password", methods=["POST"])
def forgot_password():
    data = request.get_json() or {}
    email = data.get("email", "").strip().lower()

    if not email:
        return jsonify({"error": "Enter your email"}), 400

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("SELECT user_id FROM Users WHERE email = %s", (email,))
        user = cursor.fetchone()

        cursor.close()
        db.close()

        if user:
            code = str(random.randint(100000, 999999))
            reset_codes[email] = {
                "code": code,
                "expires": datetime.now() + timedelta(minutes=5)
            }

            if not send_reset_email(email, code):
                reset_codes.pop(email, None)
                return jsonify({"error": "Unable to send email. Check email settings."}), 500

        return jsonify({
            "message": "If the account exists, a verification code has been sent."
        }), 200

    except Exception as e:
        print("Forgot password error:", e)
        return jsonify({"error": "Something went wrong"}), 500


# RESET PASSWORD
@app.route("/reset-password", methods=["POST"])
def reset_password():
    data = request.get_json() or {}

    email = data.get("email", "").strip().lower()
    code = data.get("code", "").strip()
    new_password = data.get("new_password", "")

    saved = reset_codes.get(email)

    if not saved or saved["code"] != code:
        return jsonify({"error": "Invalid verification code"}), 400

    if datetime.now() > saved["expires"]:
        reset_codes.pop(email, None)
        return jsonify({"error": "Verification code expired"}), 400

    if len(new_password) < 8:
        return jsonify({"error": "Password must be at least 8 characters"}), 400

    try:
        db = get_db_connection()
        cursor = db.cursor()

        hashed_password = generate_password_hash(new_password)

        cursor.execute(
            "UPDATE Users SET password = %s WHERE email = %s",
            (hashed_password, email)
        )

        db.commit()
        cursor.close()
        db.close()

        reset_codes.pop(email, None)

        return jsonify({"message": "Password reset successful!"}), 200

    except Exception as e:
        print("Password reset error:", e)
        return jsonify({"error": "Unable to reset password"}), 500
    # RUN BACKEND
import time

@app.route("/test-db-speed")
def test_db_speed():
    start = time.time()

    db = get_db_connection()
    connection_time = time.time() - start

    db.close()

    return jsonify({
        "connection_time": round(connection_time, 3)
    })


if __name__ == "__main__":
    print("Starting FOUNDIT...")
    app.run(debug=True, use_reloader=False)
