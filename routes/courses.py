"""Courses: list, create, edit, delete, enroll, and class lists."""
import math

import pymysql
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from db import execute, query_all, query_one
from helpers import delete_upload, load_course, login_required, require_manage, role_required, to_int

bp = Blueprint("courses", __name__, url_prefix="/courses")

PAGE_SIZE = 9


@bp.route("/")
@login_required
def index():
    """List of courses.

    "view" decides which courses are listed:
      all       - every course (admin default)
      teaching  - courses I teach (instructor default)
      enrolled  - courses I am in (student default)
      available - active courses I can still join (students)
    """
    me = g.user
    default_view = {"admin": "all", "instructor": "teaching", "student": "enrolled"}[me["role"]]
    view = request.args.get("view", default_view)
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "")
    sort = request.args.get("sort", "code")
    page = max(to_int(request.args.get("page"), 1), 1)

    conditions = []
    params = []
    if q:
        conditions.append("(c.code LIKE %s OR c.title LIKE %s OR c.description LIKE %s)")
        params += ["%" + q + "%", "%" + q + "%", "%" + q + "%"]
    if view == "teaching":
        conditions.append("c.instructor_id = %s")
        params.append(me["id"])
    if view == "enrolled":
        conditions.append("c.id IN (SELECT course_id FROM enrollments WHERE student_id = %s)")
        params.append(me["id"])
    if view == "available":
        conditions.append("c.id NOT IN (SELECT course_id FROM enrollments WHERE student_id = %s)")
        params.append(me["id"])
    if status in ("active", "archived"):
        conditions.append("c.status = %s")
        params.append(status)
    # Students only see active courses (except the ones they are already in)
    if me["role"] == "student" and view != "enrolled":
        conditions.append("c.status = 'active'")

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions)

    order_by = {"code": "c.code", "title": "c.title", "newest": "c.created_at DESC"}.get(sort, "c.code")

    total = query_one("SELECT COUNT(*) AS n FROM courses c " + where, params)["n"]
    courses = query_all(
        """SELECT c.*, u.name AS instructor_name,
                  (SELECT COUNT(*) FROM enrollments e WHERE e.course_id = c.id) AS student_count,
                  (SELECT COUNT(*) FROM enrollments e WHERE e.course_id = c.id AND e.student_id = %s) AS i_am_enrolled
           FROM courses c
           LEFT JOIN users u ON u.id = c.instructor_id
           """ + where + " ORDER BY " + order_by + " LIMIT %s OFFSET %s",
        [me["id"]] + params + [PAGE_SIZE, (page - 1) * PAGE_SIZE],
    )

    return render_template(
        "courses/index.html",
        courses=courses,
        total=total,
        page=page,
        pages=max(math.ceil(total / PAGE_SIZE), 1),
        filters={"q": q, "status": status, "sort": sort, "view": view},
    )


def get_instructors():
    """Instructors for the "Instructor" dropdown."""
    return query_all("SELECT id, name, email FROM users WHERE role = 'instructor' AND active = TRUE ORDER BY name")


def check_course_form(form):
    """Reads and checks the course form. Returns (values, errors)."""
    values = {
        "code": form.get("code", "").strip().upper(),
        "title": form.get("title", "").strip(),
        "description": form.get("description", "").strip(),
        "schedule": form.get("schedule", "").strip(),
        "units": to_int(form.get("units"), -1),
        "capacity": to_int(form.get("capacity"), -1),
        "status": form.get("status", "active"),
    }
    errors = []
    if not values["code"]:
        errors.append("Course code is required.")
    if not values["title"]:
        errors.append("Course title is required.")
    if not 0 <= values["units"] <= 10:
        errors.append("Units must be between 0 and 10.")
    if not 1 <= values["capacity"] <= 500:
        errors.append("Capacity must be between 1 and 500.")
    if values["status"] not in ("active", "archived"):
        errors.append("Invalid status.")
    return values, errors


