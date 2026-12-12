"""Register, login and logout."""
import re
from datetime import datetime

import pymysql
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from db import execute, query_one
from security import check_password, hash_password

bp = Blueprint("auth", __name__)

EMAIL_PATTERN = r"^[^\s@]+@[^\s@]+\.[^\s@]+$"


def log_in(user):
    """Starts a fresh session for this user.

    session.clear() throws away the old session first, so an attacker
    can't plant a session before login (session fixation).
    """
    session.clear()
    session["user_id"] = user["id"]
    session.permanent = True  # use the 2-hour lifetime from app.py


@bp.route("/")
def home():
    if g.user:
        return redirect(url_for("dashboard.index"))
    return redirect(url_for("auth.login"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("dashboard.index"))

    email = ""
    errors = []

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = query_one("SELECT * FROM users WHERE email = %s", (email,))

        # Same message for a wrong email or a wrong password,
        # so nobody can find out which emails have accounts.
        if user is None or not check_password(password, user["password_hash"]):
            errors.append("Invalid email or password.")
        elif not user["active"]:
            errors.append("This account has been deactivated. Please contact the administrator.")
        else:
            log_in(user)
            execute("UPDATE users SET last_login = %s WHERE id = %s", (datetime.now(), user["id"]))
            flash("Welcome back, " + user["name"] + "!", "success")

            # Go back to the page the user wanted (only pages on this site)
            next_page = request.args.get("next", "")
            if next_page.startswith("/") and not next_page.startswith("//"):
                return redirect(next_page)
            return redirect(url_for("dashboard.index"))

    return render_template("auth/login.html", email=email, errors=errors)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("dashboard.index"))

    form = {}
    errors = []

    if request.method == "POST":
        form = request.form
        name = form.get("name", "").strip()
        email = form.get("email", "").strip().lower()
        id_number = form.get("id_number", "").strip()
        password = form.get("password", "")
        confirm = form.get("confirm_password", "")

        # Check the form
        if not name:
            errors.append("Name is required.")
        if not re.match(EMAIL_PATTERN, email):
            errors.append("Please enter a valid email address.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters.")
        if password != confirm:
            errors.append("Passwords do not match.")

        if not errors:
            try:
                # Self-registration always creates a student account
                user_id = execute(
                    "INSERT INTO users (name, email, id_number, password_hash, role) VALUES (%s, %s, %s, %s, 'student')",
                    (name, email, id_number, hash_password(password)),
                )
            except pymysql.IntegrityError:
                errors.append("That email is already registered.")
            else:
                log_in({"id": user_id})
                flash("Your account has been created. Welcome to the LMS!", "success")
                return redirect(url_for("dashboard.index"))

    return render_template("auth/register.html", form=form, errors=errors)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()  # removes the user id from the session
    flash("You have been logged out.", "success")
    return redirect(url_for("auth.login"))
