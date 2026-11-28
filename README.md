# CVBridge UG - AI CV + Job Matcher for Students (MVP)

Students upload a CV -> it is fixed and scored -> they are matched to real jobs/internships in Kampala/Mbarara.
**Students use it free. Companies pay UGX 200,000 per job** to publish it and see their top 50 matches.

```
cv-matcher/
├── backend/    Python: main.py (FastAPI), matching.py (calls C), cv_tools.py (parser/fixer/score),
│               db.py, config.py, seed.py, test_all.py, requirements.txt
├── engine/     matcher.c  <- the C matching engine (you compile it to matcher.so / matcher.dll)
├── frontend/   templates/*.html (Tailwind, mobile-first)
└── database/   schema.sql, sample_cv_messy.docx  (app.db and uploads/ are created when you run)
```

## 1. Setup (one time)

You need Python 3.10+ and gcc (Windows: install MinGW-w64 or MSYS2; Linux: `sudo apt install build-essential`).

```bash
cd cv-matcher
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r backend/requirements.txt
```

## 2. Compile the C engine (required)

```bash
cd engine
gcc -O2 -shared -fPIC -o matcher.so matcher.c      # Linux / Mac
gcc -O2 -shared -o matcher.dll matcher.c           # Windows (MinGW)
cd ..
```
Python loads this file with `ctypes` (see `backend/matching.py`). If you skip this step the app tells you.

## 3. Seed demo data, test, run

```bash
cd backend
python seed.py                  # 10 students, 3 companies, 5 jobs. Password for ALL accounts: demo1234
python test_all.py              # optional: checks the C engine, CV tools and demo data
uvicorn main:app --reload       # open http://127.0.0.1:8000
```

## 4. Demo accounts (password `demo1234`)

| Role | Email | Who |
|---|---|---|
| Student | student1@demo.ug | Brian, MUST, Computer Science Y2, Mbarara |
| Student | student3@demo.ug | Sarah, Makerere, Marketing Y2, Kampala |
| Student | student5@demo.ug | Ruth, Kyambogo, IT Y3, Kampala |
| (more) | student2 ... student10@demo.ug | |
| Company | techbridge@demo.ug | IT Support Intern + Junior Python Dev (both live) |
| Company | pearl@demo.ug | Accounting Intern (live) + **Data Entry Clerk (UNPAID)** |
| Company | brightmark@demo.ug | Marketing Intern (live) |

## 5. Test it: 3 students, 2 jobs

1. **Student - CV fixer.** Log in as `student1@demo.ug` -> "My CV" -> upload `database/sample_cv_messy.docx`.
   You get a before/after, a score (about 65 -> 73) and 3 tips. Weak lines like "Responsible for fixing computers"
   become "Managed fixing computers", "recieve" becomes "receive", and a Skills/Summary section is added.
2. **Student - job feed.** Open "Jobs". They are sorted by the C engine's score. Brian sees *Junior Python Developer* high and
   *Marketing Intern* low. Log in as `student3@demo.ug`: now *Marketing Intern* is first. As `student5@demo.ug`: *IT Support Intern* = 100%.
   Open a job and press **Apply in 1 click**.
3. **Company - matches.** Log in as `techbridge@demo.ug` -> open *IT Support Intern*: top 50 students with score, skills, university,
   CV download, plus views and applications counts. Ruth should be #1 (100).
4. **Company - payment.** Log in as `pearl@demo.ug` -> open *Data Entry Clerk* (shows UNPAID, matches locked) -> press
   **Simulate Mobile Money Payment UGX 200,000** -> the job goes live and the matches unlock. Students now see it in their feed.

## 6. How matching works

`Score = 40% skill overlap + 30% course relevance + 20% location + 10% year/experience` (see `score_pair()` in `engine/matcher.c`).

1. Python gives each skill a bit number (table `skills`) and packs a student's skills into 4 x 64-bit integers.
2. Python fills C structs (`CJob`, `CStudent`) and calls `match_students()` through ctypes.
3. C scores every student (AND + popcount on the bits), sorts with `qsort`, returns the top 50.
4. Python turns the ids back into names, universities, matched skills.

Measured on a laptop-class machine: 10,000 students scored and sorted in about 1 ms.
Limit in the MVP: 256 different skills (bigger bitmask in V2).

## 7. Notes / known MVP limits

- Payment is simulated. The real MTN MoMo spot is marked `TODO` in `backend/main.py` (`pay_for_job`).
- Tailwind loads from a CDN (needs internet on first load). For production, compile a small CSS file with the Tailwind CLI.
- Set a real `SECRET_KEY` environment variable before deploying. There is no CSRF protection or password reset yet.
- The CV fixer is rule-based (typos, weak phrases, missing sections). It cannot read scanned/photo PDFs.
- To switch to PostgreSQL later, only `db.py` and `schema.sql` need to change.
