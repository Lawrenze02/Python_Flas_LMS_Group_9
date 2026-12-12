"""Attendance: instructors mark students, students view their records."""
from datetime import date, datetime

import pymysql
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from db import execute, query_all, query_one
from helpers import load_course, login_required, require_manage, require_view

bp = Blueprint("attendance", __name__, url_prefix="/courses/<int:course_id>/attendance")

STATUSES = ["present", "late", "absent", "excused"]


def enrolled_students(course_id):
    return query_all(
        """SELECT u.id, u.name, u.id_number FROM enrollments e JOIN users u ON u.id = e.student_id
           WHERE e.course_id = %s ORDER BY u.name""",
        (course_id,),
    )


def attendance_rate(counts):
    """Present + late count as attended. Returns a percentage or None."""
    total = sum(counts.values())
    if total == 0:
        return None
    return round((counts["present"] + counts["late"]) / total * 100)


@bp.route("/")
@login_required
def index(course_id):
    course, access = load_course(course_id)
    require_view(access)

    # ----- Student: my own records -----
    if not access["can_manage"]:
        records = query_all(
            """SELECT s.class_date, s.topic, r.status
               FROM attendance_records r JOIN attendance_sessions s ON s.id = r.session_id
               WHERE s.course_id = %s AND r.student_id = %s ORDER BY s.class_date DESC""",
            (course_id, g.user["id"]),
        )
        counts = {"present": 0, "late": 0, "absent": 0, "excused": 0}
        for record in records:
            counts[record["status"]] += 1
        return render_template("attendance/student.html", tab="attendance", records=records,
                               counts=counts, rate=attendance_rate(counts))

    # ----- Instructor: class meetings + summary per student -----
    sessions = query_all(
        """SELECT s.*,
                  (SELECT COUNT(*) FROM attendance_records r WHERE r.session_id = s.id) AS total,
                  (SELECT COUNT(*) FROM attendance_records r WHERE r.session_id = s.id AND r.status IN ('present', 'late')) AS attended
           FROM attendance_sessions s WHERE s.course_id = %s ORDER BY s.class_date DESC""",
        (course_id,),
    )

    summary = []
    for student in enrolled_students(course_id):
        counts = {"present": 0, "late": 0, "absent": 0, "excused": 0}
        rows = query_all(
            """SELECT r.status, COUNT(*) AS n
               FROM attendance_records r JOIN attendance_sessions s ON s.id = r.session_id
               WHERE s.course_id = %s AND r.student_id = %s GROUP BY r.status""",
            (course_id, student["id"]),
        )
        for row in rows:
            counts[row["status"]] = row["n"]
        summary.append({"student": student, "counts": counts, "rate": attendance_rate(counts)})

    return render_template("attendance/index.html", tab="attendance", sessions=sessions, summary=summary)


def save_records(session_id, students, form):
    """Saves one record per student. The form sends status_<student id> = "present", "late", ..."""
    execute("DELETE FROM attendance_records WHERE session_id = %s", (session_id,))
    for student in students:
        status = form.get("status_" + str(student["id"]))
        if status not in STATUSES:
            status = "absent"
        execute(
            "INSERT INTO attendance_records (session_id, student_id, status) VALUES (%s, %s, %s)",
            (session_id, student["id"], status),
        )


def read_date(text):
    """Turns "2026-12-20" into a date, or None if it is not a valid date."""
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create(course_id):
    course, access = load_course(course_id)
    require_manage(access)
    students = enrolled_students(course_id)

    if request.method == "POST":
        class_date = read_date(request.form.get("class_date", ""))
        if class_date is None:
            flash("Please choose a valid date.", "danger")
        else:
            try:
                session_id = execute(
                    "INSERT INTO attendance_sessions (course_id, class_date, topic) VALUES (%s, %s, %s)",
                    (course_id, class_date, request.form.get("topic", "").strip()),
                )
            except pymysql.IntegrityError:
                flash("Attendance for that date already exists. Edit the existing record instead.", "danger")
            else:
                save_records(session_id, students, request.form)
                flash("Attendance saved.", "success")
                return redirect(url_for("attendance.index", course_id=course_id))

    # Everyone starts as "present"
    statuses = {}
    for student in students:
        statuses[student["id"]] = "present"

    return render_template("attendance/form.html", tab="attendance", students=students, statuses=statuses,
                           all_statuses=STATUSES, meeting=None, class_date=date.today().isoformat(), topic="")


@bp.route("/<int:session_id>/edit", methods=["GET", "POST"])
@login_required
def edit(course_id, session_id):
    course, access = load_course(course_id)
    require_manage(access)
    meeting = query_one("SELECT * FROM attendance_sessions WHERE id = %s AND course_id = %s", (session_id, course_id))
    if meeting is None:
        abort(404)
    students = enrolled_students(course_id)

    if request.method == "POST":
        class_date = read_date(request.form.get("class_date", ""))
        if class_date is None:
            flash("Please choose a valid date.", "danger")
        else:
            try:
                execute(
                    "UPDATE attendance_sessions SET class_date = %s, topic = %s WHERE id = %s",
                    (class_date, request.form.get("topic", "").strip(), session_id),
                )
            except pymysql.IntegrityError:
                flash("Attendance for that date already exists.", "danger")
            else:
                save_records(session_id, students, request.form)
                flash("Attendance saved.", "success")
                return redirect(url_for("attendance.index", course_id=course_id))

    # Current status of each student (students added later default to "present")
    statuses = {}
    for student in students:
        statuses[student["id"]] = "present"
    for record in query_all("SELECT student_id, status FROM attendance_records WHERE session_id = %s", (session_id,)):
        statuses[record["student_id"]] = record["status"]

    return render_template("attendance/form.html", tab="attendance", students=students, statuses=statuses,
                           all_statuses=STATUSES, meeting=meeting,
                           class_date=meeting["class_date"].isoformat(), topic=meeting["topic"] or "")


@bp.route("/<int:session_id>/delete", methods=["POST"])
@login_required
def delete(course_id, session_id):
    course, access = load_course(course_id)
    require_manage(access)
    execute("DELETE FROM attendance_sessions WHERE id = %s AND course_id = %s", (session_id, course_id))
    flash("Attendance record deleted.", "success")
    return redirect(url_for("attendance.index", course_id=course_id))
