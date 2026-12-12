"""Helpers shared by all the routes: login checks, course permissions, file uploads."""
import os
import uuid
from functools import wraps

from flask import abort, flash, g, redirect, request, session, url_for

import config
from db import query_one


# ---------- Login and roles ----------

def login_required(view):
    """Only logged-in users can open this page. Others go to the login page."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def role_required(*roles):
    """Only users with one of these roles can open this page. Others get 403."""
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if g.user is None:
                return redirect(url_for("auth.login"))
            if g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapper
    return decorator


# ---------- Courses ----------

def load_course(course_id):
    """Gets the course (with the instructor's name) and what the current user may do in it.

    Returns (course, access). Shows a 404 page if the course does not exist.
    """
    course = query_one(
        """SELECT c.*, u.name AS instructor_name, u.email AS instructor_email,
                  (SELECT COUNT(*) FROM enrollments e WHERE e.course_id = c.id) AS student_count
           FROM courses c
           LEFT JOIN users u ON u.id = c.instructor_id
           WHERE c.id = %s""",
        (course_id,),
    )
    if course is None:
        abort(404)

    user = g.user
    is_admin = user["role"] == "admin"
    is_instructor = course["instructor_id"] == user["id"]
    is_enrolled = query_one(
        "SELECT id FROM enrollments WHERE course_id = %s AND student_id = %s",
        (course_id, user["id"]),
    ) is not None

    access = {
        "is_admin": is_admin,
        "is_instructor": is_instructor,
        "is_enrolled": is_enrolled,
        "can_manage": is_admin or is_instructor,              # add materials, grade, ...
        "can_view": is_admin or is_instructor or is_enrolled,  # see course content
    }

    # Make them available in the templates as `course` and `access`
    g.course = course
    g.access = access
    return course, access


def require_view(access):
    if not access["can_view"]:
        abort(403)


def require_manage(access):
    if not access["can_manage"]:
        abort(403)


def require_enrolled_student(access):
    if g.user["role"] != "student" or not access["is_enrolled"]:
        abort(403)


# ---------- File uploads ----------

def save_upload(file):
    """Saves an uploaded file in the uploads folder.

    Returns (file_name, original_name, error). file_name is a random name,
    so users can't overwrite each other's files or choose dangerous names.
    """
    if file is None or file.filename == "":
        return None, None, None

    original_name = file.filename
    extension = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
    if extension not in config.ALLOWED_EXTENSIONS:
        return None, None, "File type ." + extension + " is not allowed."

    file_name = uuid.uuid4().hex + "." + extension
    file.save(os.path.join(config.UPLOAD_FOLDER, file_name))
    return file_name, original_name, None


def delete_upload(file_name):
    """Deletes a file from the uploads folder (if it exists)."""
    if file_name:
        path = os.path.join(config.UPLOAD_FOLDER, file_name)
        if os.path.exists(path):
            os.remove(path)


# ---------- Small helpers ----------

def to_int(value, default=0):
    """Turns form text into a number. Returns `default` if it isn't a number."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def to_float(value):
    """Turns form text into a decimal number, or None if it isn't a number."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
