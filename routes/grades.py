"""Grades: instructors record grades, students view their own."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from db import execute, query_all, query_one
from helpers import load_course, login_required, require_manage, require_view, to_float, to_int

bp = Blueprint("grades", __name__, url_prefix="/courses/<int:course_id>/grades")

CATEGORIES = ["exam", "quiz", "project", "recitation", "other"]


def student_grade_items(course_id, student_id, only_released_quizzes):
    """All graded work of one student in a course, from three tables:
       1. assignment submissions that have a score
       2. quiz attempts (students only see quizzes whose results were released)
       3. grades the instructor typed in
    """
    items = []

    assignment_rows = query_all(
        """SELECT a.title AS item, s.score, a.points AS max_score, s.feedback AS remarks, s.graded_at AS date
           FROM submissions s JOIN assignments a ON a.id = s.assignment_id
           WHERE a.course_id = %s AND s.student_id = %s AND s.score IS NOT NULL""",
        (course_id, student_id),
    )
    for row in assignment_rows:
        row["type"] = "assignment"
        items.append(row)

    quiz_sql = """SELECT q.title AS item, t.score, t.total_points AS max_score, '' AS remarks, t.submitted_at AS date
                  FROM quiz_attempts t JOIN quizzes q ON q.id = t.quiz_id
                  WHERE q.course_id = %s AND t.student_id = %s"""
    if only_released_quizzes:
        quiz_sql += " AND q.results_released = TRUE"
    for row in query_all(quiz_sql, (course_id, student_id)):
        row["type"] = "quiz"
        items.append(row)

    manual_rows = query_all(
        """SELECT item, category AS type, score, max_score, remarks, created_at AS date
           FROM grades WHERE course_id = %s AND student_id = %s""",
        (course_id, student_id),
    )
    items += manual_rows

    # Add the percentage to every item
    for item in items:
        item["percent"] = round(float(item["score"]) / float(item["max_score"]) * 100) if item["max_score"] else 0

    return items


def average(items):
    """Average percentage of the items, or None if there are no items."""
    if not items:
        return None
    total = 0
    for item in items:
        total += item["percent"]
    return round(total / len(items))


@bp.route("/")
@login_required
def index(course_id):
    course, access = load_course(course_id)
    require_view(access)

    # ----- Student: my grades -----
    if not access["can_manage"]:
        items = student_grade_items(course_id, g.user["id"], only_released_quizzes=True)
        return render_template("grades/student.html", tab="grades", items=items, average=average(items))

    # ----- Instructor: gradebook -----
    students = query_all(
        """SELECT u.id, u.name FROM enrollments e JOIN users u ON u.id = e.student_id
           WHERE e.course_id = %s ORDER BY u.name""",
        (course_id,),
    )

    # Class standing: each student's average over all graded work
    for student in students:
        items = student_grade_items(course_id, student["id"], only_released_quizzes=False)
        student["item_count"] = len(items)
        student["average"] = average(items)

    # Grades typed in by the instructor (optionally for one student)
    student_filter = to_int(request.args.get("student"), 0)
    sql = """SELECT gr.*, u.name AS student_name FROM grades gr
             JOIN users u ON u.id = gr.student_id WHERE gr.course_id = %s"""
    params = [course_id]
    if student_filter:
        sql += " AND gr.student_id = %s"
        params.append(student_filter)
    grades = query_all(sql + " ORDER BY gr.created_at DESC", params)

    return render_template("grades/index.html", tab="grades", students=students, grades=grades,
                           categories=CATEGORIES, student_filter=student_filter)


def check_grade_form(form):
    """Reads and checks the grade form. Returns (values, errors)."""
    values = {
        "item": form.get("item", "").strip(),
        "category": form.get("category", ""),
        "score": to_float(form.get("score")),
        "max_score": to_float(form.get("max_score")),
        "remarks": form.get("remarks", "").strip(),
    }
    errors = []
    if not values["item"]:
        errors.append("Grade item is required.")
    if values["category"] not in CATEGORIES:
        errors.append("Please choose a category.")
    if values["max_score"] is None or values["max_score"] < 1:
        errors.append("Max score must be at least 1.")
    if values["score"] is None or values["score"] < 0:
        errors.append("Score must be 0 or more.")
    elif values["max_score"] and values["score"] > values["max_score"]:
        errors.append("Score cannot be greater than the max score.")
    return values, errors


@bp.route("/", methods=["POST"])
@login_required
def create(course_id):
    course, access = load_course(course_id)
    require_manage(access)

    student_id = to_int(request.form.get("student_id"), 0)
    enrolled = query_one("SELECT id FROM enrollments WHERE course_id = %s AND student_id = %s", (course_id, student_id))
    values, errors = check_grade_form(request.form)
    if not enrolled:
        errors.insert(0, "Please choose a student enrolled in this course.")

    if errors:
        flash(" ".join(errors), "danger")
    else:
        execute(
            """INSERT INTO grades (course_id, student_id, item, category, score, max_score, remarks)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (course_id, student_id, values["item"], values["category"], values["score"], values["max_score"], values["remarks"]),
        )
        flash("Grade recorded.", "success")

    return redirect(url_for("grades.index", course_id=course_id))


def get_grade_or_404(course_id, grade_id):
    grade = query_one(
        """SELECT gr.*, u.name AS student_name FROM grades gr JOIN users u ON u.id = gr.student_id
           WHERE gr.id = %s AND gr.course_id = %s""",
        (grade_id, course_id),
    )
    if grade is None:
        abort(404)
    return grade


@bp.route("/<int:grade_id>/edit", methods=["GET", "POST"])
@login_required
def edit(course_id, grade_id):
    course, access = load_course(course_id)
    require_manage(access)
    grade = get_grade_or_404(course_id, grade_id)
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_grade_form(form)
        if not errors:
            execute(
                "UPDATE grades SET item = %s, category = %s, score = %s, max_score = %s, remarks = %s WHERE id = %s",
                (values["item"], values["category"], values["score"], values["max_score"], values["remarks"], grade_id),
            )
            flash("Grade updated.", "success")
            return redirect(url_for("grades.index", course_id=course_id))
    else:
        form = grade

    return render_template("grades/edit.html", tab="grades", grade=grade, form=form, errors=errors, categories=CATEGORIES)


@bp.route("/<int:grade_id>/delete", methods=["POST"])
@login_required
def delete(course_id, grade_id):
    course, access = load_course(course_id)
    require_manage(access)
    get_grade_or_404(course_id, grade_id)
    execute("DELETE FROM grades WHERE id = %s", (grade_id,))
    flash("Grade deleted.", "success")
    return redirect(url_for("grades.index", course_id=course_id))
