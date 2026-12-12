"""Quizzes: create a quiz, add questions, take it, view results."""
from datetime import datetime

import pymysql
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from db import execute, query_all, query_one
from helpers import load_course, login_required, require_enrolled_student, require_manage, require_view, to_int

bp = Blueprint("quizzes", __name__, url_prefix="/courses/<int:course_id>/quizzes")

LETTERS = ["A", "B", "C", "D"]


def get_quiz_or_404(course_id, quiz_id):
    quiz = query_one("SELECT * FROM quizzes WHERE id = %s AND course_id = %s", (quiz_id, course_id))
    if quiz is None:
        abort(404)
    return quiz


def get_questions(quiz_id):
    return query_all("SELECT * FROM quiz_questions WHERE quiz_id = %s ORDER BY id", (quiz_id,))


def question_options(question):
    """The filled-in options of a question as a list of (letter, text), e.g. [("A", "Yes"), ("B", "No")]"""
    options = []
    for letter in LETTERS:
        text = question["option_" + letter.lower()]
        if text:
            options.append((letter, text))
    return options


def is_open(quiz):
    """Students can take a quiz when it is published and not past its closing date."""
    if not quiz["published"]:
        return False
    if quiz["due_date"] and quiz["due_date"] < datetime.now():
        return False
    return True


def check_quiz_form(form):
    """Reads and checks the quiz settings form. Returns (values, errors)."""
    values = {
        "title": form.get("title", "").strip(),
        "description": form.get("description", "").strip(),
        "time_limit": to_int(form.get("time_limit"), 0),
        "due_date": None,
        "published": form.get("published") == "on",
        "results_released": form.get("results_released") == "on",
    }
    errors = []
    if not values["title"]:
        errors.append("Title is required.")
    if not 0 <= values["time_limit"] <= 600:
        errors.append("Time limit must be between 0 and 600 minutes.")
    if form.get("due_date"):
        try:
            values["due_date"] = datetime.strptime(form["due_date"], "%Y-%m-%dT%H:%M")
        except ValueError:
            errors.append("Invalid closing date.")
    return values, errors


@bp.route("/")
@login_required
def index(course_id):
    course, access = load_course(course_id)
    require_view(access)

    if access["can_manage"]:
        quizzes = query_all(
            """SELECT q.*,
                      (SELECT COUNT(*) FROM quiz_questions qq WHERE qq.quiz_id = q.id) AS question_count,
                      (SELECT COUNT(*) FROM quiz_attempts t WHERE t.quiz_id = q.id) AS attempt_count,
                      (SELECT ROUND(AVG(t.score / t.total_points * 100)) FROM quiz_attempts t WHERE t.quiz_id = q.id) AS average
               FROM quizzes q WHERE q.course_id = %s ORDER BY q.created_at DESC""",
            (course_id,),
        )
    else:
        # Students only see published quizzes, plus their own attempt
        quizzes = query_all(
            """SELECT q.*,
                      (SELECT COUNT(*) FROM quiz_questions qq WHERE qq.quiz_id = q.id) AS question_count,
                      t.score, t.total_points, t.id AS attempt_id
               FROM quizzes q
               LEFT JOIN quiz_attempts t ON t.quiz_id = q.id AND t.student_id = %s
               WHERE q.course_id = %s AND q.published = TRUE
               ORDER BY q.created_at DESC""",
            (g.user["id"], course_id),
        )

    for quiz in quizzes:
        quiz["is_open"] = is_open(quiz)

    return render_template("quizzes/index.html", tab="quizzes", quizzes=quizzes)


