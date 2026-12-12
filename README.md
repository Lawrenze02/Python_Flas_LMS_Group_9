# BuyaoLMS – Learning Management System

A web-based Learning Management System built with **Python Flask** and **MySQL**.
Admins manage users and courses, instructors run their classes (materials, assignments,
quizzes, grades, attendance), and students enroll, submit work, take quizzes and track their progress.

**Deployed URL:** _add your link here after deploying (e.g. `https://yourname.pythonanywhere.com`)_

> All names, emails and records in the sample data are **fictional**.

---

## Features

| # | Feature | Who |
|---|---------|-----|
| 1 | Register (student account) | Visitor |
| 2 | Login / logout (new session on login, session cleared on logout) | All |
| 3 | Manage users: add, view, edit, deactivate, delete, reset password | Admin |
| 4 | Manage own profile + change password | All |
| 5 | Roles: admin, instructor, student (protected routes, 403 page) | All |
| 6–8 | Separate dashboards with counts for admin, instructor and student | All |
| 9 | Create / edit / archive / delete courses | Admin, Instructor |
| 10 | Assign an instructor to a course | Admin |
| 11 | View available and enrolled courses | Student |
| 12 | Enroll / drop a course (capacity limit); class list, add/remove students | Student, Admin |
| 13–15 | Upload, view (in browser) and download learning materials | Instructor / Student |
| 16–17 | Create assignments with a due date and point value | Instructor |
| 18 | Submit an assignment (text and/or file, late flag, resubmit until graded) | Student |
| 19 | Check and grade submissions with feedback | Instructor |
| 20 | Create quizzes (multiple choice A–D, publish, time limit, closing date) | Instructor |
| 21 | Take a quiz once, auto-scored, countdown timer | Student |
| 22 | View quiz results and answer review (when released) | Student |
| 23–24 | Gradebook (assignments + quizzes + recorded grades, class average) / view own grades | Instructor / Student |
| 25–26 | Record attendance per class meeting / view own attendance and rate | Instructor / Student |
| 27–28 | Post announcements (general by admin, per course by instructor), pin, search | Admin, Instructor / All |
| 29 | Course discussion: topics, replies, lock, delete | Course members |

**Extra features:** search, filter, sort and pagination (users, courses), dashboard counts,
status tracking (submitted / late / graded, published / draft, present / late / absent / excused).

**Usability:** confirm dialog before every delete, pop-up messages that close by themselves,
"Due in 3 days" / "Overdue" labels, progress bars for grades and attendance, quiz timer with an
"answered X of N" counter, show/hide password, filters that apply right away, and a layout that works on phones.

---

## Tech stack

- Python 3, Flask 3 (blueprints, Jinja2 templates, sessions)
- MySQL / MariaDB through **PyMySQL** (plain SQL with `%s` parameters → safe from SQL injection)
- **bcrypt** for password hashing, **cryptography** (AES-256-GCM) for field encryption
- Bootstrap 5 + Bootstrap Icons (from CDN)

## Project structure

```
lms_buyao/
├── app.py            # creates the app, session settings, error pages
├── config.py         # reads settings from .env
├── db.py             # query_all / query_one / execute helpers
├── security.py       # bcrypt hashing + AES-256-GCM encrypt/decrypt
├── helpers.py        # login_required, role_required, course permissions, uploads
├── schema.sql        # all CREATE TABLE statements
├── seed.py           # creates the database + fictional sample data
├── routes/           # one file per feature (auth, users, courses, quizzes, ...)
├── templates/        # Jinja HTML pages
├── static/css/       # styles
├── static/js/        # small helpers: confirm dialog, pop-up messages, show password
└── uploads/          # uploaded files (not committed)
```

---

## Database tables

| Table | Description | References |
|-------|-------------|------------|
| `users` | Accounts (name, email, bcrypt hash, role, encrypted phone/address) | – |
| `courses` | Course info and status | `instructor_id → users` |
| `enrollments` | Which student is in which course | `course_id → courses`, `student_id → users` |
| `materials` | Learning materials (file and/or link) | `course_id → courses`, `uploaded_by → users` |
| `assignments` | Assignment, due date, points | `course_id → courses` |
| `submissions` | Student work, score, feedback | `assignment_id → assignments`, `student_id → users` |
| `quizzes` | Quiz settings | `course_id → courses` |
| `quiz_questions` | Questions with options A–D | `quiz_id → quizzes` |
| `quiz_attempts` | A student's score on a quiz | `quiz_id → quizzes`, `student_id → users` |
| `quiz_answers` | The option chosen per question | `attempt_id → quiz_attempts`, `question_id → quiz_questions` |
| `grades` | Grades typed in by the instructor | `course_id → courses`, `student_id → users` |
| `attendance_sessions` | One row per class meeting | `course_id → courses` |
| `attendance_records` | Status of each student per meeting | `session_id → attendance_sessions`, `student_id → users` |
| `announcements` | General (course_id NULL) or course announcements | `course_id → courses`, `author_id → users` |
| `discussions` | Discussion topics | `course_id → courses`, `author_id → users` |
| `discussion_replies` | Replies to topics | `discussion_id → discussions`, `author_id → users` |

