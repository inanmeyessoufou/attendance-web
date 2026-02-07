import sqlite3
from datetime import datetime, date
from flask import Flask, render_template, request, redirect, url_for, flash

DB_NAME = "attendance.db"

app = Flask(__name__)
app.secret_key = "change-this-to-any-random-string"


# ---------------- DB ----------------
def connect():
    return sqlite3.connect(DB_NAME)


def create_tables():
    conn = connect()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS students (
        student_id TEXT PRIMARY KEY,
        full_name TEXT NOT NULL,
        class_name TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS attendance (
        attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT NOT NULL,
        date TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('Present','Absent','Late')),
        recorded_at TEXT NOT NULL,
        UNIQUE(student_id, date),
        FOREIGN KEY(student_id) REFERENCES students(student_id)
    )
    """)

    conn.commit()
    conn.close()


def get_students():
    conn = connect()
    cur = conn.cursor()
    cur.execute("SELECT student_id, full_name, class_name FROM students ORDER BY class_name, full_name")
    rows = cur.fetchall()
    conn.close()
    return rows


# ---------------- ROUTES ----------------
@app.route("/")
def index():
    create_tables()
    students = get_students()
    return render_template("index.html", total_students=len(students))


@app.route("/students", methods=["GET", "POST"])
def students():
    create_tables()

    if request.method == "POST":
        sid = request.form.get("student_id", "").strip()
        name = request.form.get("full_name", "").strip()
        cls = request.form.get("class_name", "").strip()

        if not sid or not name or not cls:
            flash("All fields are required.", "danger")
            return redirect(url_for("students"))

        conn = connect()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO students(student_id, full_name, class_name, created_at)
                VALUES (?, ?, ?, ?)
            """, (sid, name, cls, datetime.now().isoformat(timespec="seconds")))
            conn.commit()
            flash("Student added successfully.", "success")
        except sqlite3.IntegrityError:
            flash("Student ID already exists.", "danger")
        finally:
            conn.close()

        return redirect(url_for("students"))

    rows = get_students()
    return render_template("students.html", students=rows)


@app.route("/attendance", methods=["GET", "POST"])
def attendance():
    create_tables()
    students = get_students()
    today = date.today().isoformat()

    if request.method == "POST":
        sid = request.form.get("student_id", "").strip()
        att_date = request.form.get("date", "").strip()
        status = request.form.get("status", "").strip()

        if not sid or not att_date or not status:
            flash("All fields are required.", "danger")
            return redirect(url_for("attendance"))

        # validate date format
        try:
            datetime.strptime(att_date, "%Y-%m-%d")
        except ValueError:
            flash("Date must be YYYY-MM-DD.", "danger")
            return redirect(url_for("attendance"))

        conn = connect()
        cur = conn.cursor()
        try:
            cur.execute("""
                INSERT INTO attendance(student_id, date, status, recorded_at)
                VALUES (?, ?, ?, ?)
            """, (sid, att_date, status, datetime.now().isoformat(timespec="seconds")))
            conn.commit()
            flash("Attendance saved.", "success")
        except sqlite3.IntegrityError:
            # already exists -> update
            cur.execute("""
                UPDATE attendance
                SET status = ?, recorded_at = ?
                WHERE student_id = ? AND date = ?
            """, (status, datetime.now().isoformat(timespec="seconds"), sid, att_date))
            conn.commit()
            flash("Attendance updated (was already recorded).", "warning")
        finally:
            conn.close()

        return redirect(url_for("attendance", view_date=att_date))

    # View attendance for a date
    view_date = request.args.get("view_date", today)
    try:
        datetime.strptime(view_date, "%Y-%m-%d")
    except ValueError:
        view_date = today

    conn = connect()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.student_id, s.full_name, s.class_name,
               COALESCE(a.status, 'Not Marked') AS status
        FROM students s
        LEFT JOIN attendance a
            ON s.student_id = a.student_id AND a.date = ?
        ORDER BY s.class_name, s.full_name
    """, (view_date,))
    table = cur.fetchall()
    conn.close()

    return render_template("attendance.html", students=students, table=table, view_date=view_date, today=today)


@app.route("/report", methods=["GET", "POST"])
def report():
    create_tables()
    students = get_students()

    report_data = None

    if request.method == "POST":
        sid = request.form.get("student_id", "").strip()
        if not sid:
            flash("Select a student.", "danger")
            return redirect(url_for("report"))

        conn = connect()
        cur = conn.cursor()

        cur.execute("SELECT full_name, class_name FROM students WHERE student_id = ?", (sid,))
        student = cur.fetchone()
        if not student:
            conn.close()
            flash("Student not found.", "danger")
            return redirect(url_for("report"))

        name, cls = student

        cur.execute("""
            SELECT
                COUNT(*) as total_marked,
                SUM(CASE WHEN status='Present' THEN 1 ELSE 0 END) as present_count,
                SUM(CASE WHEN status='Absent' THEN 1 ELSE 0 END) as absent_count,
                SUM(CASE WHEN status='Late' THEN 1 ELSE 0 END) as late_count
            FROM attendance
            WHERE student_id = ?
        """, (sid,))
        total, present, absent, late = cur.fetchone()
        conn.close()

        percent = 0.0 if total == 0 else (present / total) * 100

        report_data = {
            "student_id": sid,
            "name": name,
            "class_name": cls,
            "total": total,
            "present": present or 0,
            "absent": absent or 0,
            "late": late or 0,
            "percent": round(percent, 2),
        }

    return render_template("report.html", students=students, report=report_data)


if __name__ == "__main__":
    create_tables()
    app.run(debug=True)
