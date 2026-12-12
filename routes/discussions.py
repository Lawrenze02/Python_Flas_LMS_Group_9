"""Course discussion: topics and replies."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from db import execute, query_all, query_one
from helpers import load_course, login_required, require_manage, require_view

bp = Blueprint("discussions", __name__, url_prefix="/courses/<int:course_id>/discussions")


def get_topic_or_404(course_id, topic_id):
    topic = query_one(
        """SELECT d.*, u.name AS author_name, u.role AS author_role
           FROM discussions d JOIN users u ON u.id = d.author_id
           WHERE d.id = %s AND d.course_id = %s""",
        (topic_id, course_id),
    )
    if topic is None:
        abort(404)
    return topic


@bp.route("/")
@login_required
def index(course_id):
    course, access = load_course(course_id)
    require_view(access)
    q = request.args.get("q", "").strip()

    topics = query_all(
        """SELECT d.*, u.name AS author_name, u.role AS author_role,
                  (SELECT COUNT(*) FROM discussion_replies r WHERE r.discussion_id = d.id) AS reply_count
           FROM discussions d JOIN users u ON u.id = d.author_id
           WHERE d.course_id = %s AND (d.title LIKE %s OR d.body LIKE %s)
           ORDER BY d.created_at DESC""",
        (course_id, "%" + q + "%", "%" + q + "%"),
    )
    return render_template("discussions/index.html", tab="discussions", topics=topics, q=q)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create(course_id):
    course, access = load_course(course_id)
    require_view(access)
    form = {}
    errors = []

    if request.method == "POST":
        form = request.form
        title = form.get("title", "").strip()
        body = form.get("body", "").strip()
        if not title:
            errors.append("Title is required.")
        if not body:
            errors.append("Message is required.")

        if not errors:
            topic_id = execute(
                "INSERT INTO discussions (course_id, author_id, title, body) VALUES (%s, %s, %s, %s)",
                (course_id, g.user["id"], title, body),
            )
            flash("Topic posted.", "success")
            return redirect(url_for("discussions.show", course_id=course_id, topic_id=topic_id))

    return render_template("discussions/new.html", tab="discussions", form=form, errors=errors)


@bp.route("/<int:topic_id>")
@login_required
def show(course_id, topic_id):
    course, access = load_course(course_id)
    require_view(access)
    topic = get_topic_or_404(course_id, topic_id)
    replies = query_all(
        """SELECT r.*, u.name AS author_name, u.role AS author_role
           FROM discussion_replies r JOIN users u ON u.id = r.author_id
           WHERE r.discussion_id = %s ORDER BY r.created_at, r.id""",
        (topic_id,),
    )
    return render_template("discussions/show.html", tab="discussions", topic=topic, replies=replies)


@bp.route("/<int:topic_id>/reply", methods=["POST"])
@login_required
def reply(course_id, topic_id):
    course, access = load_course(course_id)
    require_view(access)
    topic = get_topic_or_404(course_id, topic_id)
    body = request.form.get("body", "").strip()

    if topic["locked"] and not access["can_manage"]:
        flash("This topic is locked.", "warning")
    elif not body:
        flash("Reply cannot be empty.", "danger")
    else:
        execute("INSERT INTO discussion_replies (discussion_id, author_id, body) VALUES (%s, %s, %s)",
                (topic_id, g.user["id"], body))
        flash("Reply posted.", "success")

    return redirect(url_for("discussions.show", course_id=course_id, topic_id=topic_id) + "#replies")


@bp.route("/<int:topic_id>/lock", methods=["POST"])
@login_required
def toggle_lock(course_id, topic_id):
    course, access = load_course(course_id)
    require_manage(access)
    topic = get_topic_or_404(course_id, topic_id)
    execute("UPDATE discussions SET locked = NOT locked WHERE id = %s", (topic_id,))
    flash("Topic unlocked." if topic["locked"] else "Topic locked.", "success")
    return redirect(url_for("discussions.show", course_id=course_id, topic_id=topic_id))


@bp.route("/<int:topic_id>/delete", methods=["POST"])
@login_required
def delete(course_id, topic_id):
    course, access = load_course(course_id)
    require_view(access)
    topic = get_topic_or_404(course_id, topic_id)

    # The instructor/admin can delete any topic; students only their own
    if not access["can_manage"] and topic["author_id"] != g.user["id"]:
        abort(403)

    execute("DELETE FROM discussions WHERE id = %s", (topic_id,))
    flash("Topic deleted.", "success")
    return redirect(url_for("discussions.index", course_id=course_id))


@bp.route("/<int:topic_id>/replies/<int:reply_id>/delete", methods=["POST"])
@login_required
def delete_reply(course_id, topic_id, reply_id):
    course, access = load_course(course_id)
    require_view(access)
    get_topic_or_404(course_id, topic_id)
    reply_row = query_one("SELECT * FROM discussion_replies WHERE id = %s AND discussion_id = %s", (reply_id, topic_id))
    if reply_row is None:
        abort(404)
    if not access["can_manage"] and reply_row["author_id"] != g.user["id"]:
        abort(403)

    execute("DELETE FROM discussion_replies WHERE id = %s", (reply_id,))
    flash("Reply deleted.", "success")
    return redirect(url_for("discussions.show", course_id=course_id, topic_id=topic_id) + "#replies")
