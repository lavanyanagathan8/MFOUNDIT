import os
import uuid
import mysql.connector
import re
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
import smtplib
import random
from email.message import EmailMessage
from dotenv import load_dotenv
from datetime import datetime, timedelta

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

app = Flask(__name__)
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

        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(
                os.getenv("EMAIL_ADDRESS"),
                os.getenv("EMAIL_APP_PASSWORD")
            )
            smtp.send_message(msg)

        return True

    except Exception as e:
        print("Email error:", e)
        return False

# DATABASE CONNECTION
def get_db_connection():
    db_config = {
        "host": os.getenv("MYSQL_HOST", "localhost"),
        "user": os.getenv("MYSQL_USER"),
        "password": os.getenv("MYSQL_PASSWORD"),
        "database": os.getenv("MYSQL_DATABASE", "foundit_db")
    }

    ssl_ca = os.getenv("MYSQL_SSL_CA")

    if ssl_ca:
        db_config["ssl_ca"] = ssl_ca
        db_config["ssl_verify_cert"] = True
        db_config["ssl_verify_identity"] = True

    return mysql.connector.connect(**db_config)
# CREATE MATCH NOTIFICATIONS
def create_match_notifications(cursor, new_item_id, user_id,
                                item_name, category, location,
                                item_type):

    opposite_type = "found" if item_type == "lost" else "lost"

    cursor.execute("""
        SELECT item_id, user_id, item_name, category, location
        FROM Items
        WHERE item_type = %s
          AND status = 'reported'
          AND item_id != %s
    """, (opposite_type, new_item_id))

    candidates = cursor.fetchall()

    for item in candidates:
        score = 0

        if item[3] == category:
            score += 3

        if item[4] == location:
            score += 2

        if (item_name.lower() in item[2].lower()
                or item[2].lower() in item_name.lower()):
            score += 3

        if score >= 3:
            cursor.execute("""
                INSERT INTO Notifications (user_id, item_id, message)
                VALUES (%s, %s, %s)
            """, (
                item[1],
                new_item_id,
                "A possible match was found for your reported item: "
                + item_name
            ))

            cursor.execute("""
                INSERT INTO Notifications (user_id, item_id, message)
                VALUES (%s, %s, %s)
            """, (
                user_id,
                item[0],
                "A possible match was found for your reported item: "
                + item[2]
            ))


