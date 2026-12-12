"""Assignments: create, set due date, submit work, check and grade submissions."""
from datetime import datetime, timedelta

import pymysql
from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_from_directory, url_for

import config
from db import execute, query_all, query_one
from helpers import (delete_upload, load_course, login_required, require_enrolled_student,
                     require_manage, require_view, save_upload, to_float, to_int)

bp = Blueprint("assignments", __name__, url_prefix="/courses/<int:course_id>/assignments")


def get_assignment_or_404(course_id, assignment_id):
    assignment = query_one("SELECT * FROM assignments WHERE id = %s AND course_id = %s", (assignment_id, course_id))
    if assignment is None:
        abort(404)
    return assignment


def submission_status(submission):
    """graded / late / submitted"""
    if submission["score"] is not None:
        return "graded"
    if submission["is_late"]:
        return "late"
    return "submitted"


def check_assignment_form(form):
    """Reads and checks the assignment form. Returns (values, errors)."""
    values = {
        "title": form.get("title", "").strip(),
        "instructions": form.get("instructions", "").strip(),
        "due_date": form.get("due_date", ""),
        "points": to_int(form.get("points"), 0),
        "allow_late": form.get("allow_late") == "on",  # checkbox
    }
    errors = []
    if not values["title"]:
        errors.append("Title is required.")
    if not values["instructions"]:
        errors.append("Instructions are required.")
    try:
        values["due_date"] = datetime.strptime(values["due_date"], "%Y-%m-%dT%H:%M")
    except ValueError:
        errors.append("Please choose a due date and time.")
    if not 1 <= values["points"] <= 1000:
        errors.append("Points must be between 1 and 1000.")
    return values, errors


@bp.route("/")
@login_required
def index(course_id):
    course, access = load_course(course_id)
    require_view(access)

    if access["can_manage"]:
        # Instructor: number of submissions and how many still need grading
        assignments = query_all(
            """SELECT a.*,
                      (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id = a.id) AS submitted_count,
                      (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id = a.id AND s.score IS NULL) AS ungraded_count
               FROM assignments a WHERE a.course_id = %s ORDER BY a.due_date""",
            (course_id,),
        )
    else:
        # Student: my own submission for each assignment (if any)
        assignments = query_all(
            """SELECT a.*, s.id AS submission_id, s.score, s.is_late
               FROM assignments a
               LEFT JOIN submissions s ON s.assignment_id = a.id AND s.student_id = %s
               WHERE a.course_id = %s ORDER BY a.due_date""",
            (g.user["id"], course_id),
        )

    return render_template("assignments/index.html", tab="assignments", assignments=assignments)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create(course_id):
    course, access = load_course(course_id)
    require_manage(access)

    # Default due date: one week from now at 11:59 PM
    next_week = (datetime.now() + timedelta(days=7)).replace(hour=23, minute=59, second=0, microsecond=0)
    form = {"points": 100, "allow_late": True, "due_date": next_week}
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_assignment_form(form)
        if not errors:
            assignment_id = execute(
                """INSERT INTO assignments (course_id, title, instructions, due_date, points, allow_late)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (course_id, values["title"], values["instructions"], values["due_date"], values["points"], values["allow_late"]),
            )
            flash("Assignment posted.", "success")
            return redirect(url_for("assignments.show", course_id=course_id, assignment_id=assignment_id))

    return render_template("assignments/form.html", tab="assignments", form=form, errors=errors, assignment=None)


@bp.route("/<int:assignment_id>")
@login_required
def show(course_id, assignment_id):
    course, access = load_course(course_id)
    require_view(access)
    assignment = get_assignment_or_404(course_id, assignment_id)
    is_past_due = datetime.now() > assignment["due_date"]

    submissions = []
    missing = []
    my_submission = None
    status_filter = request.args.get("status", "")

    if access["can_manage"]:
        # Every submission, with the student's name (JOIN users)
        all_submissions = query_all(
            """SELECT s.*, u.name AS student_name, u.email AS student_email
               FROM submissions s JOIN users u ON u.id = s.student_id
               WHERE s.assignment_id = %s ORDER BY s.submitted_at DESC""",
            (assignment_id,),
        )
        for submission in all_submissions:
            submission["status"] = submission_status(submission)
            if status_filter == "" or submission["status"] == status_filter:
                submissions.append(submission)

        # Enrolled students who have not submitted yet
        missing = query_all(
            """SELECT u.name FROM enrollments e JOIN users u ON u.id = e.student_id
               WHERE e.course_id = %s
                 AND e.student_id NOT IN (SELECT student_id FROM submissions WHERE assignment_id = %s)
               ORDER BY u.name""",
            (course_id, assignment_id),
        )
    else:
        my_submission = query_one(
            "SELECT * FROM submissions WHERE assignment_id = %s AND student_id = %s",
            (assignment_id, g.user["id"]),
        )
        if my_submission:
            my_submission["status"] = submission_status(my_submission)

    return render_template(
        "assignments/show.html",
        tab="assignments",
        assignment=assignment,
        is_past_due=is_past_due,
        submissions=submissions,
        missing=missing,
        my_submission=my_submission,
        status_filter=status_filter,
    )


@bp.route("/<int:assignment_id>/edit", methods=["GET", "POST"])
@login_required
def edit(course_id, assignment_id):
    course, access = load_course(course_id)
    require_manage(access)
    assignment = get_assignment_or_404(course_id, assignment_id)
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_assignment_form(form)
        if not errors:
            execute(
                """UPDATE assignments SET title = %s, instructions = %s, due_date = %s, points = %s, allow_late = %s
                   WHERE id = %s""",
                (values["title"], values["instructions"], values["due_date"], values["points"], values["allow_late"], assignment_id),
            )
            flash("Assignment updated.", "success")
            return redirect(url_for("assignments.show", course_id=course_id, assignment_id=assignment_id))
    else:
        form = assignment

    return render_template("assignments/form.html", tab="assignments", form=form, errors=errors, assignment=assignment)


@bp.route("/<int:assignment_id>/delete", methods=["POST"])
@login_required
def delete(course_id, assignment_id):
    course, access = load_course(course_id)
    require_manage(access)
    get_assignment_or_404(course_id, assignment_id)

    # Delete submitted files, then the assignment (submissions are removed by ON DELETE CASCADE)
    for submission in query_all("SELECT file_name FROM submissions WHERE assignment_id = %s", (assignment_id,)):
        delete_upload(submission["file_name"])
    execute("DELETE FROM assignments WHERE id = %s", (assignment_id,))

    flash("Assignment and its submissions were deleted.", "success")
    return redirect(url_for("assignments.index", course_id=course_id))


@bp.route("/<int:assignment_id>/submit", methods=["POST"])
@login_required
def submit(course_id, assignment_id):
    """A student submits (or resubmits) their work."""
    course, access = load_course(course_id)
    require_enrolled_student(access)
    assignment = get_assignment_or_404(course_id, assignment_id)
    back = url_for("assignments.show", course_id=course_id, assignment_id=assignment_id)

    answer_text = request.form.get("answer_text", "").strip()
    file = request.files.get("file")
    has_file = file is not None and file.filename != ""
    is_late = datetime.now() > assignment["due_date"]

    if is_late and not assignment["allow_late"]:
        flash("The deadline has passed and late submissions are not accepted.", "danger")
        return redirect(back)
    if not answer_text and not has_file:
        flash("Please attach a file or type your answer.", "danger")
        return redirect(back)

    old = query_one("SELECT * FROM submissions WHERE assignment_id = %s AND student_id = %s", (assignment_id, g.user["id"]))
    if old and old["score"] is not None:
        flash("This submission has already been graded and can no longer be changed.", "warning")
        return redirect(back)

    file_name, original_name, upload_error = save_upload(file)
    if upload_error:
        flash(upload_error, "danger")
        return redirect(back)

    if old is None:
        execute(
            """INSERT INTO submissions (assignment_id, student_id, answer_text, file_name, original_name, submitted_at, is_late)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (assignment_id, g.user["id"], answer_text, file_name, original_name, datetime.now(), is_late),
        )
    else:
        # Resubmitting: keep the old file unless a new one was uploaded
        if file_name:
            delete_upload(old["file_name"])
        else:
            file_name, original_name = old["file_name"], old["original_name"]
        execute(
            """UPDATE submissions SET answer_text = %s, file_name = %s, original_name = %s, submitted_at = %s, is_late = %s
               WHERE id = %s""",
            (answer_text, file_name, original_name, datetime.now(), is_late, old["id"]),
        )

    flash("Submitted (late)." if is_late else "Your work was submitted.", "success")
    return redirect(back)


