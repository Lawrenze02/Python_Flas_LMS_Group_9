"""Creates the database and fills it with FICTIONAL sample data.

Run with:   python seed.py
WARNING: this deletes all existing LMS data and starts fresh.

All test accounts use the password:  Password123!
"""
import os
import uuid
from datetime import date, datetime, timedelta

import pymysql

import config
from security import encrypt, hash_password

PASSWORD = "Password123!"


# ---------- 1. Create the database and the tables ----------

print("Connecting to MySQL...")
connection = pymysql.connect(
    host=config.MYSQL_HOST,
    port=config.MYSQL_PORT,
    user=config.MYSQL_USER,
    password=config.MYSQL_PASSWORD,
    autocommit=True,
)
cursor = connection.cursor()

cursor.execute("CREATE DATABASE IF NOT EXISTS `" + config.MYSQL_DATABASE + "` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
cursor.execute("USE `" + config.MYSQL_DATABASE + "`")

print("Creating tables from schema.sql...")
with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as file:
    schema = file.read()
for statement in schema.split(";"):
    if statement.strip():
        cursor.execute(statement)


def insert(sql, params=()):
    """Runs an INSERT and returns the new id."""
    cursor.execute(sql, params)
    return cursor.lastrowid


now = datetime.now()
today = date.today()


# ---------- 2. Users ----------

print("Adding users (hashing passwords with bcrypt takes a few seconds)...")
password_hash = hash_password(PASSWORD)  # same test password for everyone


def add_user(name, email, role, id_number, phone, address, bio=""):
    return insert(
        """INSERT INTO users (name, email, password_hash, role, id_number, bio, phone_encrypted, address_encrypted)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (name, email, password_hash, role, id_number, bio, encrypt(phone), encrypt(address)),
    )


admin = add_user("Admin User", "admin@lms.test", "admin", "ADM-0001", "0917-000-0001", "Registrar's Office, Main Building", "System administrator.")
santos = add_user("Maria Santos", "msantos@lms.test", "instructor", "FAC-1001", "0917-111-2001", "12 Acacia St., Sample City", "Teaches web development and databases.")
cruz = add_user("Daniel Cruz", "dcruz@lms.test", "instructor", "FAC-1002", "0917-111-2002", "45 Narra Ave., Sample City", "Teaches programming fundamentals.")

students = {}
student_list = [
    ("juan", "Juan Dela Rosa", "2023-0001"),
    ("ana", "Ana Reyes", "2023-0002"),
    ("carlo", "Carlo Mendoza", "2023-0003"),
    ("bea", "Bea Villanueva", "2023-0004"),
    ("miguel", "Miguel Torres", "2023-0005"),
    ("sofia", "Sofia Garcia", "2023-0006"),
]
for number, (key, name, id_number) in enumerate(student_list, start=1):
    students[key] = add_user(name, key + "@lms.test", "student", id_number,
                             "0918-222-30" + str(number).zfill(2), str(number) + " Sample Village, Sample City")


# ---------- 3. Courses ----------

print("Adding courses...")


def add_course(code, title, description, schedule, units, capacity, instructor_id, status="active"):
    return insert(
        """INSERT INTO courses (code, title, description, schedule, units, capacity, instructor_id, status)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (code, title, description, schedule, units, capacity, instructor_id, status),
    )


it312 = add_course("IT 312", "Web Application Development",
                   "Build web applications with Python, Flask and MySQL. Covers routing, templates, sessions, security and deployment.",
                   "MWF 9:00-10:30 AM", 3, 40, santos)
it221 = add_course("IT 221", "Database Management Systems",
                   "Relational database design, normalization and SQL queries using MySQL.",
                   "TTh 1:00-2:30 PM", 3, 35, santos)
cs101 = add_course("CS 101", "Introduction to Programming",
                   "Programming fundamentals using Python: variables, conditions, loops, functions and lists.",
                   "MWF 1:00-2:30 PM", 3, 45, cruz)
it405 = add_course("IT 405", "Capstone Project 1",
                   "Planning and proposal of the capstone project.",
                   "Sat 8:00-11:00 AM", 3, 30, None)  # no instructor yet
ge100 = add_course("GE 100", "Understanding the Self",
                   "General education course (archived sample).",
                   "TTh 9:00-10:30 AM", 3, 50, cruz, "archived")


# ---------- 4. Enrollments ----------

print("Enrolling students...")
enrolled = {
    it312: ["juan", "ana", "carlo", "bea", "miguel"],
    it221: ["juan", "ana", "sofia"],
    cs101: ["carlo", "bea", "miguel", "sofia"],
}
for course_id, keys in enrolled.items():
    for key in keys:
        insert("INSERT INTO enrollments (course_id, student_id) VALUES (%s, %s)", (course_id, students[key]))


# ---------- 5. Materials (one real file in the uploads folder) ----------

print("Adding materials...")
os.makedirs(config.UPLOAD_FOLDER, exist_ok=True)

# Remove old uploaded files (the database was just reset)
for old_file in os.listdir(config.UPLOAD_FOLDER):
    if old_file != ".gitkeep":
        os.remove(os.path.join(config.UPLOAD_FOLDER, old_file))

sample_file = uuid.uuid4().hex + ".txt"
with open(os.path.join(config.UPLOAD_FOLDER, sample_file), "w", encoding="utf-8") as file:
    file.write("IT 312 - Course Syllabus (sample)\n\n"
               "Week 1-2: Python and Flask basics\n"
               "Week 3-4: Templates and forms\n"
               "Week 5-6: MySQL and CRUD\n"
               "Week 7-8: Sessions, login and roles\n"
               "Week 9-10: Security (bcrypt, AES-GCM, cookies)\n"
               "Week 11-12: Deployment and final project\n")

insert("""INSERT INTO materials (course_id, title, description, type, file_name, original_name, uploaded_by)
          VALUES (%s, %s, %s, 'reading', %s, 'IT312-Syllabus.txt', %s)""",
       (it312, "Course syllabus", "Topics and schedule for the semester.", sample_file, santos))
insert("""INSERT INTO materials (course_id, title, description, type, link, uploaded_by)
          VALUES (%s, %s, %s, 'lesson', %s, %s)""",
       (it312, "Lesson 1: Flask quickstart", "Read the official quickstart before our next meeting.",
        "https://flask.palletsprojects.com/en/stable/quickstart/", santos))
insert("""INSERT INTO materials (course_id, title, description, type, link, uploaded_by)
          VALUES (%s, %s, %s, 'video', %s, %s)""",
       (it221, "Normalization explained", "Video lesson about 1NF, 2NF and 3NF.", "https://example.com/normalization-video", santos))
insert("""INSERT INTO materials (course_id, title, description, type, link, uploaded_by)
          VALUES (%s, %s, %s, 'lesson', %s, %s)""",
       (cs101, "Python basics", "Variables, input and output.", "https://docs.python.org/3/tutorial/introduction.html", cruz))


# ---------- 6. Assignments and submissions ----------

print("Adding assignments and submissions...")


def add_assignment(course_id, title, instructions, due_date, points=100):
    return insert(
        "INSERT INTO assignments (course_id, title, instructions, due_date, points) VALUES (%s, %s, %s, %s, %s)",
        (course_id, title, instructions, due_date, points),
    )


a1 = add_assignment(it312, "Activity 1: Personal web page",
                    "Create a Flask app with a home page and an about page. Submit a ZIP of your project or a link to your repository.",
                    now - timedelta(days=10), 50)
a2 = add_assignment(it312, "Activity 2: CRUD with MySQL",
                    "Build a small app that can create, list, edit and delete records in a MySQL table.",
                    now + timedelta(days=7), 100)
a3 = add_assignment(it221, "ER Diagram",
                    "Draw the ER diagram of a library system. Include at least 5 entities.",
                    now + timedelta(days=4), 100)
a4 = add_assignment(cs101, "Exercise: Loops",
                    "Write a program that prints the multiplication table from 1 to 10.",
                    now - timedelta(days=3), 20)


def add_submission(assignment_id, student_key, text, days_ago, is_late=False, score=None, feedback=""):
    graded_at = now if score is not None else None
    insert(
        """INSERT INTO submissions (assignment_id, student_id, answer_text, submitted_at, is_late, score, feedback, graded_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (assignment_id, students[student_key], text, now - timedelta(days=days_ago), is_late, score, feedback, graded_at),
    )


add_submission(a1, "juan", "My repository: https://example.com/juan/personal-page", 12, score=46, feedback="Great work! Clean layout.")
add_submission(a1, "ana", "Repository: https://example.com/ana/flask-page", 11, score=50, feedback="Perfect.")
add_submission(a1, "carlo", "Here is my project link: https://example.com/carlo/site", 8, is_late=True)
add_submission(a2, "ana", "Work in progress: https://example.com/ana/crud", 1)
add_submission(a4, "bea", "for i in range(1, 11):\n    print(i, 'x 1 to 10')", 4, score=18, feedback="Good. Format the output as a table next time.")
add_submission(a4, "sofia", "for i in range(1, 11):\n    for j in range(1, 11):\n        print(i * j, end=' ')\n    print()", 4)


# ---------- 7. Quizzes ----------

print("Adding quizzes...")


def add_quiz(course_id, title, description, time_limit, published, released, due_date=None):
    return insert(
        """INSERT INTO quizzes (course_id, title, description, time_limit, due_date, published, results_released)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (course_id, title, description, time_limit, due_date, published, released),
    )


def add_question(quiz_id, question, a, b, c, d, correct, points=1):
    return insert(
        """INSERT INTO quiz_questions (quiz_id, question, option_a, option_b, option_c, option_d, correct_option, points)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (quiz_id, question, a, b, c, d, correct, points),
    )


# Quiz 1: published, results released, two students already took it
q1 = add_quiz(it312, "Quiz 1: HTTP and Flask basics", "Choose the best answer.", 10, True, True)
q1_questions = [
    add_question(q1, "Which HTTP method is normally used to submit a form that changes data?", "GET", "POST", "HEAD", "OPTIONS", "B"),
    add_question(q1, "What does @app.route('/') do in Flask?", "Creates a database", "Connects a URL to a function", "Starts the server", None, "B"),
    add_question(q1, "Which folder holds Jinja templates by default?", "static", "views", "templates", "pages", "C"),
    add_question(q1, "Status code 404 means:", "Server error", "Not found", "Forbidden", "OK", "B"),
]


def add_attempt(quiz_id, student_key, question_ids, answers, correct_answers):
    score = 0
    for answer, correct in zip(answers, correct_answers):
        if answer == correct:
            score += 1
    attempt_id = insert(
        "INSERT INTO quiz_attempts (quiz_id, student_id, score, total_points, submitted_at) VALUES (%s, %s, %s, %s, %s)",
        (quiz_id, students[student_key], score, len(question_ids), now - timedelta(days=2)),
    )
    for question_id, answer in zip(question_ids, answers):
        insert("INSERT INTO quiz_answers (attempt_id, question_id, chosen) VALUES (%s, %s, %s)", (attempt_id, question_id, answer))


add_attempt(q1, "juan", q1_questions, ["B", "B", "C", "B"], ["B", "B", "C", "B"])
add_attempt(q1, "ana", q1_questions, ["B", "A", "C", "B"], ["B", "B", "C", "B"])

# Quiz 2: published and open, nobody has taken it yet
q2 = add_quiz(it312, "Quiz 2: Sessions and security", "Answer all questions. One attempt only.", 15, True, False, now + timedelta(days=5))
add_question(q2, "Which tool should be used to store passwords?", "AES encryption", "bcrypt hashing", "Base64", "Plain text", "B", 2)
add_question(q2, "What should happen to the session when a user logs out?", "Nothing", "It is cleared", "It is copied", None, "B")
add_question(q2, "Which cookie flag stops JavaScript from reading the cookie?", "Secure", "SameSite", "HttpOnly", "Path", "C")

# Quiz 3: draft (not published yet)
q3 = add_quiz(cs101, "Quiz: Python data types", "Draft quiz.", 0, False, False)
add_question(q3, "What is the type of 3.14 in Python?", "int", "float", "str", "bool", "B")


# ---------- 8. Grades typed in by instructors ----------

print("Adding grades...")
grade_rows = [
    (it312, "juan", "Recitation week 1-4", "recitation", 18, 20),
    (it312, "ana", "Recitation week 1-4", "recitation", 20, 20),
    (it312, "carlo", "Recitation week 1-4", "recitation", 14, 20),
    (it312, "bea", "Recitation week 1-4", "recitation", 16, 20),
    (it221, "juan", "Prelim exam", "exam", 82, 100),
    (it221, "sofia", "Prelim exam", "exam", 91, 100),
    (cs101, "miguel", "Prelim exam", "exam", 68, 100),
]
for course_id, key, item, category, score, max_score in grade_rows:
    insert("INSERT INTO grades (course_id, student_id, item, category, score, max_score) VALUES (%s, %s, %s, %s, %s, %s)",
           (course_id, students[key], item, category, score, max_score))


# ---------- 9. Attendance ----------

print("Adding attendance...")
it312_meetings = [
    (today - timedelta(days=14), "Introduction to Flask", {"carlo": "late"}),
    (today - timedelta(days=12), "Routes and templates", {"miguel": "absent"}),
    (today - timedelta(days=7), "Forms and validation", {"bea": "excused", "carlo": "absent"}),
]
for class_date, topic, exceptions in it312_meetings:
    session_id = insert("INSERT INTO attendance_sessions (course_id, class_date, topic) VALUES (%s, %s, %s)", (it312, class_date, topic))
    for key in enrolled[it312]:
        status = exceptions.get(key, "present")  # everyone else was present
        insert("INSERT INTO attendance_records (session_id, student_id, status) VALUES (%s, %s, %s)", (session_id, students[key], status))


# ---------- 10. Announcements ----------

print("Adding announcements...")
insert("INSERT INTO announcements (course_id, author_id, title, body, pinned) VALUES (NULL, %s, %s, %s, TRUE)",
       (admin, "Welcome to the new semester!",
        "Welcome everyone! Please complete your profile and check your enrolled courses. Classes start on Monday."))
insert("INSERT INTO announcements (course_id, author_id, title, body) VALUES (NULL, %s, %s, %s)",
       (admin, "System maintenance", "The LMS will be unavailable on Saturday from 10 PM to 12 MN for maintenance."))
insert("INSERT INTO announcements (course_id, author_id, title, body, pinned) VALUES (%s, %s, %s, %s, TRUE)",
       (it312, santos, "Activity 2 is posted", "Activity 2 (CRUD with MySQL) is now posted. Read the instructions carefully."))
insert("INSERT INTO announcements (course_id, author_id, title, body) VALUES (%s, %s, %s, %s)",
       (cs101, cruz, "No class on Friday", "There is no class this Friday. Use the time to finish the loops exercise."))


# ---------- 11. Discussions ----------

print("Adding discussions...")
topic1 = insert("INSERT INTO discussions (course_id, author_id, title, body) VALUES (%s, %s, %s, %s)",
                (it312, students["juan"], "Error when running flask", "I get 'ModuleNotFoundError: No module named flask'. What should I do?"))
insert("INSERT INTO discussion_replies (discussion_id, author_id, body) VALUES (%s, %s, %s)",
       (topic1, students["ana"], "Activate your virtual environment first, then run pip install -r requirements.txt."))
insert("INSERT INTO discussion_replies (discussion_id, author_id, body) VALUES (%s, %s, %s)",
       (topic1, santos, "Ana is right. Remember to activate the venv every time you open a new terminal."))
insert("INSERT INTO discussions (course_id, author_id, title, body) VALUES (%s, %s, %s, %s)",
       (it312, santos, "Project ideas", "Share your final project idea here so classmates can give feedback."))
insert("INSERT INTO discussions (course_id, author_id, title, body) VALUES (%s, %s, %s, %s)",
       (cs101, students["sofia"], "for vs while", "When should we use a while loop instead of a for loop?"))


connection.close()
print()
print("Done! Test accounts (password: " + PASSWORD + "):")
print("  admin@lms.test     - admin")
print("  msantos@lms.test   - instructor (IT 312, IT 221)")
print("  dcruz@lms.test     - instructor (CS 101)")
print("  juan@lms.test, ana@lms.test, carlo@lms.test,")
print("  bea@lms.test, miguel@lms.test, sofia@lms.test - students")
