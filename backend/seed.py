"""Fill the database with demo data:  python seed.py   (safe to re-run: it wipes the old data)"""
import db
import matching

PASSWORD = "demo1234"

# (name, email, university, course, year, skills, location, has_experience)
STUDENTS = [
    ("Brian Mugisha",   "student1@demo.ug",  "MUST",     "Computer Science",       2, "python, html, sql, git, problem solving", "Mbarara", 0),
    ("Daniel Ssemwogerere", "student2@demo.ug", "Makerere", "Computer Science",   3, "python, django, sql, javascript, git, html", "Kampala", 1),
    ("Sarah Nakato",    "student3@demo.ug",  "Makerere", "Marketing",              2, "social media, canva, communication, content writing, excel", "Kampala", 0),
    ("Peter Okello",    "student4@demo.ug",  "Makerere", "Accounting",             3, "excel, bookkeeping, quickbooks, accounting, attention to detail", "Kampala", 1),
    ("Ruth Namatovu",   "student5@demo.ug",  "Kyambogo", "Information Technology", 3, "networking, troubleshooting, windows, hardware, communication", "Kampala", 1),
    ("Joseph Byaruhanga", "student6@demo.ug", "MUST",    "Information Systems",    4, "sql, excel, data entry, python, typing", "Mbarara", 1),
    ("Esther Akello",   "student7@demo.ug",  "MUST",     "Computer Science",       1, "html, css, javascript, communication", "Mbarara", 0),
    ("Moses Kato",      "student8@demo.ug",  "Makerere", "Business Administration", 4, "excel, communication, sales, data entry, typing", "Kampala", 1),
    ("Alice Nabirye",   "student9@demo.ug",  "Kyambogo", "Software Engineering",  4, "python, sql, git, javascript, react, django", "Kampala", 1),
    ("Isaac Tumusiime", "student10@demo.ug", "MUST",     "Engineering",            2, "excel, problem solving, hardware, teamwork", "Mbarara", 0),
]

# (company, email, industry, location, contact)
COMPANIES = [
    ("TechBridge Kampala", "techbridge@demo.ug", "Technology", "Kampala", "0770 111 222"),
    ("BrightMark Agency",  "brightmark@demo.ug", "Marketing",  "Kampala", "0780 333 444"),
    ("Pearl Accountants Ltd", "pearl@demo.ug",   "Finance",    "Kampala", "0750 555 666"),
]

# (company index, title, description, skills, salary, location, type, course groups, paid)
JOBS = [
    (0, "IT Support Intern", "Help staff fix laptops, printers and Wi-Fi problems. Learn real IT support.",
     "troubleshooting, networking, windows, hardware, communication", "UGX 300,000 - 400,000", "Kampala", "Internship", "1", 1),
    (0, "Junior Python Developer", "Build and maintain internal web tools with Python and SQL.",
     "python, sql, git, javascript, django", "UGX 800,000 - 1,200,000", "Kampala", "Junior", "1", 1),
    (1, "Marketing Intern", "Run social media pages, design posters and write simple content.",
     "social media, canva, communication, content writing, excel", "UGX 250,000 - 350,000", "Kampala", "Internship", "2", 1),
    (2, "Accounting Intern", "Record transactions, reconcile accounts and support month-end reports.",
     "excel, bookkeeping, quickbooks, accounting, attention to detail", "UGX 300,000 - 450,000", "Kampala", "Internship", "3", 1),
    (2, "Data Entry Clerk", "Type and verify customer records accurately into our systems.",
     "excel, typing, data entry, attention to detail", "UGX 400,000 - 500,000", "Kampala", "Graduate", "1,2,3", 0),  # unpaid -> demo payment
]


def seed():
    db.init_db()
    conn = db.connect()
    for t in ("applications", "payments", "jobs", "students", "companies", "users", "skills"):
        conn.execute(f"DELETE FROM {t}")
    pw = db.hash_password(PASSWORD)

    for name, email, uni, course, year, skills, loc, exp in STUDENTS:
        uid = conn.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'STUDENT')", (email, pw)).lastrowid
        conn.execute("""INSERT INTO students(user_id,name,university,course,year,skills,location,has_experience)
                        VALUES(?,?,?,?,?,?,?,?)""", (uid, name, uni, course, year,
                                                   ", ".join(matching.split_skills(skills)), loc, exp))
    cids = []
    for name, email, industry, loc, contact in COMPANIES:
        uid = conn.execute("INSERT INTO users(email,password_hash,role) VALUES(?,?,'COMPANY')", (email, pw)).lastrowid
        conn.execute("INSERT INTO companies(user_id,name,industry,location,contact) VALUES(?,?,?,?,?)",
                     (uid, name, industry, loc, contact))
        cids.append(uid)
    for ci, title, desc, skills, salary, loc, typ, groups, paid in JOBS:
        conn.execute("""INSERT INTO jobs(company_id,title,description,skills,salary,location,type,course_groups,paid)
                        VALUES(?,?,?,?,?,?,?,?,?)""", (cids[ci], title, desc, ", ".join(matching.split_skills(skills)),
                                                     salary, loc, typ, groups, paid))
    conn.commit()
    conn.close()
    print(f"Seeded {len(STUDENTS)} students, {len(COMPANIES)} companies, {len(JOBS)} jobs. Password for all: {PASSWORD}")


if __name__ == "__main__":
    seed()
