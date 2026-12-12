"""Dashboards: a different one for admins, instructors and students."""
from flask import Blueprint, g, render_template

from db import query_all, query_one
from helpers import login_required

bp = Blueprint("dashboard", __name__)


def latest_announcements(user):
    """Newest 5 announcements this user can see: general ones + their courses."""
    if user["role"] == "admin":
        where = "1 = 1"
        params = ()
    elif user["role"] == "instructor":
        where = "a.course_id IS NULL OR c.instructor_id = %s"
        params = (user["id"],)
    else:
        where = "a.course_id IS NULL OR a.course_id IN (SELECT course_id FROM enrollments WHERE student_id = %s)"
        params = (user["id"],)

    return query_all(
        """SELECT a.*, u.name AS author_name, c.code AS course_code
           FROM announcements a
           JOIN users u ON u.id = a.author_id
           LEFT JOIN courses c ON c.id = a.course_id
           WHERE """ + where + """
           ORDER BY a.pinned DESC, a.created_at DESC
           LIMIT 5""",
        params,
    )


@bp.route("/dashboard")
@login_required
def index():
    role = g.user["role"]
    if role == "admin":
        return admin_dashboard()
    if role == "instructor":
        return instructor_dashboard()
    return student_dashboard()


def admin_dashboard():
    counts = {
        "users": query_one("SELECT COUNT(*) AS n FROM users")["n"],
        "students": query_one("SELECT COUNT(*) AS n FROM users WHERE role = 'student'")["n"],
        "instructors": query_one("SELECT COUNT(*) AS n FROM users WHERE role = 'instructor'")["n"],
        "active_courses": query_one("SELECT COUNT(*) AS n FROM courses WHERE status = 'active'")["n"],
        "enrollments": query_one("SELECT COUNT(*) AS n FROM enrollments")["n"],
        "no_instructor": query_one("SELECT COUNT(*) AS n FROM courses WHERE instructor_id IS NULL AND status = 'active'")["n"],
    }
    recent_users = query_all("SELECT * FROM users ORDER BY created_at DESC, id DESC LIMIT 5")
    # Active courses that still need an instructor
    unassigned = query_all("SELECT * FROM courses WHERE instructor_id IS NULL AND status = 'active' ORDER BY code")
    recent_courses = query_all(
        """SELECT c.*, u.name AS instructor_name,
                  (SELECT COUNT(*) FROM enrollments e WHERE e.course_id = c.id) AS student_count
           FROM courses c LEFT JOIN users u ON u.id = c.instructor_id
           ORDER BY c.created_at DESC, c.id DESC LIMIT 5"""
    )
    return render_template(
        "dashboard/admin.html",
        counts=counts,
        recent_users=recent_users,
        recent_courses=recent_courses,
        unassigned=unassigned,
        announcements=latest_announcements(g.user),
    )


def instructor_dashboard():
    me = g.user["id"]

    courses = query_all(
        """SELECT c.*, (SELECT COUNT(*) FROM enrollments e WHERE e.course_id = c.id) AS student_count
           FROM courses c WHERE c.instructor_id = %s AND c.status = 'active' ORDER BY c.code""",
        (me,),
    )

    # Different students across all my courses
    total_students = query_one(
        """SELECT COUNT(DISTINCT e.student_id) AS n
           FROM enrollments e JOIN courses c ON c.id = e.course_id
           WHERE c.instructor_id = %s""",
        (me,),
    )["n"]

    # Submissions without a score still need grading
    to_grade = query_one(
        """SELECT COUNT(*) AS n
           FROM submissions s
           JOIN assignments a ON a.id = s.assignment_id
           JOIN courses c ON c.id = a.course_id
           WHERE c.instructor_id = %s AND s.score IS NULL""",
        (me,),
    )["n"]

    upcoming = query_all(
        """SELECT a.*, c.code AS course_code
           FROM assignments a JOIN courses c ON c.id = a.course_id
           WHERE c.instructor_id = %s AND a.due_date >= NOW()
           ORDER BY a.due_date LIMIT 5""",
        (me,),
    )

    recent_submissions = query_all(
        """SELECT s.*, u.name AS student_name, a.title AS assignment_title, a.course_id, c.code AS course_code
           FROM submissions s
           JOIN users u ON u.id = s.student_id
           JOIN assignments a ON a.id = s.assignment_id
           JOIN courses c ON c.id = a.course_id
           WHERE c.instructor_id = %s
           ORDER BY s.submitted_at DESC LIMIT 6""",
        (me,),
    )

    return render_template(
        "dashboard/instructor.html",
        courses=courses,
        total_students=total_students,
        to_grade=to_grade,
        upcoming=upcoming,
        recent_submissions=recent_submissions,
        announcements=latest_announcements(g.user),
    )


def student_dashboard():
    me = g.user["id"]

    courses = query_all(
        """SELECT c.*, u.name AS instructor_name
           FROM enrollments e
           JOIN courses c ON c.id = e.course_id
           LEFT JOIN users u ON u.id = c.instructor_id
           WHERE e.student_id = %s AND c.status = 'active'
           ORDER BY c.code""",
        (me,),
    )

    # Assignments in my courses that I haven't submitted
    pending = query_all(
        """SELECT a.*, c.code AS course_code
           FROM assignments a
           JOIN enrollments e ON e.course_id = a.course_id AND e.student_id = %s
           JOIN courses c ON c.id = a.course_id
           WHERE a.id NOT IN (SELECT assignment_id FROM submissions WHERE student_id = %s)
           ORDER BY a.due_date LIMIT 6""",
        (me, me),
    )

    # Published quizzes that are still open and that I haven't taken
    open_quizzes = query_all(
        """SELECT q.*, c.code AS course_code
           FROM quizzes q
           JOIN enrollments e ON e.course_id = q.course_id AND e.student_id = %s
           JOIN courses c ON c.id = q.course_id
           WHERE q.published = TRUE
             AND (q.due_date IS NULL OR q.due_date > NOW())
             AND q.id NOT IN (SELECT quiz_id FROM quiz_attempts WHERE student_id = %s)""",
        (me, me),
    )

    # Attendance rate: (present + late) / all records
    attendance = query_one(
        """SELECT COUNT(*) AS total,
                  SUM(status IN ('present', 'late')) AS attended
           FROM attendance_records WHERE student_id = %s""",
        (me,),
    )
    attendance_rate = None
    if attendance["total"] > 0:
        attendance_rate = round(attendance["attended"] / attendance["total"] * 100)

    return render_template(
        "dashboard/student.html",
        courses=courses,
        pending=pending,
        open_quizzes=open_quizzes,
        attendance_rate=attendance_rate,
        announcements=latest_announcements(g.user),
    )