def choose_instructor(form):
    """Admins pick the instructor from the dropdown.
    An instructor always becomes the instructor of a course they create.
    Returns (instructor_id or None, error message or None)."""
    if g.user["role"] != "admin":
        return g.user["id"], None

    instructor_id = to_int(form.get("instructor_id"), 0)
    if instructor_id == 0:
        return None, None
    found = query_one("SELECT id FROM users WHERE id = %s AND role = 'instructor'", (instructor_id,))
    if found is None:
        return None, "Please choose a valid instructor."
    return instructor_id, None


@bp.route("/new", methods=["GET", "POST"])
@role_required("admin", "instructor")
def create():
    form = {"units": 3, "capacity": 40, "status": "active"}
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_course_form(form)
        instructor_id, instructor_error = choose_instructor(form)
        if instructor_error:
            errors.append(instructor_error)

        if not errors:
            try:
                course_id = execute(
                    """INSERT INTO courses (code, title, description, schedule, units, capacity, status, instructor_id)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (values["code"], values["title"], values["description"], values["schedule"],
                     values["units"], values["capacity"], values["status"], instructor_id),
                )
            except pymysql.IntegrityError:
                errors.append("That course code is already in use.")
            else:
                flash("Course " + values["code"] + " was created.", "success")
                return redirect(url_for("courses.show", course_id=course_id))

    return render_template("courses/form.html", form=form, errors=errors, instructors=get_instructors(), is_edit=False)


@bp.route("/<int:course_id>")
@login_required
def show(course_id):
    """Course details. Students who are not enrolled see an overview and an Enroll button."""
    course, access = load_course(course_id)

    # Related records: the enrolled students (JOIN users)
    students = query_all(
        """SELECT u.id, u.name, u.email FROM enrollments e
           JOIN users u ON u.id = e.student_id
           WHERE e.course_id = %s ORDER BY u.name""",
        (course_id,),
    )

    counts = None
    announcements = []
    if access["can_view"]:
        counts = {
            "materials": query_one("SELECT COUNT(*) AS n FROM materials WHERE course_id = %s", (course_id,))["n"],
            "assignments": query_one("SELECT COUNT(*) AS n FROM assignments WHERE course_id = %s", (course_id,))["n"],
            "quizzes": query_one("SELECT COUNT(*) AS n FROM quizzes WHERE course_id = %s", (course_id,))["n"],
            "discussions": query_one("SELECT COUNT(*) AS n FROM discussions WHERE course_id = %s", (course_id,))["n"],
        }
        announcements = query_all(
            """SELECT a.*, u.name AS author_name FROM announcements a
               JOIN users u ON u.id = a.author_id
               WHERE a.course_id = %s ORDER BY a.pinned DESC, a.created_at DESC LIMIT 3""",
            (course_id,),
        )

    return render_template("courses/show.html", tab="overview", students=students, counts=counts, announcements=announcements)


@bp.route("/<int:course_id>/edit", methods=["GET", "POST"])
@login_required
def edit(course_id):
    course, access = load_course(course_id)
    require_manage(access)
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_course_form(form)

        # Only an admin can change the instructor
        instructor_id = course["instructor_id"]
        if g.user["role"] == "admin":
            instructor_id, instructor_error = choose_instructor(form)
            if instructor_error:
                errors.append(instructor_error)

        if not errors:
            try:
                execute(
                    """UPDATE courses
                       SET code = %s, title = %s, description = %s, schedule = %s,
                           units = %s, capacity = %s, status = %s, instructor_id = %s
                       WHERE id = %s""",
                    (values["code"], values["title"], values["description"], values["schedule"],
                     values["units"], values["capacity"], values["status"], instructor_id, course_id),
                )
            except pymysql.IntegrityError:
                errors.append("That course code is already in use.")
            else:
                flash("Course updated.", "success")
                return redirect(url_for("courses.show", course_id=course_id))
    else:
        form = course

    return render_template("courses/form.html", form=form, errors=errors, instructors=get_instructors(), is_edit=True)


@bp.route("/<int:course_id>/delete", methods=["POST"])
@role_required("admin")
def delete(course_id):
    course, access = load_course(course_id)

    # Delete the course's files from the uploads folder
    files = query_all("SELECT file_name FROM materials WHERE course_id = %s", (course_id,))
    files += query_all(
        """SELECT s.file_name FROM submissions s
           JOIN assignments a ON a.id = s.assignment_id WHERE a.course_id = %s""",
        (course_id,),
    )
    for row in files:
        delete_upload(row["file_name"])

    # ON DELETE CASCADE removes everything else in the course
    execute("DELETE FROM courses WHERE id = %s", (course_id,))
    flash("Course " + course["code"] + " and all its content were deleted.", "success")
    return redirect(url_for("courses.index"))


# ---------- Enrollment ----------

@bp.route("/<int:course_id>/enroll", methods=["POST"])
@role_required("student")
def enroll(course_id):
    course, access = load_course(course_id)

    if course["status"] != "active":
        flash("This course is not open for enrollment.", "danger")
    elif access["is_enrolled"]:
        flash("You are already enrolled in this course.", "info")
    elif course["student_count"] >= course["capacity"]:
        flash("Sorry, this course is already full.", "danger")
    else:
        execute("INSERT INTO enrollments (course_id, student_id) VALUES (%s, %s)", (course_id, g.user["id"]))
        flash("You are now enrolled in " + course["code"] + ".", "success")

    return redirect(url_for("courses.show", course_id=course_id))


@bp.route("/<int:course_id>/unenroll", methods=["POST"])
@role_required("student")
def unenroll(course_id):
    course, access = load_course(course_id)
    execute("DELETE FROM enrollments WHERE course_id = %s AND student_id = %s", (course_id, g.user["id"]))
    flash("You have dropped " + course["code"] + ".", "info")
    return redirect(url_for("courses.index", view="available"))


@bp.route("/<int:course_id>/students")
@login_required
def students(course_id):
    """Class list. Admins can also add students."""
    course, access = load_course(course_id)
    require_manage(access)

    students = query_all(
        """SELECT u.id, u.name, u.email, u.id_number, e.enrolled_at
           FROM enrollments e JOIN users u ON u.id = e.student_id
           WHERE e.course_id = %s ORDER BY u.name""",
        (course_id,),
    )

    # Students who are not in the course yet (for the admin's "Add" list)
    q = request.args.get("q", "").strip()
    candidates = []
    if access["is_admin"]:
        candidates = query_all(
            """SELECT id, name, email FROM users
               WHERE role = 'student' AND active = TRUE
                 AND id NOT IN (SELECT student_id FROM enrollments WHERE course_id = %s)
                 AND (name LIKE %s OR email LIKE %s)
               ORDER BY name LIMIT 50""",
            (course_id, "%" + q + "%", "%" + q + "%"),
        )

    return render_template("courses/students.html", tab="students", students=students, candidates=candidates, q=q)


@bp.route("/<int:course_id>/students/add", methods=["POST"])
@role_required("admin")
def add_student(course_id):
    course, access = load_course(course_id)
    student = query_one("SELECT * FROM users WHERE id = %s AND role = 'student'", (to_int(request.form.get("student_id")),))

    if student is None:
        flash("Please choose a valid student.", "danger")
    elif course["student_count"] >= course["capacity"]:
        flash("The course is full. Increase the capacity first.", "danger")
    else:
        try:
            execute("INSERT INTO enrollments (course_id, student_id) VALUES (%s, %s)", (course_id, student["id"]))
            flash(student["name"] + " was added to " + course["code"] + ".", "success")
        except pymysql.IntegrityError:
            flash(student["name"] + " is already enrolled.", "info")

    return redirect(url_for("courses.students", course_id=course_id))


@bp.route("/<int:course_id>/students/<int:student_id>/remove", methods=["POST"])
@role_required("admin")
def remove_student(course_id, student_id):
    load_course(course_id)
    execute("DELETE FROM enrollments WHERE course_id = %s AND student_id = %s", (course_id, student_id))
    flash("Student removed from the class list.", "success")
    return redirect(url_for("courses.students", course_id=course_id))
