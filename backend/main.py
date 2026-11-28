"""
CVBridge UG - FastAPI app.   Run:  uvicorn main:app --reload     (from the backend folder)
Python handles web pages, login, CV parsing. The C engine (via matching.py) does the matching.
"""
import json, os, sqlite3, uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from typing import List

import config, cv_tools, db, matching

BASE = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE / "frontend" / "templates"))
app = FastAPI(title="CVBridge UG")
# Cookie sessions. CHANGE the secret key before going live (set SECRET_KEY env var).
app.add_middleware(SessionMiddleware, secret_key=os.environ.get("SECRET_KEY", "dev-secret-change-me"))
db.init_db()


# ---------------- helpers ----------------
def get_conn():
    conn = db.connect()
    try:
        yield conn
    finally:
        conn.close()


def current_user(request, conn):
    """Returns {'id','role','name'} for the logged-in user, or None."""
    uid = request.session.get("uid")
    if not uid:
        return None
    u = conn.execute("SELECT id, role FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        return None
    table = "students" if u["role"] == "STUDENT" else "companies"
    r = conn.execute(f"SELECT name FROM {table} WHERE user_id=?", (uid,)).fetchone()
    return {"id": u["id"], "role": u["role"], "name": r["name"] if r else ""}


def page(request, name, user, **ctx):
    ctx.update(user=user, cfg=config, msg=request.query_params.get("msg"))
    return templates.TemplateResponse(request, name, ctx)


def go(url):
    return RedirectResponse(url, status_code=303)       # 303 = "now GET this page"


def landing_for(user):
    return "/student" if user["role"] == "STUDENT" else "/company"


# ---------------- public pages ----------------
@app.get("/", response_class=HTMLResponse)
def landing(request: Request, conn=Depends(get_conn)):
    return page(request, "landing.html", current_user(request, conn))


@app.get("/login", response_class=HTMLResponse)
def login_form(request: Request, conn=Depends(get_conn)):
    return page(request, "login.html", None)


@app.post("/login")
def login(request: Request, conn=Depends(get_conn), email: str = Form(...), password: str = Form(...)):
    u = conn.execute("SELECT * FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
    if not u or not db.verify_password(password, u["password_hash"]):
        return page(request, "login.html", None, error="Wrong email or password")
    request.session["uid"] = u["id"]
    return go("/student" if u["role"] == "STUDENT" else "/company")


@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return go("/")


# ---------------- sign up ----------------
@app.get("/signup/student", response_class=HTMLResponse)
def signup_student_form(request: Request):
    return page(request, "signup_student.html", None)


@app.post("/signup/student")
def signup_student(request: Request, conn=Depends(get_conn), name: str = Form(...), email: str = Form(...),
                   password: str = Form(...), university: str = Form(...), course: str = Form(...),
                   year: int = Form(...), skills: str = Form(""), location: str = Form(...)):
    try:
        uid = conn.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'STUDENT')",
                           (email.strip().lower(), db.hash_password(password))).lastrowid
    except sqlite3.IntegrityError:
        return page(request, "signup_student.html", None, error="That email is already registered")
    conn.execute("""INSERT INTO students(user_id,name,university,course,year,skills,location)
                    VALUES(?,?,?,?,?,?,?)""",
                 (uid, name.strip(), university, course, year, ", ".join(matching.split_skills(skills)), location))
    conn.commit()
    request.session["uid"] = uid
    return go("/student?msg=Welcome! Upload your CV to get started.")


@app.get("/signup/company", response_class=HTMLResponse)
def signup_company_form(request: Request):
    return page(request, "signup_company.html", None)


@app.post("/signup/company")
def signup_company(request: Request, conn=Depends(get_conn), name: str = Form(...), industry: str = Form(...),
                   location: str = Form(...), contact: str = Form(...), email: str = Form(...),
                   password: str = Form(...)):
    try:
        uid = conn.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'COMPANY')",
                           (email.strip().lower(), db.hash_password(password))).lastrowid
    except sqlite3.IntegrityError:
        return page(request, "signup_company.html", None, error="That email is already registered")
    conn.execute("INSERT INTO companies(user_id,name,industry,location,contact) VALUES(?,?,?,?,?)",
                 (uid, name.strip(), industry, location, contact))
    conn.commit()
    request.session["uid"] = uid
    return go("/company?msg=Welcome! Post your first job.")


