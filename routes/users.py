"""Manage users (admin only): list, search, add, edit, delete."""
import math
import re

import pymysql
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from db import execute, query_all, query_one
from helpers import delete_upload, role_required, to_int
from routes.auth import EMAIL_PATTERN
from security import decrypt, encrypt, hash_password

bp = Blueprint("users", __name__, url_prefix="/users")

ROLES = ["admin", "instructor", "student"]
PAGE_SIZE = 10


@bp.route("/")
@role_required("admin")
def index():
    # Read the search form
    q = request.args.get("q", "").strip()
    role = request.args.get("role", "")
    status = request.args.get("status", "")
    sort = request.args.get("sort", "newest")
    page = max(to_int(request.args.get("page"), 1), 1)

    # Build the WHERE part step by step
    conditions = []
    params = []
    if q:
        conditions.append("(name LIKE %s OR email LIKE %s OR id_number LIKE %s)")
        params += ["%" + q + "%", "%" + q + "%", "%" + q + "%"]
    if role in ROLES:
        conditions.append("role = %s")
        params.append(role)
    if status == "active":
        conditions.append("active = TRUE")
    if status == "inactive":
        conditions.append("active = FALSE")

    where = ""
    if conditions:
        where = "WHERE " + " AND ".join(conditions)

    # Sort order (only these fixed values can go into the SQL)
    order_by = {
        "newest": "created_at DESC, id DESC",
        "oldest": "created_at ASC, id ASC",
        "name": "name ASC",
        "email": "email ASC",
    }.get(sort, "created_at DESC, id DESC")

    total = query_one("SELECT COUNT(*) AS n FROM users " + where, params)["n"]
    users = query_all(
        "SELECT * FROM users " + where + " ORDER BY " + order_by + " LIMIT %s OFFSET %s",
        params + [PAGE_SIZE, (page - 1) * PAGE_SIZE],
    )

    return render_template(
        "users/index.html",
        users=users,
        total=total,
        page=page,
        pages=max(math.ceil(total / PAGE_SIZE), 1),
        filters={"q": q, "role": role, "status": status, "sort": sort},
    )


def check_user_form(form, is_new):
    """Returns a list of error messages for the add/edit user form."""
    errors = []
    if not form.get("name", "").strip():
        errors.append("Name is required.")
    if not re.match(EMAIL_PATTERN, form.get("email", "").strip()):
        errors.append("Please enter a valid email address.")
    if form.get("role") not in ROLES:
        errors.append("Please choose a role.")

    password = form.get("password", "")
    if is_new and len(password) < 8:
        errors.append("Password must be at least 8 characters.")
    if not is_new and password and len(password) < 8:
        errors.append("New password must be at least 8 characters.")
    return errors


