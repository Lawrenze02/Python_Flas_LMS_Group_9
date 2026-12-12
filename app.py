"""Main file: creates the Flask app, sets up sessions and registers all the routes.

Run locally with:   python app.py
"""
from datetime import datetime, timedelta

from flask import Flask, g, render_template, session

import config
from db import close_connection, query_one
from security import get_key

from routes.auth import bp as auth_bp
from routes.dashboard import bp as dashboard_bp
from routes.profile import bp as profile_bp
from routes.users import bp as users_bp
from routes.courses import bp as courses_bp
from routes.materials import bp as materials_bp
from routes.assignments import bp as assignments_bp
from routes.quizzes import bp as quizzes_bp
from routes.grades import bp as grades_bp
from routes.attendance import bp as attendance_bp
from routes.announcements import bp as announcements_bp
from routes.discussions import bp as discussions_bp

# Stop right away if a secret is missing
if not config.SECRET_KEY:
    raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and fill it in.")
get_key()  # raises an error if ENCRYPTION_KEY is missing or wrong

app = Flask(__name__)

# ----- Session settings -----
# Flask signs the session cookie with SECRET_KEY so users can't change it.
app.config["SECRET_KEY"] = config.SECRET_KEY
app.config["SESSION_COOKIE_NAME"] = "lms_session"
app.config["SESSION_COOKIE_HTTPONLY"] = True                  # JavaScript can't read the cookie
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"                 # not sent with forms from other sites
app.config["SESSION_COOKIE_SECURE"] = config.IS_PRODUCTION    # HTTPS only when deployed
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=2) # log out after 2 hours
app.config["MAX_CONTENT_LENGTH"] = config.MAX_FILE_SIZE       # biggest upload allowed

# ----- Routes -----
app.register_blueprint(auth_bp)
app.register_blueprint(dashboard_bp)
app.register_blueprint(profile_bp)
app.register_blueprint(users_bp)
app.register_blueprint(courses_bp)
app.register_blueprint(materials_bp)
app.register_blueprint(assignments_bp)
app.register_blueprint(quizzes_bp)
app.register_blueprint(grades_bp)
app.register_blueprint(attendance_bp)
app.register_blueprint(announcements_bp)
app.register_blueprint(discussions_bp)

# Close the MySQL connection after every request
app.teardown_appcontext(close_connection)


@app.before_request
def load_logged_in_user():
    """Runs before every request: puts the logged-in user in g.user (or None)."""
    g.user = None
    g.course = None
    g.access = None
    user_id = session.get("user_id")
    if user_id:
        user = query_one("SELECT * FROM users WHERE id = %s", (user_id,))
        if user and user["active"]:
            g.user = user
        else:
            session.clear()  # user was deleted or deactivated


@app.context_processor
def template_values():
    """Values every template can use."""
    return {
        "current_user": g.user,
        "course": g.course,
        "access": g.access,
        "now": datetime.now(),
        "app_name": "BuyaoLMS",
        "show_demo_accounts": not config.IS_PRODUCTION,  # demo login buttons, never in production
    }


# ----- Date formatting for templates: {{ some_date | date }} -----
@app.template_filter("date")
def format_date(value):
    if not value:
        return "—"
    return value.strftime("%b %d, %Y")


@app.template_filter("datetime")
def format_datetime(value):
    if not value:
        return "—"
    return value.strftime("%b %d, %Y %I:%M %p")


@app.template_filter("input_datetime")
def format_input_datetime(value):
    """Format for <input type="datetime-local">"""
    if not value:
        return ""
    if isinstance(value, str):
        return value
    return value.strftime("%Y-%m-%dT%H:%M")


@app.template_filter("number")
def format_number(value):
    """Shows 85.00 as 85 and 85.50 as 85.5"""
    if value is None:
        return ""
    return f"{float(value):g}"


# ----- Error pages -----
@app.errorhandler(403)
def forbidden(error):
    return render_template("error.html", code=403, title="Access denied",
                           message="You do not have permission to open this page."), 403


@app.errorhandler(404)
def not_found(error):
    return render_template("error.html", code=404, title="Page not found",
                           message="The page you are looking for does not exist."), 404


@app.errorhandler(413)
def file_too_large(error):
    return render_template("error.html", code=413, title="File too large",
                           message="Uploaded files can be at most 5 MB."), 413


if __name__ == "__main__":
    app.run(debug=not config.IS_PRODUCTION, port=5000)