# ---------------- student side ----------------
@app.get("/student", response_class=HTMLResponse)
def student_dashboard(request: Request, conn=Depends(get_conn)):
    user = current_user(request, conn)
    if not user or user["role"] != "STUDENT":
        return go("/login")
    s = conn.execute("SELECT * FROM students WHERE user_id=?", (user["id"],)).fetchone()
    return page(request, "student_dashboard.html", user, s=s,
                tips=json.loads(s["cv_tips"] or "[]"), changes=json.loads(s["cv_changes"] or "[]"),
                matches=matching.feed_for_student(conn, user["id"], top_k=5))


@app.post("/student/cv")
def upload_cv(request: Request, conn=Depends(get_conn), file: UploadFile = File(...)):
    user = current_user(request, conn)
    if not user or user["role"] != "STUDENT":
        return go("/login")
    ext = Path(file.filename or "").suffix.lower()
    data = file.file.read()
    if ext not in (".pdf", ".docx") or len(data) > 2 * 1024 * 1024:
        return go("/student?msg=Please upload a PDF or DOCX under 2 MB")
    path = db.UPLOAD_DIR / f"{uuid.uuid4().hex}{ext}"
    path.write_bytes(data)

    s = conn.execute("SELECT * FROM students WHERE user_id=?", (user["id"],)).fetchone()
    profile = {"name": s["name"], "course": s["course"], "university": s["university"],
               "year": s["year"], "skills": matching.split_skills(s["skills"])}
    try:
        r = cv_tools.process_cv(str(path), profile)          # parse -> fix -> score
    except Exception:
        path.unlink(missing_ok=True)
        return go("/student?msg=Could not read that file. Try another PDF/DOCX (not a scan or photo).")

    merged = ", ".join(sorted(set(profile["skills"]) | set(r["parsed"]["skills"])))   # CV skills join profile
    conn.execute("""UPDATE students SET cv_path=?, cv_text=?, cv_fixed=?, cv_score=?, cv_score_after=?,
                    cv_tips=?, cv_changes=?, skills=?, has_experience=? WHERE user_id=?""",
                 (str(path), r["text"], r["fixed"], r["score_before"], r["score_after"],
                  json.dumps(r["tips"]), json.dumps(r["changes"]), merged,
                  1 if r["has_experience"] else 0, user["id"]))
    conn.commit()
    return go("/student?msg=CV processed! See your score and fixes below.")


# ---------------- jobs ----------------
@app.get("/jobs", response_class=HTMLResponse)
def job_list(request: Request, conn=Depends(get_conn)):
    user = current_user(request, conn)
    if user and user["role"] == "STUDENT":
        jobs = matching.feed_for_student(conn, user["id"])           # sorted by C engine score
    else:
        jobs = [dict(r) for r in conn.execute("""SELECT j.*, c.name AS company_name FROM jobs j
                    JOIN companies c ON c.user_id=j.company_id WHERE j.paid=1 ORDER BY j.id DESC""")]
    return page(request, "jobs.html", user, jobs=jobs)


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_detail(job_id: int, request: Request, conn=Depends(get_conn)):
    user = current_user(request, conn)
    job = conn.execute("""SELECT j.*, c.name AS company_name FROM jobs j
                          JOIN companies c ON c.user_id=j.company_id WHERE j.id=?""", (job_id,)).fetchone()
    owner = bool(user and job and user["role"] == "COMPANY" and user["id"] == job["company_id"])
    if not job or (not job["paid"] and not owner):                   # unpaid jobs are private drafts
        return HTMLResponse("Job not found", status_code=404)
    groups = [int(g) for g in job["course_groups"].split(",") if g.strip().isdigit()]
    ctx = dict(job=dict(job), owner=owner, groups=groups, score=None, applied=False,
               matches=[], apps=0, applied_ids=set())

    if owner:
        ctx["apps"] = conn.execute("SELECT COUNT(*) FROM applications WHERE job_id=?", (job_id,)).fetchone()[0]
        ctx["applied_ids"] = {r[0] for r in conn.execute("SELECT student_id FROM applications WHERE job_id=?", (job_id,))}
        if job["paid"]:
            ctx["matches"] = matching.matches_for_job(conn, job_id, top_k=50)   # C engine
    else:
        conn.execute("UPDATE jobs SET views = views + 1 WHERE id=?", (job_id,))   # count a view
        conn.commit()
        if user and user["role"] == "STUDENT":
            s = conn.execute("SELECT * FROM students WHERE user_id=?", (user["id"],)).fetchone()
            ctx["score"] = matching.scores_for_student(conn, s, [job])[job_id]
            ctx["applied"] = bool(conn.execute("SELECT 1 FROM applications WHERE job_id=? AND student_id=?",
                                               (job_id, user["id"])).fetchone())
    return page(request, "job_detail.html", user, **ctx)