@bp.route("/<int:assignment_id>/submissions/<int:submission_id>/grade", methods=["POST"])
@login_required
def grade(course_id, assignment_id, submission_id):
    course, access = load_course(course_id)
    require_manage(access)
    assignment = get_assignment_or_404(course_id, assignment_id)
    back = url_for("assignments.show", course_id=course_id, assignment_id=assignment_id)

    submission = query_one("SELECT * FROM submissions WHERE id = %s AND assignment_id = %s", (submission_id, assignment_id))
    if submission is None:
        abort(404)

    score_text = request.form.get("score", "").strip()
    feedback = request.form.get("feedback", "").strip()

    if score_text == "":
        # Empty score box = remove the grade
        execute("UPDATE submissions SET score = NULL, graded_at = NULL, feedback = %s WHERE id = %s", (feedback, submission_id))
        flash("Grade cleared.", "success")
        return redirect(back)

    score = to_float(score_text)
    if score is None or score < 0 or score > assignment["points"]:
        flash("Score must be between 0 and " + str(assignment["points"]) + ".", "danger")
        return redirect(back)

    execute(
        "UPDATE submissions SET score = %s, feedback = %s, graded_at = %s WHERE id = %s",
        (score, feedback, datetime.now(), submission_id),
    )
    flash("Grade saved.", "success")
    return redirect(back)


@bp.route("/<int:assignment_id>/submissions/<int:submission_id>/download")
@login_required
def download_submission(course_id, assignment_id, submission_id):
    course, access = load_course(course_id)
    require_view(access)
    submission = query_one("SELECT * FROM submissions WHERE id = %s AND assignment_id = %s", (submission_id, assignment_id))
    if submission is None or not submission["file_name"]:
        abort(404)

    # Students can only download their own work
    if not access["can_manage"] and submission["student_id"] != g.user["id"]:
        abort(403)

    return send_from_directory(config.UPLOAD_FOLDER, submission["file_name"],
                               as_attachment=True, download_name=submission["original_name"])
