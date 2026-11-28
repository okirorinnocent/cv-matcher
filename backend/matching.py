"""
Python <-> C bridge. This file calls engine/matcher.so using ctypes.

Flow:  DB rows -> C structs -> matcher.so (scores + sorts) -> Python list of results
"""
import ctypes, re, sys
from ctypes import c_int, c_int32, c_uint64, POINTER
from pathlib import Path
import config

SKILL_WORDS = 4
MAX_SKILLS = SKILL_WORDS * 64          # 256 skills max in the MVP


# ---- C structs: field ORDER and TYPES must match matcher.c --------------------
class CJob(ctypes.Structure):
    _fields_ = [("skills", c_uint64 * SKILL_WORDS), ("id", c_int32),
                ("course_mask", c_int32), ("location", c_int32), ("level", c_int32)]


class CStudent(ctypes.Structure):
    _fields_ = [("skills", c_uint64 * SKILL_WORDS), ("id", c_int32),
                ("course_group", c_int32), ("location", c_int32),
                ("year", c_int32), ("has_experience", c_int32)]


class CResult(ctypes.Structure):
    _fields_ = [("id", c_int32), ("score", c_int32)]


_lib = None


def lib():
    """Load the compiled C library once."""
    global _lib
    if _lib is None:
        name = "matcher.dll" if sys.platform.startswith("win") else "matcher.so"
        path = Path(__file__).resolve().parent.parent / "engine" / name
        if not path.exists():
            raise RuntimeError(f"{path} not found. Compile it first:\n"
                               "  cd engine && gcc -O2 -shared -fPIC -o matcher.so matcher.c")
        _lib = ctypes.CDLL(str(path))
        _lib.match_students.argtypes = [POINTER(CJob), POINTER(CStudent), c_int, POINTER(CResult), c_int]
        _lib.match_students.restype = c_int
        _lib.match_jobs.argtypes = [POINTER(CStudent), POINTER(CJob), c_int, POINTER(CResult), c_int]
        _lib.match_jobs.restype = c_int
    return _lib


# ---- skills -> bits -----------------------------------------------------------
def split_skills(text):
    """'Python, SQL ,git' -> ['git', 'python', 'sql'] (lowercase, unique, sorted)"""
    return sorted({s.strip().lower() for s in re.split(r"[,;\n]", text or "") if s.strip()})


class Vocab:
    """Gives every skill name a bit number (stored in the `skills` table)."""
    def __init__(self, conn):
        self.conn = conn
        self.map = {r["name"]: r["idx"] for r in conn.execute("SELECT name, idx FROM skills")}

    def mask(self, names):
        words = [0] * SKILL_WORDS
        for name in names:
            idx = self.map.get(name)
            if idx is None:                       # new skill: give it the next free bit
                idx = len(self.map)
                if idx >= MAX_SKILLS:
                    continue                      # MVP limit (see V2 notes)
                self.conn.execute("INSERT INTO skills(name, idx) VALUES(?,?)", (name, idx))
                self.map[name] = idx
            words[idx // 64] |= 1 << (idx % 64)
        return (c_uint64 * SKILL_WORDS)(*words)


def to_c_student(row, vocab):
    s = CStudent()
    s.skills = vocab.mask(split_skills(row["skills"]))
    s.id = row["user_id"]
    s.course_group = config.COURSES.get(row["course"], 5)
    s.location = config.LOCATION_ID.get(row["location"], 3)
    s.year = row["year"] or 1
    s.has_experience = row["has_experience"] or 0
    return s


def to_c_job(row, vocab):
    j = CJob()
    j.skills = vocab.mask(split_skills(row["skills"]))
    j.id = row["id"]
    groups = [int(g) for g in (row["course_groups"] or "").split(",") if g.strip().isdigit()]
    j.course_mask = sum(1 << g for g in groups)
    j.location = config.LOCATION_ID.get(row["location"], 3)
    j.level = config.JOB_LEVEL.get(row["type"], 0)
    return j


# ---- public functions used by main.py ----------------------------------------
def matches_for_job(conn, job_id, top_k=50):
    """COMPANY: top students for a job. Returns list of dicts, best first."""
    job = conn.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    rows = conn.execute("SELECT * FROM students").fetchall()
    if not job or not rows:
        return []
    vocab = Vocab(conn)
    c_job = to_c_job(job, vocab)
    arr = (CStudent * len(rows))(*[to_c_student(r, vocab) for r in rows])
    conn.commit()                                   # save any new skills
    out = (CResult * top_k)()
    k = lib().match_students(ctypes.byref(c_job), arr, len(rows), out, top_k)  # <-- C runs here
    by_id = {r["user_id"]: r for r in rows}
    need = set(split_skills(job["skills"]))
    results = []
    for i in range(k):
        r = by_id[out[i].id]
        have = set(split_skills(r["skills"]))
        results.append({"id": r["user_id"], "name": r["name"], "university": r["university"],
                        "course": r["course"], "year": r["year"], "location": r["location"],
                        "skills": sorted(have), "matched": sorted(need & have),
                        "score": out[i].score, "has_cv": bool(r["cv_path"])})
    return results


def scores_for_student(conn, student_row, job_rows):
    """STUDENT: score a list of jobs. Returns {job_id: score}."""
    if not job_rows:
        return {}
    vocab = Vocab(conn)
    c_stu = to_c_student(student_row, vocab)
    arr = (CJob * len(job_rows))(*[to_c_job(j, vocab) for j in job_rows])
    conn.commit()
    out = (CResult * len(job_rows))()
    k = lib().match_jobs(ctypes.byref(c_stu), arr, len(job_rows), out, len(job_rows))  # <-- C
    return {out[i].id: out[i].score for i in range(k)}


def feed_for_student(conn, student_id, top_k=50):
    """Live (paid) jobs sorted by match score for one student."""
    stu = conn.execute("SELECT * FROM students WHERE user_id=?", (student_id,)).fetchone()
    jobs = conn.execute("""SELECT j.*, c.name AS company_name FROM jobs j
                           JOIN companies c ON c.user_id=j.company_id WHERE j.paid=1""").fetchall()
    scores = scores_for_student(conn, stu, jobs)
    feed = [dict(j, score=scores[j["id"]]) for j in jobs]
    feed.sort(key=lambda d: (-d["score"], d["id"]))
    return feed[:top_k]
