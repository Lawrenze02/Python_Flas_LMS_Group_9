"""My profile: view and edit my own information, change my password."""
import re

import pymysql
from flask import Blueprint, flash, g, redirect, render_template, request, url_for

from db import execute, query_all
from helpers import login_required
from routes.auth import EMAIL_PATTERN
from security import check_password, decrypt, encrypt, hash_password

bp = Blueprint("profile", __name__, url_prefix="/profile")


@bp.route("/")
@login_required
def show():
    user = g.user
    if user["role"] == "instructor":
        courses = query_all("SELECT * FROM courses WHERE instructor_id = %s ORDER BY code", (user["id"],))
    elif user["role"] == "student":
        courses = query_all(
            """SELECT c.* FROM courses c JOIN enrollments e ON e.course_id = c.id
               WHERE e.student_id = %s ORDER BY c.code""",
            (user["id"],),
        )
    else:
        courses = []

    return render_template(
        "profile/show.html",
        profile=user,
        phone=decrypt(user["phone_encrypted"]),
        address=decrypt(user["address_encrypted"]),
        courses=courses,
    )


@bp.route("/edit", methods=["GET", "POST"])
@login_required
def edit():
    user = g.user
    errors = []

    if request.method == "POST":
        form = request.form
        name = form.get("name", "").strip()
        email = form.get("email", "").strip().lower()

        if not name:
            errors.append("Name is required.")
        if not re.match(EMAIL_PATTERN, email):
            errors.append("Please enter a valid email address.")

        if not errors:
            try:
                execute(
                    """UPDATE users
                       SET name = %s, email = %s, id_number = %s, bio = %s,
                           phone_encrypted = %s, address_encrypted = %s
                       WHERE id = %s""",
                    (
                        name, email, form.get("id_number", "").strip(), form.get("bio", "").strip(),
                        encrypt(form.get("phone", "").strip()),     # AES-256-GCM
                        encrypt(form.get("address", "").strip()),   # AES-256-GCM
                        user["id"],
                    ),
                )
            except pymysql.IntegrityError:
                errors.append("That email is already used by another account.")
            else:
                flash("Profile updated.", "success")
                return redirect(url_for("profile.show"))
    else:
        form = {
            "name": user["name"],
            "email": user["email"],
            "id_number": user["id_number"],
            "bio": user["bio"],
            "phone": decrypt(user["phone_encrypted"]),
            "address": decrypt(user["address_encrypted"]),
        }

    return render_template("profile/edit.html", form=form, errors=errors)


@bp.route("/password", methods=["POST"])
@login_required
def change_password():
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")

    if not check_password(current, g.user["password_hash"]):
        flash("Your current password is incorrect.", "danger")
    elif len(new) < 8:
        flash("New password must be at least 8 characters.", "danger")
    elif new != confirm:
        flash("New passwords do not match.", "danger")
    else:
        execute("UPDATE users SET password_hash = %s WHERE id = %s", (hash_password(new), g.user["id"]))
        flash("Password changed successfully.", "success")

    return redirect(url_for("profile.edit"))