Pages use `JOIN`s to show related data, for example the course list joins `users` to show the instructor's
name, and the submissions list joins `users` to show each student's name.
Foreign keys use `ON DELETE CASCADE` (deleting a course removes its content) and `ON DELETE SET NULL`
(deleting an instructor leaves the course without an instructor).

---

## Security

### Password hashing (bcrypt)
- Passwords are hashed with **bcrypt, 12 salt rounds** (`security.py → hash_password`).
- Only the hash is stored (`$2b$12$...`). Hashing is **one-way**: a password can never be decrypted.
- At login, `bcrypt.checkpw()` hashes the typed password and compares it with the stored hash.
- Login shows the same message for a wrong email or wrong password.

### Field encryption (AES-256-GCM)
- The **phone number** and **address** are encrypted before saving (`security.py → encrypt`).
- **Key:** 32 bytes from the `ENCRYPTION_KEY` environment variable (never in the code or the database).
- **IV:** 12 random bytes, new for every encryption.
- **Auth tag:** 16 bytes. Decryption fails if the data was changed.
- **Ciphertext:** the encrypted text.
- Stored as `iv:tag:ciphertext` (hex). An admin can see these three parts on a user's detail page.
- Encryption is **two-way**, so authorized users can see the real value (`decrypt`). Hashing is not.

### Sessions and cookies
- Flask session cookie `lms_session`, signed with `SECRET_KEY`.
- `HttpOnly` (JavaScript can't read it), `SameSite=Lax`, `Secure` when `FLASK_ENV=production` (HTTPS only).
- **Login:** `session.clear()` and then a new session, which prevents session fixation. Sessions expire after 2 hours.
- **Logout:** `session.clear()` (POST only).
- Deactivated or deleted users are logged out on their next request.

### Access control
- `@login_required` redirects to the login page. `@role_required(...)` shows a **403 Access denied** page.
- Inside a course, `load_course()` checks whether the user is the admin, the course instructor or an enrolled student.
- Students can only download their own submissions. Instructors can only manage their own courses.

### Other
- Every SQL query uses parameters (`%s`), not string building with user input.
- Uploads: 5 MB limit, allowed file types only, saved under random names.
- Every delete button asks for confirmation first.
- Secrets live in `.env`, which is listed in `.gitignore`. `.env.example` shows the needed keys without real values.

---

## Setup (local)

**Requirements:** Python 3.10+, MySQL or MariaDB (XAMPP works).

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS / Linux

# 2. Install packages
pip install -r requirements.txt

# 3. Create your .env file
copy .env.example .env        # Windows  (cp on macOS / Linux)
```

Generate two random keys and put them in `.env` as `SECRET_KEY` and `ENCRYPTION_KEY`:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Set your MySQL login in `.env` (XAMPP default: user `root`, empty password).
Use `127.0.0.1` rather than `localhost` as `MYSQL_HOST`. On Windows, `localhost` can add about 2 seconds to every request.

```bash
# 4. Create the database, tables and sample data (resets all data!)
python seed.py

# 5. Run the app
python app.py
```

Open **http://127.0.0.1:5000**

## Test accounts

All accounts use the password **`Password123!`**

| Role | Email | Notes |
|------|-------|-------|
| Admin | `admin@lms.test` | Full access |
| Instructor | `msantos@lms.test` | Teaches IT 312 and IT 221 |
| Instructor | `dcruz@lms.test` | Teaches CS 101 |
| Student | `juan@lms.test` | IT 312, IT 221 |
| Student | `ana@lms.test` | IT 312, IT 221 |
| Student | `carlo@lms.test` | IT 312, CS 101 |
| Student | `bea@lms.test` | IT 312, CS 101 |
| Student | `miguel@lms.test` | IT 312, CS 101 |
| Student | `sofia@lms.test` | IT 221, CS 101 |

---

## Deployment (PythonAnywhere)

1. Create a free account at [pythonanywhere.com](https://www.pythonanywhere.com) and upload the project (or `git clone` it in a Bash console).
2. **Databases** tab: set a MySQL password and create a database (it will be called `yourname$lms`).
3. In a Bash console:
   ```bash
   cd lms_buyao
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   cp .env.example .env && nano .env
   ```
   Fill in `.env`:
   ```
   FLASK_ENV=production
   SECRET_KEY=<new random key>
   ENCRYPTION_KEY=<new random key>
   MYSQL_HOST=yourname.mysql.pythonanywhere-services.com
   MYSQL_USER=yourname
   MYSQL_PASSWORD=<your database password>
   MYSQL_DATABASE=yourname$lms
   ```
   Then run `python seed.py`.
4. **Web** tab: add a new web app → *Manual configuration* → Python 3.x. Set the virtualenv path to
   `/home/yourname/lms_buyao/.venv`. In the WSGI file, keep only:
   ```python
   import sys
   sys.path.insert(0, "/home/yourname/lms_buyao")
   from app import app as application
   ```
5. Turn on **Force HTTPS**, then click **Reload**. Your site is live at `https://yourname.pythonanywhere.com`.
   Copy that link to the top of this README.
