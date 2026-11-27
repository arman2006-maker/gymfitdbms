import os
from flask import Flask, render_template, abort, request, redirect, url_for, flash, jsonify
import mysql.connector
from mysql.connector import Error as MySQLError
from config import DB_CONFIG, SECRET_KEY

app = Flask(__name__, static_folder="statics")
app.secret_key = SECRET_KEY

_schema_initialized = False

SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS members (
        member_id INT AUTO_INCREMENT PRIMARY KEY,
        full_name VARCHAR(100) NOT NULL,
        phone VARCHAR(15),
        email VARCHAR(120),
        gender VARCHAR(20),
        date_of_birth DATE,
        join_date DATE NOT NULL,
        status VARCHAR(20) DEFAULT 'Active'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS membership_plans (
        plan_id INT AUTO_INCREMENT PRIMARY KEY,
        plan_name VARCHAR(100) NOT NULL,
        duration_months INT NOT NULL,
        fee DECIMAL(10, 2) NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS memberships (
        membership_id INT AUTO_INCREMENT PRIMARY KEY,
        member_id INT,
        plan_id INT,
        start_date DATE,
        end_date DATE,
        status VARCHAR(20) DEFAULT 'Active'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS attendance (
        attendance_id INT AUTO_INCREMENT PRIMARY KEY,
        member_id INT,
        attendance_date DATE,
        check_in TIME,
        check_out TIME
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS payments (
        payment_id INT AUTO_INCREMENT PRIMARY KEY,
        member_id INT,
        amount DECIMAL(10, 2),
        payment_date DATE,
        payment_method VARCHAR(50),
        status VARCHAR(20) DEFAULT 'Paid'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS equipment (
        equipment_id INT AUTO_INCREMENT PRIMARY KEY,
        equipment_name VARCHAR(100) NOT NULL,
        category VARCHAR(50),
        quantity INT DEFAULT 1,
        condition_status VARCHAR(30) DEFAULT 'Good'
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS exercises (
        exercise_id INT AUTO_INCREMENT PRIMARY KEY,
        exercise_name VARCHAR(100) NOT NULL,
        muscle_group VARCHAR(50),
        difficulty VARCHAR(30)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS maintenance (
        maintenance_id INT AUTO_INCREMENT PRIMARY KEY,
        equipment_id INT,
        issue_description VARCHAR(255),
        maintenance_date DATE,
        status VARCHAR(30) DEFAULT 'Scheduled'
    )
    """,
]


def ensure_schema(conn):
    """Create default GymFit tables if they do not yet exist."""
    global _schema_initialized
    if _schema_initialized:
        return
    cursor = conn.cursor()
    try:
        for statement in SCHEMA_STATEMENTS:
            cursor.execute(statement)
        conn.commit()
        _schema_initialized = True
    finally:
        cursor.close()


def get_connection():
    """Return a MySQL connection; raises RuntimeError with a friendly message if DB is unavailable."""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        ensure_schema(conn)
        return conn
    except MySQLError as e:
        raise RuntimeError(f"Database connection failed: {e}")


def get_tables(conn=None):
    """Return list of table names. Accepts an existing connection or opens a new one."""
    close = False
    if conn is None:
        conn = get_connection()
        close = True
    cursor = conn.cursor()
    cursor.execute("SHOW TABLES")
    tables = [row[0] for row in cursor.fetchall()]
    cursor.close()
    if close:
        conn.close()
    return tables


# ── ERROR HANDLERS ────────────────────────────────────────────────────────────

@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404,
                           message="Page Not Found",
                           detail="The page you're looking for doesn't exist."), 404


@app.errorhandler(500)
def server_error(e):
    return render_template("error.html", code=500,
                           message="Server Error",
                           detail=str(e)), 500


# ── DASHBOARD ─────────────────────────────────────────────────────────────────

@app.route("/")
def dashboard():
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SHOW TABLES")
        tables = [row[0] for row in cursor.fetchall()]
        counts = {}
        for table in tables:
            cursor.execute(f"SELECT COUNT(*) FROM `{table}`")
            counts[table] = cursor.fetchone()[0]
        total_records = sum(counts.values())
        cursor.close()
        conn.close()
        db_error = None
    except RuntimeError as e:
        tables, counts, total_records = [], {}, 0
        db_error = str(e)

    return render_template(
        "dashboard.html",
        tables=tables,
        counts=counts,
        total_records=total_records,
        db_error=db_error,
    )


# ── TABLE VIEW ────────────────────────────────────────────────────────────────

@app.route("/table/<table_name>")
def view_table(table_name):
    try:
        conn = get_connection()
    except RuntimeError as e:
        flash(str(e))
        return redirect(url_for("dashboard"))

    cursor = conn.cursor()
    cursor.execute("SHOW TABLES")
    tables = [row[0] for row in cursor.fetchall()]
    cursor.close()

    if table_name not in tables:
        conn.close()
        abort(404)

    # Fetch column names even when the table is empty
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"SELECT * FROM `{table_name}` LIMIT 100")
    rows = cursor.fetchall()

    # Get column names from cursor description (works even if rows == [])
    columns = [desc[0] for desc in cursor.description] if cursor.description else []

    cursor.close()
    conn.close()

    return render_template(
        "table.html",
        table_name=table_name,
        tables=tables,
        rows=rows,
        columns=columns,
    )


# ── ADD MEMBER ────────────────────────────────────────────────────────────────

@app.route("/members/add", methods=["GET", "POST"])
def add_member():
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip() or None
        email = request.form.get("email", "").strip() or None
        gender = request.form.get("gender") or None
        dob = request.form.get("date_of_birth") or None
        join_date = request.form.get("join_date")
        status = request.form.get("status") or "Active"

        if not full_name or not join_date:
            flash("Name and Join Date are required.", "error")
            return redirect(url_for("add_member"))

        try:
            conn = get_connection()
        except RuntimeError as e:
            flash(str(e), "error")
            return redirect(url_for("add_member"))

        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT INTO members
                (full_name, phone, email, gender, date_of_birth, join_date, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """, (full_name, phone, email, gender, dob, join_date, status))
            conn.commit()
            flash("Member added successfully! 🎉", "success")
        except MySQLError as error:
            conn.rollback()
            flash(f"Database error: {error}", "error")
        finally:
            cursor.close()
            conn.close()

        return redirect(url_for("view_table", table_name="members"))

    return render_template("member_form.html", member=None, title="Add New Member")


# ── EDIT MEMBER ───────────────────────────────────────────────────────────────

@app.route("/members/edit/<int:member_id>", methods=["GET", "POST"])
def edit_member(member_id):
    try:
        conn = get_connection()
    except RuntimeError as e:
        flash(str(e), "error")
        return redirect(url_for("dashboard"))

    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM members WHERE member_id = %s", (member_id,))
    member = cursor.fetchone()

    if not member:
        cursor.close()
        conn.close()
        abort(404)

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip() or None
        email = request.form.get("email", "").strip() or None
        gender = request.form.get("gender") or None
        dob = request.form.get("date_of_birth") or None
        join_date = request.form.get("join_date")
        status = request.form.get("status") or "Active"

        if not full_name or not join_date:
            cursor.close()
            conn.close()
            flash("Name and Join Date are required.", "error")
            return redirect(url_for("edit_member", member_id=member_id))

        try:
            cursor.execute("""
                UPDATE members
                SET full_name=%s,
                    phone=%s,
                    email=%s,
                    gender=%s,
                    date_of_birth=%s,
                    join_date=%s,
                    status=%s
                WHERE member_id=%s
            """, (full_name, phone, email, gender, dob, join_date, status, member_id))
            conn.commit()
            flash("Member updated successfully! ✅", "success")
        except MySQLError as error:
            conn.rollback()
            flash(f"Database error: {error}", "error")
        finally:
            cursor.close()
            conn.close()

        return redirect(url_for("view_table", table_name="members"))

    cursor.close()
    conn.close()
    return render_template("member_form.html", member=member, title="Edit Member")


# ── DELETE MEMBER ─────────────────────────────────────────────────────────────

@app.route("/members/delete/<int:member_id>", methods=["POST"])
def delete_member(member_id):
    try:
        conn = get_connection()
    except RuntimeError as e:
        flash(str(e), "error")
        return redirect(url_for("view_table", table_name="members"))

    cursor = conn.cursor()
    try:
        cursor.execute("DELETE FROM members WHERE member_id = %s", (member_id,))
        conn.commit()
        flash("Member deleted successfully.", "success")
    except MySQLError as error:
        conn.rollback()
        flash(f"Cannot delete member: {error}", "error")
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for("view_table", table_name="members"))


# ── AI ASSISTANT ──────────────────────────────────────────────────────────────

@app.route("/ai")
def ai_assistant():
    return render_template("ai.html")


@app.route("/ask-ai", methods=["POST"])
def ask_ai():
    data = request.get_json(silent=True) or {}
    question = data.get("question", "").lower().strip()

    if not question:
        return jsonify({"answer": "Please enter a question."})

    responses = {
        "hello": "Hello! Welcome to GymFit AI Assistant. How can I help you? 👋",
        "hi": "Hi! Welcome to GymFit. Ask me anything about your gym.",
        "gym": "GymFit helps manage members, memberships, attendance, payments and equipment.",
        "membership": "You can manage membership records from the Memberships section. Click on 💳 Memberships in the sidebar.",
        "payment": "You can view payment records in the Payments section. Click on 💰 Payments in the sidebar.",
        "attendance": "You can check gym attendance records in the Attendance section.",
        "member": "Open the Members section to view and manage gym members. You can Add, Edit and Delete members.",
        "add": "To add a member, go to Members and click '+ Add Member'. Fill in the required details and save.",
        "database": "Your GymFit project uses a MySQL database connected through Flask.",
        "python": "Python is the backend programming language used in this project.",
        "flask": "Flask is a Python web framework used to build the GymFit website.",
        "equipment": "Open the Equipment section to view and manage gym equipment details.",
        "exercise": "Open the Exercises section to explore and manage exercise records.",
        "help": "I can help with gym management, members, memberships, payments, attendance and database information.",
        "bye": "Goodbye! Have a great gym session! 💪",
    }

    answer = (
        "I am GymFit Assistant. I can help with gym management, "
        "members, memberships, payments, attendance and database questions. "
        "Please ask me something related to these topics."
    )

    for keyword, reply in responses.items():
        if keyword in question:
            answer = reply
            break

    return jsonify({"answer": answer})


# ── HEALTH CHECK ──────────────────────────────────────────────────────────────

@app.route("/health")
def health():
    try:
        conn = get_connection()
        conn.close()
        return jsonify({"status": "connected", "database": DB_CONFIG.get("database", "unknown")})
    except RuntimeError as e:
        return jsonify({"status": "error", "message": str(e)}), 503


# ── TEST ROUTE ────────────────────────────────────────────────────────────────

@app.route("/test")
def test():
    return "<h1 style='font-family:Arial;color:green;padding:40px'>✅ GymFit Management System is Working!</h1>"


# ── RUN ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true",
    )
