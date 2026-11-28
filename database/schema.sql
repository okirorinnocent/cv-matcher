-- SQLite schema. To move to PostgreSQL later: AUTOINCREMENT -> SERIAL, TEXT dates -> TIMESTAMP.
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('STUDENT','COMPANY')),
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS students(
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  name TEXT NOT NULL, university TEXT, course TEXT, year INTEGER,
  skills TEXT DEFAULT '',            -- comma separated, lowercase
  location TEXT, has_experience INTEGER DEFAULT 0,
  cv_path TEXT, cv_text TEXT, cv_fixed TEXT,
  cv_score INTEGER, cv_score_after INTEGER,
  cv_tips TEXT, cv_changes TEXT);    -- tips/changes stored as JSON text
CREATE TABLE IF NOT EXISTS companies(
  user_id INTEGER PRIMARY KEY REFERENCES users(id),
  name TEXT NOT NULL, industry TEXT, location TEXT, contact TEXT);
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  company_id INTEGER NOT NULL REFERENCES companies(user_id),
  title TEXT NOT NULL, description TEXT, skills TEXT DEFAULT '',
  salary TEXT, location TEXT, type TEXT,
  course_groups TEXT DEFAULT '',     -- e.g. "1,3"
  paid INTEGER DEFAULT 0,            -- 0 = draft (hidden), 1 = live
  views INTEGER DEFAULT 0,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS applications(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL REFERENCES jobs(id),
  student_id INTEGER NOT NULL REFERENCES students(user_id),
  created_at TEXT DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(job_id, student_id));
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER NOT NULL REFERENCES jobs(id),
  amount INTEGER, method TEXT,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS skills(          -- skill name -> bit number used by the C engine
  name TEXT PRIMARY KEY, idx INTEGER UNIQUE NOT NULL);
