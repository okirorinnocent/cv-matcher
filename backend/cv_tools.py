"""
CV tools (no paid API, pure Python rules):
  extract_text -> parse_cv -> fix_cv (AI-style fixer) -> score_cv
"""
import re
from pathlib import Path

# ---------- 1. Read the file -------------------------------------------------
def extract_text(path):
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(path).pages)
    if ext == ".docx":
        import docx
        return "\n".join(p.text for p in docx.Document(path).paragraphs)
    raise ValueError("Only PDF or DOCX files are supported")


# ---------- 2. Parse (name, skills, education, experience) --------------------
HEADERS = {
    "summary": {"summary", "profile", "objective", "career objective", "about me", "personal statement"},
    "skills": {"skills", "technical skills", "key skills", "core skills", "competencies"},
    "education": {"education", "academic background", "qualifications", "academic qualifications"},
    "experience": {"experience", "work experience", "employment", "internship", "internships",
                   "work history", "professional experience"},
    "projects": {"projects", "personal projects", "academic projects"},
}
OTHER_HEADERS = {"references", "referees", "languages", "interests", "hobbies",
                 "certifications", "awards", "achievements", "volunteering"}

KNOWN_SKILLS = [s.strip() for s in (
    "python, java, javascript, c, c++, c#, php, sql, mysql, postgresql, html, css, react, django, flask, "
    "fastapi, git, github, linux, networking, troubleshooting, windows, hardware, excel, word, powerpoint, "
    "microsoft office, data entry, typing, bookkeeping, quickbooks, tally, accounting, budgeting, auditing, "
    "social media, canva, content writing, seo, photoshop, video editing, communication, teamwork, "
    "leadership, customer service, problem solving, research, data analysis, machine learning, power bi, "
    "tableau, r, gis, qgis, sales, marketing, public speaking, project management, attention to detail, "
    "time management, node.js").split(",")]

PRETTY = {"javascript": "JavaScript", "node.js": "Node.js", "quickbooks": "QuickBooks",
          "fastapi": "FastAPI", "mysql": "MySQL", "postgresql": "PostgreSQL", "github": "GitHub",
          "powerpoint": "PowerPoint", "seo": "SEO", "sql": "SQL", "html": "HTML", "css": "CSS",
          "php": "PHP", "gis": "GIS", "qgis": "QGIS", "power bi": "Power BI", "c#": "C#"}


def pretty(skill):
    return PRETTY.get(skill, skill.title() if len(skill) > 2 else skill.upper())


def _header_of(line):
    t = line.strip().rstrip(":").lower()
    if len(t) > 30:
        return None
    for sec, names in HEADERS.items():
        if t in names:
            return sec
    if t in OTHER_HEADERS:
        return "x:" + t.title()
    return None


def strip_bullet(line):
    return re.sub(r"^[\-\*•·▪●–]+\s*", "", line.strip())


def parse_cv(text):
    secs, cur = {"header": []}, "header"
    for line in text.splitlines():
        if not line.strip():
            continue
        h = _header_of(line)
        if h:
            cur = h
            secs.setdefault(cur, [])
            continue
        secs.setdefault(cur, []).append(line.strip())

    name = None
    for l in secs["header"]:
        if 2 <= len(l.split()) <= 5 and "@" not in l and not re.search(r"\d", l):
            name = l.title() if (l.isupper() or l.islower()) else l
            break
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
    phone = re.search(r"(?:\+256|0)\s?7\d{2}[\s-]?\d{3}[\s-]?\d{3}", text)

    skills = set()
    low = text.lower()
    for sk in KNOWN_SKILLS:                      # whole-text scan (skip 1-letter names)
        if len(sk) > 1 and re.search(r"(?<![\w+#.])" + re.escape(sk) + r"(?![\w+#])", low):
            skills.add(sk)
    for l in secs.get("skills", []):             # everything listed under "Skills"
        for tok in re.split(r"[,;|•·\n]", l.split(":", 1)[-1]):
            tok = strip_bullet(tok).lower()
            if 0 < len(tok) <= 30:
                skills.add(tok)

    return {"name": name, "email": email.group(0) if email else None,
            "phone": phone.group(0) if phone else None, "skills": sorted(skills),
            "sections": secs, "words": len(text.split()),
            "education": secs.get("education", []), "experience": secs.get("experience", []),
            "projects": secs.get("projects", []), "summary": secs.get("summary", [])}