@app.post("/jobs/{job_id}/apply")
def apply(job_id: int, request: Request, conn=Depends(get_conn)):
    user = current_user(request, conn)
    if not user or user["role"] != "STUDENT":
        return go("/login")
    job = conn.execute("SELECT paid FROM jobs WHERE id=?", (job_id,)).fetchone()
    if job and job["paid"]:
        conn.execute("INSERT OR IGNORE INTO applications(job_id, student_id) VALUES(?,?)", (job_id, user["id"]))
        conn.commit()
    return go(f"/jobs/{job_id}?msg=Application sent. Good luck!")


# ---------------- company side ----------------
@app.get("/company", response_class=HTMLResponse)
def company_dashboard(request: Request, conn=Depends(get_conn)):
    user = current_user(request, conn)
    if not user or user["role"] != "COMPANY":
        return go("/login")
    company = conn.execute("SELECT * FROM companies WHERE user_id=?", (user["id"],)).fetchone()
    jobs = [dict(r) for r in conn.execute("""SELECT j.*, (SELECT COUNT(*) FROM applications a WHERE a.job_id=j.id) AS apps
                                             FROM jobs j WHERE j.company_id=? ORDER BY j.id DESC""", (user["id"],))]
    return page(request, "company_dashboard.html", user, company=company, jobs=jobs,
                total_views=sum(j["views"] for j in jobs), total_apps=sum(j["apps"] for j in jobs))


@app.get("/company/jobs/new", response_class=HTMLResponse)
def post_job_form(request: Request, conn=Depends(get_conn)):
    user = current_user(request, conn)
    if not user or user["role"] != "COMPANY":
        return go("/login")
    return page(request, "post_job.html", user)


@app.post("/company/jobs/new")
def post_job(request: Request, conn=Depends(get_conn), title: str = Form(...), description: str = Form(...),
             skills: str = Form(...), salary: str = Form(""), location: str = Form(...), type: str = Form(...),
             groups: List[str] = Form(default=[])):
    user = current_user(request, conn)
    if not user or user["role"] != "COMPANY":
        return go("/login")
    job_id = conn.execute("""INSERT INTO jobs(company_id,title,description,skills,salary,location,type,course_groups,paid)
                             VALUES(?,?,?,?,?,?,?,?,0)""",
                          (user["id"], title.strip(), description.strip(), ", ".join(matching.split_skills(skills)),
                           salary.strip(), location, type, ",".join(g for g in groups if g.isdigit()))).lastrowid
    conn.commit()
    return go(f"/jobs/{job_id}?msg=Job saved. Pay to publish it and unlock your matches.")


@app.post("/company/jobs/{job_id}/pay")
def pay_for_job(job_id: int, request: Request, conn=Depends(get_conn)):
    user = current_user(request, conn)
    if not user or user["role"] != "COMPANY":
        return go("/login")
    job = conn.execute("SELECT * FROM jobs WHERE id=? AND company_id=?", (job_id, user["id"])).fetchone()
    if not job:
        return HTMLResponse("Job not found", status_code=404)
    # TODO (V2): REAL MTN MoMo payment goes here.
    #   1. Call the MTN MoMo "requestToPay" API with the company's phone number and UGX 200,000.
    #   2. Wait for the callback / poll the status until it says SUCCESSFUL.
    #   3. ONLY THEN run the two lines below. Also do the same for Airtel Money.
    conn.execute("UPDATE jobs SET paid=1 WHERE id=?", (job_id,))
    conn.execute("INSERT INTO payments(job_id, amount, method) VALUES(?,?,'SIMULATED')", (job_id, config.JOB_PRICE_UGX))
    conn.commit()
    return go(f"/jobs/{job_id}?msg=Payment received (simulated). Your top matches are unlocked!")


@app.get("/cv/{student_id}")
def download_cv(student_id: int, request: Request, conn=Depends(get_conn)):
    """Students can download their own CV; companies with at least one paid job can download any."""
    user = current_user(request, conn)
    if not user:
        return go("/login")
    allowed = user["id"] == student_id
    if user["role"] == "COMPANY":
        allowed = bool(conn.execute("SELECT 1 FROM jobs WHERE company_id=? AND paid=1", (user["id"],)).fetchone())
    s = conn.execute("SELECT name, cv_path FROM students WHERE user_id=?", (student_id,)).fetchone()
    if not allowed or not s or not s["cv_path"] or not Path(s["cv_path"]).exists():
        return HTMLResponse("CV not available", status_code=404)
    ext = Path(s["cv_path"]).suffix
    return FileResponse(s["cv_path"], filename=f"CV_{s['name'].replace(' ', '_')}{ext}")
