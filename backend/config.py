"""Shared settings/lists used by the backend AND the HTML templates."""
UNIVERSITIES = ["MUST", "Makerere", "Kyambogo", "UCU", "Gulu University", "Busitema", "Other"]

# course name -> course GROUP number (the C engine compares groups, not names)
COURSES = {
    "Computer Science": 1, "Software Engineering": 1, "Information Technology": 1,
    "Information Systems": 1, "Business Administration": 2, "Marketing": 2,
    "Economics": 2, "Accounting": 3, "Finance": 3, "Commerce": 3,
    "Engineering": 4, "Other": 5,
}
GROUP_NAMES = {1: "Computing / IT", 2: "Business / Marketing", 3: "Accounting / Finance",
               4: "Engineering", 5: "Other"}

LOCATIONS = ["Kampala", "Mbarara", "Other"]            # where a student is
JOB_LOCATIONS = ["Kampala", "Mbarara", "Remote", "Other"]
LOCATION_ID = {"Remote": 0, "Kampala": 1, "Mbarara": 2, "Other": 3}

JOB_TYPES = ["Internship", "Junior", "Graduate"]
JOB_LEVEL = {"Internship": 0, "Junior": 1, "Graduate": 1}   # used by C engine

JOB_PRICE_UGX = 200_000
