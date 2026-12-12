-- LMS database tables.
-- FOREIGN KEY ... ON DELETE CASCADE means: when the parent row is deleted,
-- its child rows are deleted too (e.g. deleting a course deletes its assignments).

DROP TABLE IF EXISTS discussion_replies, discussions, announcements,
    attendance_records, attendance_sessions, grades,
    quiz_answers, quiz_attempts, quiz_questions, quizzes,
    submissions, assignments, materials, enrollments, courses, users;

CREATE TABLE users (
    id                INT AUTO_INCREMENT PRIMARY KEY,
    name              VARCHAR(100) NOT NULL,
    email             VARCHAR(150) NOT NULL UNIQUE,
    password_hash     VARCHAR(100) NOT NULL,              -- bcrypt hash, never the real password
    role              ENUM('admin', 'instructor', 'student') NOT NULL DEFAULT 'student',
    id_number         VARCHAR(30),
    bio               TEXT,
    phone_encrypted   TEXT,                               -- AES-256-GCM: "iv:tag:ciphertext"
    address_encrypted TEXT,                               -- AES-256-GCM: "iv:tag:ciphertext"
    active            BOOLEAN NOT NULL DEFAULT TRUE,
    last_login        DATETIME,
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE courses (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    code          VARCHAR(20) NOT NULL UNIQUE,
    title         VARCHAR(150) NOT NULL,
    description   TEXT,
    schedule      VARCHAR(100),
    units         INT NOT NULL DEFAULT 3,
    capacity      INT NOT NULL DEFAULT 40,
    status        ENUM('active', 'archived') NOT NULL DEFAULT 'active',
    instructor_id INT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (instructor_id) REFERENCES users(id) ON DELETE SET NULL
);

-- Which students are in which course (many-to-many)
CREATE TABLE enrollments (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    course_id   INT NOT NULL,
    student_id  INT NOT NULL,
    enrolled_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (course_id, student_id),
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE materials (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    course_id     INT NOT NULL,
    title         VARCHAR(150) NOT NULL,
    description   TEXT,
    type          ENUM('lesson', 'reading', 'slides', 'video', 'other') NOT NULL DEFAULT 'lesson',
    link          VARCHAR(500),
    file_name     VARCHAR(100),                           -- name of the file in the uploads folder
    original_name VARCHAR(255),                           -- name the user uploaded
    uploaded_by   INT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
    FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE assignments (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    course_id    INT NOT NULL,
    title        VARCHAR(150) NOT NULL,
    instructions TEXT NOT NULL,
    due_date     DATETIME NOT NULL,
    points       INT NOT NULL DEFAULT 100,
    allow_late   BOOLEAN NOT NULL DEFAULT TRUE,
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
);

CREATE TABLE submissions (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    assignment_id INT NOT NULL,
    student_id    INT NOT NULL,
    answer_text   TEXT,
    file_name     VARCHAR(100),
    original_name VARCHAR(255),
    submitted_at  DATETIME NOT NULL,
    is_late       BOOLEAN NOT NULL DEFAULT FALSE,
    score         DECIMAL(6, 2) NULL,                     -- NULL = not graded yet
    feedback      TEXT,
    graded_at     DATETIME NULL,
    UNIQUE (assignment_id, student_id),
    FOREIGN KEY (assignment_id) REFERENCES assignments(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE quizzes (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    course_id        INT NOT NULL,
    title            VARCHAR(150) NOT NULL,
    description      TEXT,
    time_limit       INT NOT NULL DEFAULT 0,              -- minutes, 0 = no limit
    due_date         DATETIME NULL,                       -- quiz closes after this
    published        BOOLEAN NOT NULL DEFAULT FALSE,      -- students can take it
    results_released BOOLEAN NOT NULL DEFAULT FALSE,      -- students can see scores
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
);

-- Multiple choice questions with up to 4 options (A-D)
CREATE TABLE quiz_questions (
    id             INT AUTO_INCREMENT PRIMARY KEY,
    quiz_id        INT NOT NULL,
    question       TEXT NOT NULL,
    option_a       VARCHAR(300) NOT NULL,
    option_b       VARCHAR(300) NOT NULL,
    option_c       VARCHAR(300),
    option_d       VARCHAR(300),
    correct_option CHAR(1) NOT NULL,                      -- 'A', 'B', 'C' or 'D'
    points         INT NOT NULL DEFAULT 1,
    FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE CASCADE
);

CREATE TABLE quiz_attempts (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    quiz_id      INT NOT NULL,
    student_id   INT NOT NULL,
    score        INT NOT NULL,
    total_points INT NOT NULL,
    submitted_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (quiz_id, student_id),                         -- one attempt per student
    FOREIGN KEY (quiz_id) REFERENCES quizzes(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
);

-- The option a student chose for each question
CREATE TABLE quiz_answers (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    attempt_id  INT NOT NULL,
    question_id INT NOT NULL,
    chosen      CHAR(1) NULL,                             -- NULL = no answer
    FOREIGN KEY (attempt_id) REFERENCES quiz_attempts(id) ON DELETE CASCADE,
    FOREIGN KEY (question_id) REFERENCES quiz_questions(id) ON DELETE CASCADE
);

-- Grades the instructor types in (exams, recitation, projects...)
CREATE TABLE grades (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    course_id  INT NOT NULL,
    student_id INT NOT NULL,
    item       VARCHAR(100) NOT NULL,
    category   ENUM('exam', 'quiz', 'project', 'recitation', 'other') NOT NULL DEFAULT 'other',
    score      DECIMAL(6, 2) NOT NULL,
    max_score  DECIMAL(6, 2) NOT NULL DEFAULT 100,
    remarks    VARCHAR(300),
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
);

-- One row per class meeting
CREATE TABLE attendance_sessions (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    course_id  INT NOT NULL,
    class_date DATE NOT NULL,
    topic      VARCHAR(150),
    UNIQUE (course_id, class_date),                       -- one record per course per day
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE
);

-- One row per student per class meeting
CREATE TABLE attendance_records (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    session_id INT NOT NULL,
    student_id INT NOT NULL,
    status     ENUM('present', 'late', 'absent', 'excused') NOT NULL,
    UNIQUE (session_id, student_id),
    FOREIGN KEY (session_id) REFERENCES attendance_sessions(id) ON DELETE CASCADE,
    FOREIGN KEY (student_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE announcements (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    course_id  INT NULL,                                  -- NULL = for everyone (admin only)
    author_id  INT NOT NULL,
    title      VARCHAR(150) NOT NULL,
    body       TEXT NOT NULL,
    pinned     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE discussions (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    course_id  INT NOT NULL,
    author_id  INT NOT NULL,
    title      VARCHAR(150) NOT NULL,
    body       TEXT NOT NULL,
    locked     BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (course_id) REFERENCES courses(id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE discussion_replies (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    discussion_id INT NOT NULL,
    author_id     INT NOT NULL,
    body          TEXT NOT NULL,
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (discussion_id) REFERENCES discussions(id) ON DELETE CASCADE,
    FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE
);
