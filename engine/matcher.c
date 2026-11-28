/*
 * matcher.c  -  The MATCHING ENGINE (written in C for speed)
 *
 * Python sends us a job + thousands of students (as plain C structs),
 * we score every one of them 0-100 and send back the TOP K, sorted.
 *
 * SCORE = 40% skill overlap + 30% course relevance + 20% location + 10% year/experience
 *
 * Skills are stored as BITS (a "bitmask"). Each skill has a number (0..255).
 * If a student knows skill #5, bit 5 is set to 1. Then:
 *      skills both have  = job_bits & student_bits      (bitwise AND)
 *      how many          = popcount(...)                (count the 1-bits)
 * That is MUCH faster than comparing words one by one.
 *
 * Compile (Linux/Mac):  gcc -O2 -shared -fPIC -o matcher.so matcher.c
 * Compile (Windows):    gcc -O2 -shared -o matcher.dll matcher.c
 */
#include <stdint.h>
#include <stdlib.h>

#define SKILL_WORDS 4            /* 4 x 64 bits = room for 256 different skills */

/* These structs MUST match the ctypes classes in backend/matching.py exactly */
typedef struct {
    uint64_t skills[SKILL_WORDS];
    int32_t  id;
    int32_t  course_mask;        /* bit g set => course group g is relevant for this job */
    int32_t  location;           /* 0=Remote 1=Kampala 2=Mbarara 3=Other */
    int32_t  level;              /* 0=Internship, 1=Junior/Graduate */
} Job;

typedef struct {
    uint64_t skills[SKILL_WORDS];
    int32_t  id;
    int32_t  course_group;       /* 1=IT 2=Business 3=Accounting 4=Engineering 5=Other */
    int32_t  location;
    int32_t  year;               /* year of study 1..5 */
    int32_t  has_experience;     /* 1 if CV shows any experience */
} Student;

typedef struct { int32_t id; int32_t score; } Result;

/* Score ONE job against ONE student. Returns 0..100 */
static int score_pair(const Job *j, const Student *s) {
    /* 1) Skill overlap: up to 40 points */
    int job_n = 0, both = 0;
    for (int w = 0; w < SKILL_WORDS; w++) {
        job_n += __builtin_popcountll(j->skills[w]);
        both  += __builtin_popcountll(j->skills[w] & s->skills[w]);
    }
    double skill = (job_n > 0) ? 40.0 * both / job_n : 0.0;

    /* 2) Course relevance: 30 points if the student's course group is wanted */
    int course = ((j->course_mask >> s->course_group) & 1) ? 30 : 0;

    /* 3) Location: 20 same city, 15 if job is remote, else 0 */
    int loc = (j->location == 0) ? 15 : (j->location == s->location ? 20 : 0);

    /* 4) Year / experience: up to 10 points */
    int exp;
    if (j->level == 0) {                       /* internship: early-year students fit */
        exp = (s->year <= 3) ? 10 : 7;
    } else {                                   /* junior/graduate: senior + experienced */
        exp = 3;
        if (s->year >= 3)       exp += 4;
        if (s->has_experience)  exp += 3;
    }
    return (int)(skill + course + loc + exp + 0.5);   /* +0.5 = round */
}

/* Sort: highest score first; if tie, smaller id first (so results are stable) */
static int cmp_result(const void *a, const void *b) {
    const Result *x = (const Result *)a, *y = (const Result *)b;
    if (y->score != x->score) return y->score - x->score;
    return x->id - y->id;
}

/* Sort all results and copy the best top_k into out[]. Returns how many were copied. */
static int sort_and_trim(Result *all, int n, Result *out, int top_k) {
    qsort(all, n, sizeof(Result), cmp_result);
    int k = (n < top_k) ? n : top_k;
    for (int i = 0; i < k; i++) out[i] = all[i];
    return k;
}

/* COMPANY SIDE: one job vs n students -> top_k students */
int match_students(const Job *job, const Student *students, int n, Result *out, int top_k) {
    if (n <= 0 || top_k <= 0) return 0;
    Result *all = (Result *)malloc(sizeof(Result) * n);
    if (!all) return -1;
    for (int i = 0; i < n; i++) {
        all[i].id = students[i].id;
        all[i].score = score_pair(job, &students[i]);
    }
    int k = sort_and_trim(all, n, out, top_k);
    free(all);
    return k;
}

/* STUDENT SIDE: one student vs n jobs -> top_k jobs */
int match_jobs(const Student *student, const Job *jobs, int n, Result *out, int top_k) {
    if (n <= 0 || top_k <= 0) return 0;
    Result *all = (Result *)malloc(sizeof(Result) * n);
    if (!all) return -1;
    for (int i = 0; i < n; i++) {
        all[i].id = jobs[i].id;
        all[i].score = score_pair(&jobs[i], student);
    }
    int k = sort_and_trim(all, n, out, top_k);
    free(all);
    return k;
}