# ---------- 3. The "AI" CV fixer (rules) -------------------------------------
TYPOS = {"recieve": "receive", "experiance": "experience", "responsable": "responsible",
         "managment": "management", "teh": "the", "adress": "address", "knowlege": "knowledge",
         "comunication": "communication", "langauge": "language", "proffesional": "professional",
         "enviroment": "environment", "definately": "definitely", "seperate": "separate",
         "sucessful": "successful", "developement": "development", "univesity": "university",
         "excelent": "excellent", "bussiness": "business", "accomodation": "accommodation"}

# weak opening phrase -> strong action verb
WEAK = [(r"^(was responsible for|responsible for|in charge of)\s+", "Managed "),
        (r"^(worked on|working on)\s+", "Developed "),
        (r"^worked with\s+", "Collaborated with "),
        (r"^(helped to|helped)\s+", "Supported "),
        (r"^(was part of|part of)\s+", "Contributed to "),
        (r"^(did|done)\s+", "Completed "),
        (r"^(made|making)\s+", "Built "),
        (r"^(used|using|use)\s+", "Applied "),
        (r"^assisted in\s+", "Assisted with ")]

ACTION_VERBS = {"managed", "developed", "built", "led", "designed", "created", "organized", "organised",
                "implemented", "supported", "trained", "analyzed", "analysed", "improved", "launched",
                "coordinated", "collaborated", "completed", "applied", "delivered", "maintained",
                "presented", "wrote", "reduced", "increased", "contributed", "assisted", "installed",
                "configured", "prepared", "recorded", "sold", "taught", "managed"}


def _fix_line(line, changes, bullet=False):
    l = re.sub(r"\s+", " ", strip_bullet(line)).strip()
    for bad, good in TYPOS.items():
        new = re.sub(r"\b" + bad + r"\b", good, l, flags=re.I)
        if new != l:
            changes.append(f"Fixed spelling: '{bad}' → '{good}'")
            l = new
    l = re.sub(r"\bi\b", "I", l)
    if bullet:
        for pat, strong in WEAK:
            new = re.sub(pat, strong, l, flags=re.I)
            if new != l:
                changes.append(f"Stronger verb: '{l.split()[0]}…' → '{strong.strip()}'")
                l = new
                break
    return (l[0].upper() + l[1:]) if l else l


def fix_cv(text, profile):
    """Returns (fixed_text, list_of_changes). profile = dict(name, course, university, year, skills)"""
    p = parse_cv(text)
    changes = []
    secs = p["sections"]
    skills = sorted(set(p["skills"]) | set(profile.get("skills", [])))
    out = []

    name = p["name"] or profile.get("name", "")
    contact = " | ".join(x for x in [p["email"], p["phone"]] if x)
    out += [name.upper(), contact, ""]

    # Summary
    if p["summary"]:
        summary = " ".join(_fix_line(l, changes) for l in p["summary"])
    else:
        top = ", ".join(pretty(s) for s in skills[:4]) or "teamwork and communication"
        summary = (f"{profile.get('course', 'University')} student at {profile.get('university', '')} "
                   f"seeking an internship or junior role. Skilled in {top}. "
                   "Fast learner who solves problems and delivers on time.")
        changes.append("Added a SUMMARY section (edit it to sound like you!)")
    out += ["SUMMARY", summary, ""]

    # Skills
    if not secs.get("skills"):
        changes.append(f"Added a SKILLS section with {len(skills)} skills found in your CV/profile")
    out += ["SKILLS", ", ".join(pretty(s) for s in skills) or "[ADD: list your tools and software]", ""]

    # Education
    edu = [_fix_line(l, changes) for l in p["education"]]
    if not edu and profile.get("course"):
        edu = [f"{profile['course']}, {profile.get('university', '')} (Year {profile.get('year', '')})"]
        changes.append("Added EDUCATION from your profile")
    out += ["EDUCATION"] + ["• " + l for l in edu] + [""]

    # Experience
    exp = [_fix_line(l, changes, bullet=True) for l in p["experience"]]
    if not exp:
        exp = ["[ADD: internship, volunteering or leadership role - what you did + result]"]
        changes.append("Added an EXPERIENCE section placeholder - fill it in")
    out += ["EXPERIENCE"] + ["• " + l for l in exp] + [""]

    # Projects
    prj = [_fix_line(l, changes, bullet=True) for l in p["projects"]]
    if not prj:
        prj = ["[ADD: Project name - what you built, tools used, and the result (use numbers)]"]
        changes.append("Added a PROJECTS section placeholder - fill it in")
    out += ["PROJECTS"] + ["• " + l for l in prj] + [""]

    # Anything else (languages, references, ...)
    for key, lines in secs.items():
        if key.startswith("x:"):
            out += [key[2:].upper()] + ["• " + _fix_line(l, changes) for l in lines] + [""]

    # keep order of unique changes
    seen, uniq = set(), []
    for c in changes:
        if c not in seen:
            seen.add(c)
            uniq.append(c)
    return "\n".join(out).strip() + "\n", uniq