@bp.route("/new", methods=["GET", "POST"])
@login_required
def create(course_id):
    course, access = load_course(course_id)
    require_manage(access)
    form = {"time_limit": 0}
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_quiz_form(form)
        if not errors:
            quiz_id = execute(
                """INSERT INTO quizzes (course_id, title, description, time_limit, due_date, published, results_released)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (course_id, values["title"], values["description"], values["time_limit"],
                 values["due_date"], values["published"], values["results_released"]),
            )
            flash("Quiz created. Now add some questions.", "success")
            return redirect(url_for("quizzes.show", course_id=course_id, quiz_id=quiz_id))

    return render_template("quizzes/form.html", tab="quizzes", form=form, errors=errors, quiz=None)


@bp.route("/<int:quiz_id>")
@login_required
def show(course_id, quiz_id):
    course, access = load_course(course_id)
    require_view(access)
    quiz = get_quiz_or_404(course_id, quiz_id)
    quiz["is_open"] = is_open(quiz)

    questions = get_questions(quiz_id)
    for question in questions:
        question["options"] = question_options(question)
    total_points = sum(q["points"] for q in questions)

    # ----- Instructor: questions + everyone's results -----
    if access["can_manage"]:
        attempts = query_all(
            """SELECT t.*, u.name AS student_name FROM quiz_attempts t
               JOIN users u ON u.id = t.student_id
               WHERE t.quiz_id = %s ORDER BY t.score DESC""",
            (quiz_id,),
        )
        return render_template("quizzes/show_instructor.html", tab="quizzes", quiz=quiz,
                               questions=questions, total_points=total_points, attempts=attempts)

    # ----- Student -----
    if not quiz["published"]:
        abort(404)

    attempt = query_one("SELECT * FROM quiz_attempts WHERE quiz_id = %s AND student_id = %s", (quiz_id, g.user["id"]))

    # My chosen answer for each question, e.g. {12: "B", 13: "A"}
    my_answers = {}
    if attempt:
        for row in query_all("SELECT question_id, chosen FROM quiz_answers WHERE attempt_id = %s", (attempt["id"],)):
            my_answers[row["question_id"]] = row["chosen"]

    return render_template("quizzes/show_student.html", tab="quizzes", quiz=quiz, questions=questions,
                           total_points=total_points, attempt=attempt, my_answers=my_answers)


@bp.route("/<int:quiz_id>/edit", methods=["GET", "POST"])
@login_required
def edit(course_id, quiz_id):
    course, access = load_course(course_id)
    require_manage(access)
    quiz = get_quiz_or_404(course_id, quiz_id)
    errors = []

    if request.method == "POST":
        form = request.form
        values, errors = check_quiz_form(form)
        if not errors:
            execute(
                """UPDATE quizzes SET title = %s, description = %s, time_limit = %s, due_date = %s,
                          published = %s, results_released = %s
                   WHERE id = %s""",
                (values["title"], values["description"], values["time_limit"], values["due_date"],
                 values["published"], values["results_released"], quiz_id),
            )
            flash("Quiz updated.", "success")
            return redirect(url_for("quizzes.show", course_id=course_id, quiz_id=quiz_id))
    else:
        form = quiz

    return render_template("quizzes/form.html", tab="quizzes", form=form, errors=errors, quiz=quiz)


@bp.route("/<int:quiz_id>/toggle/<field>", methods=["POST"])
@login_required
def toggle(course_id, quiz_id, field):
    """Switches "published" or "results_released" on/off."""
    course, access = load_course(course_id)
    require_manage(access)
    quiz = get_quiz_or_404(course_id, quiz_id)

    if field == "published":
        if not quiz["published"] and not get_questions(quiz_id):
            flash("Add at least one question before publishing.", "danger")
        else:
            execute("UPDATE quizzes SET published = NOT published WHERE id = %s", (quiz_id,))
            flash("Quiz hidden from students." if quiz["published"] else "Quiz published to students.", "success")
    elif field == "results_released":
        execute("UPDATE quizzes SET results_released = NOT results_released WHERE id = %s", (quiz_id,))
        flash("Results hidden from students." if quiz["results_released"] else "Results released to students.", "success")

    return redirect(url_for("quizzes.show", course_id=course_id, quiz_id=quiz_id))


@bp.route("/<int:quiz_id>/delete", methods=["POST"])
@login_required
def delete(course_id, quiz_id):
    course, access = load_course(course_id)
    require_manage(access)
    get_quiz_or_404(course_id, quiz_id)
    execute("DELETE FROM quizzes WHERE id = %s", (quiz_id,))  # questions and attempts are deleted by CASCADE
    flash("Quiz deleted.", "success")
    return redirect(url_for("quizzes.index", course_id=course_id))


# ---------- Questions ----------

@bp.route("/<int:quiz_id>/questions", methods=["POST"])
@login_required
def add_question(course_id, quiz_id):
    course, access = load_course(course_id)
    require_manage(access)
    get_quiz_or_404(course_id, quiz_id)
    back = url_for("quizzes.show", course_id=course_id, quiz_id=quiz_id)

    form = request.form
    question = form.get("question", "").strip()
    options = {letter: form.get("option_" + letter.lower(), "").strip() for letter in LETTERS}
    correct = form.get("correct_option", "")
    points = to_int(form.get("points"), 1)

    # Check the question
    error = None
    if not question:
        error = "Question text is required."
    elif not options["A"] or not options["B"]:
        error = "Options A and B are required."
    elif correct not in LETTERS or not options[correct]:
        error = "The correct answer must be one of the options you filled in."
    elif not 1 <= points <= 100:
        error = "Points must be between 1 and 100."

    if error:
        flash(error, "danger")
        return redirect(back)

    execute(
        """INSERT INTO quiz_questions (quiz_id, question, option_a, option_b, option_c, option_d, correct_option, points)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (quiz_id, question, options["A"], options["B"], options["C"] or None, options["D"] or None, correct, points),
    )
    flash("Question added.", "success")
    return redirect(back + "#add-question")


