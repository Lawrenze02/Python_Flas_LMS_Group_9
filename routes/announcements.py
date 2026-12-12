"""Announcements: admins post to everyone, instructors post to their courses, everyone reads."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from db import execute, query_all, query_one
from helpers import login_required, role_required, to_int

bp = Blueprint("announcements", __name__, url_prefix="/announcements")


def my_courses(user):
    """Admin: all courses. Instructor: courses they teach. Student: courses they are in."""
    if user["role"] == "admin":
        return query_all("SELECT id, code, title FROM courses ORDER BY code")
    if user["role"] == "instructor":
        return query_all("SELECT id, code, title FROM courses WHERE instructor_id = %s ORDER BY code", (user["id"],))
    return query_all(
        """SELECT c.id, c.code, c.title FROM courses c JOIN enrollments e ON e.course_id = c.id
           WHERE e.student_id = %s ORDER BY c.code""",
        (user["id"],),
    )


def check_form(form):
    """Checks the announcement form. Returns (values, errors)."""
    values = {
        "title": form.get("title", "").strip(),
        "body": form.get("body", "").strip(),
        "course_id": to_int(form.get("course_id"), 0) or None,  # None = for everyone
        "pinned": form.get("pinned") == "on",
    }
    errors = []
    if not values["title"]:
        errors.append("Title is required.")
    if not values["body"]:
        errors.append("Message is required.")

    if values["course_id"] is None:
        if g.user["role"] != "admin":
            errors.append("Please choose one of your courses.")
    else:
        allowed_ids = [c["id"] for c in my_courses(g.user)]
        if values["course_id"] not in allowed_ids:
            errors.append("You can only post to courses you teach.")
    return values, errors


@bp.route("/")
@login_required
def index():
    courses = my_courses(g.user)
    course_ids = [c["id"] for c in courses]
    course_filter = request.args.get("course", "")
    q = request.args.get("q", "").strip()

    # Everyone sees general announcements + their own courses' announcements
    # (PyMySQL turns the Python list into a list like (1, 2, 3) for the IN check)
    conditions = ["(a.course_id IS NULL OR a.course_id IN %s)"]
    params = [course_ids or [0]]

    if course_filter == "general":
        conditions.append("a.course_id IS NULL")
    elif course_filter:
        conditions.append("a.course_id = %s")
        params.append(to_int(course_filter))
    if q:
        conditions.append("(a.title LIKE %s OR a.body LIKE %s)")
        params += ["%" + q + "%", "%" + q + "%"]

    announcements = query_all(
        """SELECT a.*, u.name AS author_name, u.role AS author_role, c.code AS course_code
           FROM announcements a
           JOIN users u ON u.id = a.author_id
           LEFT JOIN courses c ON c.id = a.course_id
           WHERE """ + " AND ".join(conditions) + """
           ORDER BY a.pinned DESC, a.created_at DESC LIMIT 100""",
        params,
    )

    return render_template("announcements/index.html", announcements=announcements, courses=courses,
                           course_filter=course_filter, q=q)


@bp.route("/new", methods=["GET", "POST"])
@role_required("admin", "instructor")
def create():
    form = {"course_id": to_int(request.args.get("course"), 0)}
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_form(form)
        if not errors:
            execute(
                "INSERT INTO announcements (course_id, author_id, title, body, pinned) VALUES (%s, %s, %s, %s, %s)",
                (values["course_id"], g.user["id"], values["title"], values["body"], values["pinned"]),
            )
            flash("Announcement posted.", "success")
            if values["course_id"]:
                return redirect(url_for("courses.show", course_id=values["course_id"]))
            return redirect(url_for("announcements.index"))

    return render_template("announcements/form.html", form=form, errors=errors, courses=my_courses(g.user), is_edit=False)


def get_own_announcement(announcement_id):
    """Admins can change any announcement; instructors only their own."""
    announcement = query_one("SELECT * FROM announcements WHERE id = %s", (announcement_id,))
    if announcement is None:
        abort(404)
    if g.user["role"] != "admin" and announcement["author_id"] != g.user["id"]:
        abort(403)
    return announcement


@bp.route("/<int:announcement_id>/edit", methods=["GET", "POST"])
@role_required("admin", "instructor")
def edit(announcement_id):
    announcement = get_own_announcement(announcement_id)
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_form(form)
        if not errors:
            execute(
                "UPDATE announcements SET course_id = %s, title = %s, body = %s, pinned = %s WHERE id = %s",
                (values["course_id"], values["title"], values["body"], values["pinned"], announcement_id),
            )
            flash("Announcement updated.", "success")
            return redirect(url_for("announcements.index"))
    else:
        form = announcement

    return render_template("announcements/form.html", form=form, errors=errors, courses=my_courses(g.user),
                           is_edit=True, announcement=announcement)


@bp.route("/<int:announcement_id>/delete", methods=["POST"])
@role_required("admin", "instructor")
def delete(announcement_id):
    get_own_announcement(announcement_id)
    execute("DELETE FROM announcements WHERE id = %s", (announcement_id,))
    flash("Announcement deleted.", "success")
    return redirect(url_for("announcements.index"))