# ---------- 4. CV score (0-100) + tips ----------------------------------------
TIPS = {
    "contact": "Add a professional email and a phone number (07xx xxx xxx) at the top.",
    "skills": "List at least 8 relevant skills (languages, tools, software) in a SKILLS section.",
    "education": "Add an EDUCATION section: course, university and expected graduation year.",
    "experience": "Add internships, volunteering or leadership roles - school clubs and community work count.",
    "projects": "Add 2 projects (class or personal): what you built, tools used, and the result.",
    "summary": "Write a 2-line SUMMARY: who you are and what role you want.",
    "verbs": "Start bullet points with strong action verbs: Built, Led, Designed, Managed.",
    "numbers": "Add numbers to show impact, e.g. 'trained 30 students' or 'cut report time by 20%'.",
    "length": "Keep your CV between 150 and 700 words (one page is best).",
}


def _real(lines):
    """Ignore '[ADD: ...]' placeholders - they are not real content."""
    return [l for l in lines if "[ADD" not in l]


def score_cv(p):
    got = {}
    got["contact"] = (5 if p["email"] else 0) + (5 if p["phone"] else 0)
    got["skills"] = round(min(len(p["skills"]), 8) / 8 * 20)
    got["education"] = 15 if _real(p["education"]) else 0
    for k in ("experience", "projects"):
        n = len(_real(p[k]))
        got[k] = 15 if n >= 2 else 8 if n == 1 else 0
    got["summary"] = 5 if _real(p["summary"]) else 0
    bullets = _real(p["experience"]) + _real(p["projects"])
    verbs = sum(1 for b in bullets if strip_bullet(b).split()[:1] and
                strip_bullet(b).split()[0].lower() in ACTION_VERBS)
    got["verbs"] = round(min(verbs, 5) / 5 * 10)
    got["numbers"] = 5 if any(re.search(r"\d", b) for b in bullets) else 0
    w = p["words"]
    got["length"] = 5 if 150 <= w <= 700 else 2 if 80 <= w < 150 else 0

    maxes = {"contact": 10, "skills": 20, "education": 15, "experience": 15, "projects": 15,
             "summary": 5, "verbs": 10, "numbers": 5, "length": 5}
    total = sum(got.values())
    worst = sorted(maxes, key=lambda k: maxes[k] - got[k], reverse=True)
    tips = [TIPS[k] for k in worst if maxes[k] - got[k] > 0][:3]
    return total, tips


def process_cv(path, profile):
    """One call used by the website: read -> parse -> fix -> score before & after."""
    text = extract_text(path)
    parsed = parse_cv(text)
    fixed, changes = fix_cv(text, profile)
    before, tips = score_cv(parsed)
    after, _ = score_cv(parse_cv(fixed))
    exp = len(_real(parsed["experience"])) > 0
    return {"text": text, "parsed": parsed, "fixed": fixed, "changes": changes,
            "score_before": before, "score_after": after, "tips": tips, "has_experience": exp}