@bp.route("/new", methods=["GET", "POST"])
@role_required("admin")
def create():
    form = {"role": "student"}
    errors = []

    if request.method == "POST":
        form = request.form
        errors = check_user_form(form, is_new=True)
        if not errors:
            try:
                user_id = execute(
                    """INSERT INTO users (name, email, role, id_number, bio, password_hash, phone_encrypted, address_encrypted)
                       VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                    (
                        form["name"].strip(), form["email"].strip().lower(), form["role"],
                        form.get("id_number", "").strip(), form.get("bio", "").strip(),
                        hash_password(form["password"]),
                        encrypt(form.get("phone", "").strip()),
                        encrypt(form.get("address", "").strip()),
                    ),
                )
            except pymysql.IntegrityError:
                errors.append("That email is already in use.")
            else:
                flash("User " + form["name"] + " was created.", "success")
                return redirect(url_for("users.show", user_id=user_id))

    return render_template("users/form.html", form=form, errors=errors, is_edit=False)


def get_user_or_404(user_id):
    user = query_one("SELECT * FROM users WHERE id = %s", (user_id,))
    if user is None:
        abort(404)
    return user


@bp.route("/<int:user_id>")
@role_required("admin")
def show(user_id):
    user = get_user_or_404(user_id)

    teaching = query_all("SELECT * FROM courses WHERE instructor_id = %s ORDER BY code", (user_id,))
    enrolled = query_all(
        """SELECT c.*, u.name AS instructor_name
           FROM enrollments e
           JOIN courses c ON c.id = e.course_id
           LEFT JOIN users u ON u.id = c.instructor_id
           WHERE e.student_id = %s ORDER BY c.code""",
        (user_id,),
    )

    # Split the stored phone value so the page can show the IV, tag and ciphertext
    phone_parts = None
    if user["phone_encrypted"]:
        iv, tag, ciphertext = user["phone_encrypted"].split(":")
        phone_parts = {"iv": iv, "tag": tag, "ciphertext": ciphertext}

    return render_template(
        "users/show.html",
        profile=user,
        phone=decrypt(user["phone_encrypted"]),
        address=decrypt(user["address_encrypted"]),
        phone_parts=phone_parts,
        teaching=teaching,
        enrolled=enrolled,
    )


@bp.route("/<int:user_id>/edit", methods=["GET", "POST"])
@role_required("admin")
def edit(user_id):
    user = get_user_or_404(user_id)
    errors = []

    if request.method == "POST":
        form = request.form
        active = form.get("active") == "on"  # checkbox
        errors = check_user_form(form, is_new=False)

        # An admin must not lock themselves out
        if user["id"] == g.user["id"] and form.get("role") != "admin":
            errors.append("You cannot remove your own admin role.")
        if user["id"] == g.user["id"] and not active:
            errors.append("You cannot deactivate your own account.")

        if not errors:
            try:
                execute(
                    """UPDATE users
                       SET name = %s, email = %s, role = %s, id_number = %s, bio = %s,
                           phone_encrypted = %s, address_encrypted = %s, active = %s
                       WHERE id = %s""",
                    (
                        form["name"].strip(), form["email"].strip().lower(), form["role"],
                        form.get("id_number", "").strip(), form.get("bio", "").strip(),
                        encrypt(form.get("phone", "").strip()),
                        encrypt(form.get("address", "").strip()),
                        active, user_id,
                    ),
                )
            except pymysql.IntegrityError:
                errors.append("That email is already in use.")
            else:
                # Admin can reset the password
                if form.get("password"):
                    execute("UPDATE users SET password_hash = %s WHERE id = %s", (hash_password(form["password"]), user_id))

                # Someone who is no longer an instructor is removed from their courses
                if user["role"] == "instructor" and form["role"] != "instructor":
                    execute("UPDATE courses SET instructor_id = NULL WHERE instructor_id = %s", (user_id,))

                flash("User updated.", "success")
                return redirect(url_for("users.show", user_id=user_id))
    else:
        form = {
            "name": user["name"],
            "email": user["email"],
            "role": user["role"],
            "id_number": user["id_number"],
            "bio": user["bio"],
            "phone": decrypt(user["phone_encrypted"]),
            "address": decrypt(user["address_encrypted"]),
            "active": user["active"],
        }

    return render_template("users/form.html", form=form, errors=errors, is_edit=True, user_id=user_id)


@bp.route("/<int:user_id>/delete", methods=["POST"])
@role_required("admin")
def delete(user_id):
    user = get_user_or_404(user_id)
    if user["id"] == g.user["id"]:
        flash("You cannot delete your own account.", "danger")
        return redirect(url_for("users.index"))

    # Delete the files they submitted from the uploads folder
    for submission in query_all("SELECT file_name FROM submissions WHERE student_id = %s", (user_id,)):
        delete_upload(submission["file_name"])

    # ON DELETE CASCADE in schema.sql also removes their enrollments,
    # submissions, quiz attempts, grades, attendance, posts and replies.
    execute("DELETE FROM users WHERE id = %s", (user_id,))
    flash("User " + user["name"] + " was deleted.", "success")
    return redirect(url_for("users.index"))
