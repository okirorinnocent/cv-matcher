"""
Run:  python test_all.py      (from the backend folder, after compiling the C file)
Tests the C engine (vs a Python re-implementation), speed with 10,000 students,
the CV parser / fixer / scorer, and the demo data. Uses a temporary database.
"""
import ctypes, os, random, tempfile, time
from pathlib import Path
import config, db, matching, cv_tools, seed

db.DB_PATH = Path(tempfile.mkdtemp()) / "test.db"     # never touch the real database
seed.seed()
conn = db.connect()
ok = lambda msg: print("  PASS", msg)

# ---- 1. C engine == Python formula (every job x every student) ------------------
def py_score(job, stu):
    need, have = set(matching.split_skills(job["skills"])), set(matching.split_skills(stu["skills"]))
    skill = 40.0 * len(need & have) / len(need) if need else 0.0
    groups = {int(g) for g in job["course_groups"].split(",") if g}
    course = 30 if config.COURSES.get(stu["course"], 5) in groups else 0
    jl = config.LOCATION_ID[job["location"]]
    loc = 15 if jl == 0 else (20 if jl == config.LOCATION_ID.get(stu["location"], 3) else 0)
    if config.JOB_LEVEL[job["type"]] == 0:
        exp = 10 if stu["year"] <= 3 else 7
    else:
        exp = 3 + (4 if stu["year"] >= 3 else 0) + (3 if stu["has_experience"] else 0)
    return int(skill + course + loc + exp + 0.5)

print("1. C engine vs Python reference")
jobs = conn.execute("SELECT * FROM jobs").fetchall()
studs = conn.execute("SELECT * FROM students").fetchall()
for j in jobs:
    res = {m["id"]: m["score"] for m in matching.matches_for_job(conn, j["id"], 50)}
    assert len(res) == len(studs)
    for s in studs:
        assert res[s["user_id"]] == py_score(j, s), (j["title"], s["name"])
ok(f"{len(jobs)} jobs x {len(studs)} students: C scores identical to Python formula")

print("2. Sorting + ranges")
m = matching.matches_for_job(conn, 1, 50)
assert [x["score"] for x in m] == sorted((x["score"] for x in m), reverse=True)
assert all(0 <= x["score"] <= 100 for x in m)
ok("scores 0-100, sorted high -> low")
assert m[0]["name"] == "Ruth Namatovu", m[0]
ok(f"IT Support Intern best match = {m[0]['name']} ({m[0]['score']}), skills {m[0]['matched']}")
py = matching.matches_for_job(conn, 2, 3)
assert {py[0]["name"], py[1]["name"]} == {"Daniel Ssemwogerere", "Alice Nabirye"} and py[0]["score"] == py[1]["score"] == 100 and len(py) == 3
assert py[0]["name"] == "Daniel Ssemwogerere"   # tie -> lower id first
ok(f"Junior Python Dev top 3 = {[x['name'] for x in py]}")
assert matching.matches_for_job(conn, 3, 1)[0]["name"] == "Sarah Nakato"
assert matching.matches_for_job(conn, 4, 1)[0]["name"] == "Peter Okello"
ok("Marketing -> Sarah, Accounting -> Peter")

print("3. Student job feed (only PAID jobs shown)")
brian = conn.execute("SELECT user_id FROM students WHERE name='Brian Mugisha'").fetchone()[0]
feed = matching.feed_for_student(conn, brian)
assert len(feed) == 4 and "Data Entry Clerk" not in [f["title"] for f in feed]
assert feed[0]["title"] == "Junior Python Developer" or feed[0]["title"] == "IT Support Intern"
ok("Brian's feed: " + ", ".join(f"{f['title']} {f['score']}" for f in feed))
conn.execute("UPDATE jobs SET paid=1 WHERE id=5"); conn.commit()
assert len(matching.feed_for_student(conn, brian)) == 5
ok("after 'payment', Data Entry appears in the feed")

print("4. Speed: 1 job vs 10,000 students")
vocab = matching.Vocab(conn)
job_c = matching.to_c_job(jobs[1], vocab)
N = 10_000
arr = (matching.CStudent * N)()
for i in range(N):
    arr[i].id, arr[i].course_group, arr[i].location = i + 1, random.randint(1, 5), random.randint(1, 3)
    arr[i].year, arr[i].has_experience = random.randint(1, 5), random.randint(0, 1)
    arr[i].skills = (ctypes.c_uint64 * 4)(*[random.getrandbits(64) & random.getrandbits(64) for _ in range(4)])
out = (matching.CResult * 50)()
t = time.perf_counter()
k = matching.lib().match_students(ctypes.byref(job_c), arr, N, out, 50)
ms = (time.perf_counter() - t) * 1000
scores = [out[i].score for i in range(k)]
assert k == 50 and scores == sorted(scores, reverse=True)
ok(f"scored + sorted {N:,} students in {ms:.1f} ms, returned top {k} (best {scores[0]}, 50th {scores[-1]})")

print("5. CV parser, fixer, scorer")
sample = Path(__file__).resolve().parent.parent / "database" / "sample_cv_messy.docx"
res = cv_tools.process_cv(str(sample), {"name": "Brian Mugisha", "course": "Computer Science",
                                         "university": "MUST", "year": 2, "skills": ["python", "sql"]})
p = res["parsed"]
assert p["name"] and p["email"] and "python" in p["skills"]
ok(f"parsed name={p['name']!r} email={p['email']} skills={p['skills']}")
assert res["score_after"] > res["score_before"]
ok(f"CV score {res['score_before']} -> {res['score_after']} after fixing; tips: {len(res['tips'])}")
assert "Managed" in res["fixed"] and "SKILLS" in res["fixed"] and "recieve" not in res["fixed"].lower()
ok("fixer: stronger verbs, spelling fixed, Skills section added")
for c in res["changes"][:6]: print("     -", c)
print("\nALL TESTS PASSED")