@bp.route("/<int:quiz_id>/questions/<int:question_id>/delete", methods=["POST"])
@login_required
def delete_question(course_id, quiz_id, question_id):
    course, access = load_course(course_id)
    require_manage(access)
    get_quiz_or_404(course_id, quiz_id)
    execute("DELETE FROM quiz_questions WHERE id = %s AND quiz_id = %s", (question_id, quiz_id))
    flash("Question deleted.", "success")
    return redirect(url_for("quizzes.show", course_id=course_id, quiz_id=quiz_id))


# ---------- Taking a quiz (students) ----------

def check_can_take(course_id, quiz_id):
    """Returns (quiz, error message). The student may take the quiz only once, while it is open."""
    quiz = get_quiz_or_404(course_id, quiz_id)
    if not quiz["published"]:
        abort(404)
    already_taken = query_one("SELECT id FROM quiz_attempts WHERE quiz_id = %s AND student_id = %s", (quiz_id, g.user["id"]))
    if already_taken:
        return quiz, "You have already taken this quiz."
    if not is_open(quiz):
        return quiz, "This quiz is closed."
    return quiz, None


@bp.route("/<int:quiz_id>/take", methods=["GET", "POST"])
@login_required
def take(course_id, quiz_id):
    course, access = load_course(course_id)
    require_enrolled_student(access)
    quiz, error = check_can_take(course_id, quiz_id)
    if error:
        flash(error, "info")
        return redirect(url_for("quizzes.show", course_id=course_id, quiz_id=quiz_id))

    questions = get_questions(quiz_id)
    for question in questions:
        question["options"] = question_options(question)

    if request.method == "GET":
        return render_template("quizzes/take.html", tab="quizzes", quiz=quiz, questions=questions)

    # ----- POST: score the answers -----
    score = 0
    total = 0
    answers = []
    for question in questions:
        chosen = request.form.get("answer_" + str(question["id"]))  # "A", "B", ... or None
        if chosen not in LETTERS:
            chosen = None
        answers.append((question["id"], chosen))

        total += question["points"]
        if chosen == question["correct_option"]:
            score += question["points"]

    try:
        attempt_id = execute(
            "INSERT INTO quiz_attempts (quiz_id, student_id, score, total_points) VALUES (%s, %s, %s, %s)",
            (quiz_id, g.user["id"], score, total),
        )
    except pymysql.IntegrityError:
        flash("You have already taken this quiz.", "info")
        return redirect(url_for("quizzes.show", course_id=course_id, quiz_id=quiz_id))

    for question_id, chosen in answers:
        execute("INSERT INTO quiz_answers (attempt_id, question_id, chosen) VALUES (%s, %s, %s)", (attempt_id, question_id, chosen))

    if quiz["results_released"]:
        flash("Quiz submitted. You scored " + str(score) + "/" + str(total) + ".", "success")
    else:
        flash("Quiz submitted. Your score will be visible once results are released.", "success")
    return redirect(url_for("quizzes.show", course_id=course_id, quiz_id=quiz_id))