# HOME
@app.route("/")
def home():
    try:
        db = get_db_connection()
        db.close()

        return jsonify({
            "message": "FOUNDIT Backend is running!",
            "database": "Connected successfully"
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# REGISTER
@app.route("/register", methods=["POST"])
def register():
    data = request.get_json()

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

    except mysql.connector.Error:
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
    data = request.get_json()

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not email or not password:
        return jsonify({"error": "Enter email and password"}), 400

    try:
        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute(
            "SELECT user_id, name, password, role FROM Users WHERE email = %s",
            (email,)
        )

        user = cursor.fetchone()

        cursor.close()
        db.close()

        if user and check_password_hash(user[2], password):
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
    try:
        user_id = request.form.get("user_id")
        item_name = request.form.get("item_name")
        description = request.form.get("description")
        category = request.form.get("category")
        location = request.form.get("location")
        item_date = request.form.get("item_date")

        if not all([user_id, item_name, description,
                    category, location, item_date]):
            return jsonify({
                "error": "Please fill all required fields"
            }), 400

        photo = request.files.get("image")
        image_path = None

        if photo and photo.filename:
            upload_folder = os.path.join(
                os.path.dirname(__file__), "uploads"
            )
            os.makedirs(upload_folder, exist_ok=True)

            filename = secure_filename(photo.filename)
            filename = str(uuid.uuid4()) + "_" + filename

            photo.save(os.path.join(upload_folder, filename))
            image_path = "uploads/" + filename

        db = get_db_connection()
        cursor = db.cursor()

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

        create_match_notifications(
            cursor,
            new_item_id,
            int(user_id),
            item_name,
            category,
            location,
            "lost"
        )
        db.commit()
        cursor.close()
        db.close()

        return jsonify({
            "message": "Lost item reported successfully!"
        }), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# REPORT FOUND ITEM
@app.route("/items/found", methods=["POST"])
def report_found_item():
    try:
        user_id = request.form.get("user_id")
        item_name = request.form.get("item_name")
        description = request.form.get("description")
        category = request.form.get("category")
        location = request.form.get("location")
        item_date = request.form.get("item_date")

        if not all([user_id, item_name, description,
                    category, location, item_date]):
            return jsonify({
                "error": "Please fill all required fields"
            }), 400

        photo = request.files.get("image")
        image_path = None

        if photo and photo.filename:
            upload_folder = os.path.join(
                os.path.dirname(__file__), "uploads"
            )
            os.makedirs(upload_folder, exist_ok=True)

            filename = secure_filename(photo.filename)
            filename = str(uuid.uuid4()) + "_" + filename

            photo.save(os.path.join(upload_folder, filename))
            image_path = "uploads/" + filename

        db = get_db_connection()
        cursor = db.cursor()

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

        create_match_notifications(
            cursor,
            new_item_id,
            int(user_id),
            item_name,
            category,
            location,
            "found"
        )
        db.commit()
        cursor.close()
        db.close()

        return jsonify({
            "message": "Found item reported successfully!"
        }), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500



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
            return jsonify({"error": "Notification not found"}), 404

        db.commit()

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

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        user = cursor.fetchone()

        if not user or user["role"] != "admin":
            cursor.close()
            db.close()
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

        cursor.close()
        db.close()

        return jsonify(hotspots), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500
# DISPLAY ALL ITEMS
@app.route("/items", methods=["GET"])
def get_items():
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT item_id, item_name, description, category,
                   item_type, location, item_date, image, status
            FROM Items
            ORDER BY created_at DESC
        """)

        items = cursor.fetchall()

        cursor.close()
        db.close()

        return jsonify(items), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# SMART ITEM MATCHING
@app.route("/items/matches/<int:item_id>", methods=["GET"])
def get_item_matches(item_id):
    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        cursor.execute("""
            SELECT item_name, category, item_type, location
            FROM Items
            WHERE item_id = %s
        """, (item_id,))

        target = cursor.fetchone()

        if not target:
            cursor.close()
            db.close()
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

        candidates = cursor.fetchall()

        matches = []

        for item in candidates:
            score = 0

            if item["category"] == target["category"]:
                score += 3

            if item["location"] == target["location"]:
                score += 2

            target_name = target["item_name"].lower()
            candidate_name = item["item_name"].lower()

            if target_name in candidate_name or candidate_name in target_name:
                score += 3

            if score >= 3:
                item["match_score"] = score
                matches.append(item)

        matches.sort(key=lambda x: x["match_score"], reverse=True)

        cursor.close()
        db.close()

        return jsonify(matches), 200

    except Exception:
        return jsonify({"error": "Unable to find matches"}), 500
# SUBMIT CLAIM
@app.route("/claims", methods=["POST"])
def create_claim():
    try:
        data = request.get_json()

        item_id = data.get("item_id")
        user_id = data.get("user_id")
        claim_details = data.get("claim_details")

        if not all([item_id, user_id, claim_details]):
            return jsonify({"error": "Please fill all fields"}), 400

        db = get_db_connection()
        cursor = db.cursor()

        cursor.execute("""
            INSERT INTO Claims
            (item_id, user_id, claim_details, status)
            VALUES (%s, %s, %s, 'pending')
        """, (item_id, user_id, claim_details))

        db.commit()
        cursor.close()
        db.close()

        return jsonify({
            "message": "Claim submitted successfully!",
            "status": "pending"
        }), 201

    except Exception as e:
        return jsonify({"error": str(e)}), 500



# DISPLAY MY CLAIMS
@app.route("/claims/<int:user_id>", methods=["GET"])
def get_my_claims(user_id):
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
                i.category
            FROM Claims c
            JOIN Items i ON c.item_id = i.item_id
            WHERE c.user_id = %s
            ORDER BY c.created_at DESC
        """, (user_id,))

        claims = cursor.fetchall()

        cursor.close()
        db.close()

        return jsonify(claims), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500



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

# ADMIN MARK ITEM AS RETURNED
@app.route("/admin/reports/<int:item_id>", methods=["PUT"])
def mark_item_returned(item_id):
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
        user = cursor.fetchone()

        if not user or user[0].lower() != "admin":
            cursor.close()
            db.close()
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute("""
            UPDATE Items
            SET status = 'returned'
            WHERE item_id = %s
            AND status IN ('reported', 'claimed')
        """, (item_id,))

        if cursor.rowcount == 0:
            db.rollback()
            cursor.close()
            db.close()
            return jsonify({
                "error": "Report not found or already returned"
            }), 404

        db.commit()
        cursor.close()
        db.close()

        return jsonify({
            "message": "Item marked as returned successfully!"
        }), 200

    except Exception as e:
        if db:
            db.rollback()
            db.close()
        return jsonify({"error": str(e)}), 500


# ADMIN REMOVE REPORT
@app.route("/admin/reports/<int:item_id>", methods=["DELETE"])
def delete_admin_report(item_id):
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
        user = cursor.fetchone()

        if not user or user[0].lower() != "admin":
            cursor.close()
            db.close()
            return jsonify({"error": "Admin access only"}), 403

        cursor.execute(
            "SELECT claim_id FROM Claims WHERE item_id = %s",
            (item_id,)
        )

        if cursor.fetchone():
            cursor.close()
            db.close()
            return jsonify({
                "error": "Cannot remove this report because it has claim records."
            }), 409

        cursor.execute(
            "DELETE FROM Items WHERE item_id = %s",
            (item_id,)
        )

        if cursor.rowcount == 0:
            db.rollback()
            cursor.close()
            db.close()
            return jsonify({"error": "Report not found"}), 404

        db.commit()
        cursor.close()
        db.close()

        return jsonify({
            "message": "Report removed successfully!"
        }), 200

    except Exception as e:
        if db:
            db.rollback()
            db.close()
        return jsonify({"error": str(e)}), 500

def get_admin_claims():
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
            SELECT c.claim_id, c.item_id, c.user_id,
                   c.claim_details, c.status, c.created_at,
                   i.item_name, u.name AS student_name
            FROM Claims c
            JOIN Items i ON c.item_id = i.item_id
            JOIN Users u ON c.user_id = u.user_id
            WHERE c.status = 'pending'
            ORDER BY c.created_at DESC
        """)

        claims = cursor.fetchall()

        cursor.close()
        db.close()

        return jsonify(claims), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ADMIN VIEW PENDING CLAIMS
@app.route("/admin/claims", methods=["GET"])
def get_admin_claims():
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
            SELECT c.claim_id, c.item_id, c.user_id,
                   c.claim_details, c.status, c.created_at,
                   i.item_name, u.name AS student_name
            FROM Claims c
            JOIN Items i ON c.item_id = i.item_id
            JOIN Users u ON c.user_id = u.user_id
            WHERE c.status = 'pending'
            ORDER BY c.created_at DESC
        """)

        claims = cursor.fetchall()

        cursor.close()
        db.close()

        return jsonify(claims), 200

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# ADMIN APPROVE OR REJECT CLAIM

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

        if action == "approved":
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
@app.route("/admin/contact-messages", methods=["GET"])
def get_contact_messages():
    user_id = request.args.get("user_id")

    if not user_id:
        return jsonify({"error": "Login required"}), 401

    db = None

    try:
        db = get_db_connection()
        cursor = db.cursor(dictionary=True)

        # Verify admin
        cursor.execute(
            "SELECT role FROM Users WHERE user_id = %s",
            (user_id,)
        )
        admin = cursor.fetchone()

        if not admin or admin["role"].lower() != "admin":
            return jsonify({"error": "Admin access only"}), 403

        # Fetch contact messages
        cursor.execute("""
            SELECT message_id, name, email, message, created_at
            FROM ContactMessages
            ORDER BY created_at DESC
        """)

        messages = cursor.fetchall()

        return jsonify(messages), 200

    except Exception as e:
        return jsonify({"error": "Unable to load messages"}), 500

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
if __name__ == "__main__":
    print("Starting FOUNDIT...")
    app.run(debug=True)
