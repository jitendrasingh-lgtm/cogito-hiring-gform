"""
One-shot demo seeder — hits the live Railway API.
Creates 2 openings and 18 candidates with varied scores/statuses.
"""
import sys, os, time, json
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import requests

BASE    = "https://cogito-hiring-production.up.railway.app"
API_KEY = "0b4d819aaf29f70d85757137e56e9a17a10a2fb4fbb04802"
HEADERS = {"X-API-Key": API_KEY, "Content-Type": "application/json"}
DELAY   = 0.6

from datetime import date, timedelta
DL1 = (date.today() + timedelta(days=18)).strftime("%Y-%m-%d")
DL2 = (date.today() + timedelta(days=30)).strftime("%Y-%m-%d")

OPENINGS = [
    {
        "title": "Data Labelling Associate — Batch A",
        "shift_type": "day",
        "joining_deadline": DL1,
        "location": "Noida Sector 62",
        "positions": 8,
        "pf_enabled": False,
        "description": "Freshers and experienced both welcome. Day shift, 5-day week.",
        "created_by": "HR Admin",
    },
    {
        "title": "Quality Review Analyst — Night Batch",
        "shift_type": "night",
        "joining_deadline": DL2,
        "location": "Gurugram",
        "positions": 4,
        "pf_enabled": True,
        "description": "Night shift QA role. Graduate preferred.",
        "created_by": "HR Admin",
    },
]

# 18 candidates — mix of scores, cities, skills, education
# Fields match CandidateSubmission model
CANDIDATES = [
    # ── Opening A (10 candidates) ────────────────────────────────────────────
    # Top scorers
    {
        "name": "Priya Sharma",      "phone": "9810000001", "email": "priya.sharma@example.com",
        "gender": "Female",          "dob": "1999-05-14",
        "current_city": "Noida",     "current_state": "Uttar Pradesh",   "locality": "Sector 62",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": True,   "diploma_details": "NIELIT O Level",
        "computer_skill_level": "confident",    "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },
    {
        "name": "Ravi Shankar",      "phone": "9810000002", "email": "ravi.s@example.com",
        "gender": "Male",            "dob": "1998-11-22",
        "current_city": "Delhi",     "current_state": "Delhi",           "locality": "Dwarka Sector 10",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": True,   "diploma_details": "Tally Certification",
        "computer_skill_level": "confident",    "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },
    {
        "name": "Pooja Mehta",       "phone": "9810000003", "email": "pooja.m@example.com",
        "gender": "Female",          "dob": "2000-03-08",
        "current_city": "Gurugram",  "current_state": "Haryana",         "locality": "Sector 45",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": False,
        "computer_skill_level": "confident",    "excel_skill_level": "basic",
        "has_ongoing_degree": False,
        "notice_period_days": 7,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },
    # Mid-range
    {
        "name": "Deepak Tiwari",     "phone": "9810000004", "email": "deepak.t@example.com",
        "gender": "Male",            "dob": "2001-07-30",
        "current_city": "Ghaziabad", "current_state": "Uttar Pradesh",   "locality": "Indirapuram",
        "family_in_ncr": True,
        "education_level": "12th",
        "computer_skill_level": "basic",        "excel_skill_level": "basic",
        "has_ongoing_degree": True,             "degree_exam_mode": "online",
        "notice_period_days": 0,
        "comfortable_rotating_sundays": False,  "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },
    {
        "name": "Sunita Rawat",      "phone": "9810000005", "email": "sunita.r@example.com",
        "gender": "Female",          "dob": "1997-12-01",
        "current_city": "Faridabad", "current_state": "Haryana",         "locality": "Sector 15",
        "family_in_ncr": True,
        "education_level": "12th",
        "computer_skill_level": "basic",        "excel_skill_level": "none",
        "has_ongoing_degree": False,
        "notice_period_days": 5,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },
    {
        "name": "Rahul Verma",       "phone": "9810000006", "email": "rahul.v@example.com",
        "gender": "Male",            "dob": "2000-09-17",
        "current_city": "Noida",     "current_state": "Uttar Pradesh",   "locality": "Sector 18",
        "family_in_ncr": True,
        "education_level": "graduate",
        "computer_skill_level": "confident",    "excel_skill_level": "basic",
        "has_ongoing_degree": False,
        "notice_period_days": 14,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },
    {
        "name": "Anjali Singh",      "phone": "9810000007", "email": "anjali.s@example.com",
        "gender": "Female",          "dob": "1999-02-20",
        "current_city": "Meerut",    "current_state": "Uttar Pradesh",   "locality": "Shastri Nagar",
        "family_in_ncr": True,       "family_city": "Noida",
        "education_level": "graduate",
        "has_diploma_or_certification": True,   "diploma_details": "DCA",
        "computer_skill_level": "confident",    "excel_skill_level": "basic",
        "has_ongoing_degree": False,
        "notice_period_days": 10,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "yes",
        "_batch": "A",
    },
    # Low scorers / auto-rejects
    {
        "name": "Kavita Mishra",     "phone": "9810000008", "email": "kavita.m@example.com",
        "gender": "Female",          "dob": "1996-06-15",
        "current_city": "Lucknow",   "current_state": "Uttar Pradesh",   "locality": "Hazratganj",
        "family_in_ncr": False,
        "education_level": "12th",
        "computer_skill_level": "none",         "excel_skill_level": "none",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },
    {
        "name": "Suresh Pandey",     "phone": "9810000009", "email": "suresh.p@example.com",
        "gender": "Male",            "dob": "1993-04-11",
        "current_city": "Delhi",     "current_state": "Delhi",           "locality": "Rohini",
        "family_in_ncr": True,
        "education_level": "graduate",
        "computer_skill_level": "confident",    "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 90,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },
    {
        "name": "Arjun Thakur",      "phone": "9810000010", "email": "arjun.t@example.com",
        "gender": "Male",            "dob": "2003-08-05",
        "current_city": "Ranchi",    "current_state": "Jharkhand",       "locality": "Doranda",
        "family_in_ncr": False,
        "education_level": "12th",
        "computer_skill_level": "basic",        "excel_skill_level": "none",
        "has_ongoing_degree": True,             "degree_exam_mode": "online",
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
        "_batch": "A",
    },

    # ── Opening B (8 candidates) ─────────────────────────────────────────────
    {
        "name": "Neha Kapoor",       "phone": "9810000011", "email": "neha.k@example.com",
        "gender": "Female",          "dob": "1997-01-25",
        "current_city": "Gurugram",  "current_state": "Haryana",         "locality": "DLF Phase 2",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": True,   "diploma_details": "PGDCA",
        "computer_skill_level": "confident",    "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "yes",
        "_batch": "B",
    },
    {
        "name": "Vikram Nair",       "phone": "9810000012", "email": "vikram.n@example.com",
        "gender": "Male",            "dob": "1996-10-14",
        "current_city": "Delhi",     "current_state": "Delhi",           "locality": "Lajpat Nagar",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": True,   "diploma_details": "BCA",
        "computer_skill_level": "confident",    "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "yes",
        "_batch": "B",
    },
    {
        "name": "Shalini Dubey",     "phone": "9810000013", "email": "shalini.d@example.com",
        "gender": "Female",          "dob": "1998-03-19",
        "current_city": "Noida",     "current_state": "Uttar Pradesh",   "locality": "Sector 50",
        "family_in_ncr": True,
        "education_level": "graduate",
        "computer_skill_level": "confident",    "excel_skill_level": "basic",
        "has_ongoing_degree": False,
        "notice_period_days": 7,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
        "_batch": "B",
    },
    {
        "name": "Manish Joshi",      "phone": "9810000014", "email": "manish.j@example.com",
        "gender": "Male",            "dob": "1995-07-03",
        "current_city": "Faridabad", "current_state": "Haryana",         "locality": "Sector 29",
        "family_in_ncr": True,
        "education_level": "12th",
        "computer_skill_level": "basic",        "excel_skill_level": "basic",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": False,  "comfortable_night_shift": True,
        "pf_deduction_preference": "yes",
        "_batch": "B",
    },
    {
        "name": "Rekha Bhatnagar",   "phone": "9810000015", "email": "rekha.b@example.com",
        "gender": "Female",          "dob": "2001-11-29",
        "current_city": "Ghaziabad", "current_state": "Uttar Pradesh",   "locality": "Vasundhara",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": True,   "diploma_details": "Diploma in Data Entry",
        "computer_skill_level": "confident",    "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
        "_batch": "B",
    },
    {
        "name": "Tarun Yadav",       "phone": "9810000016", "email": "tarun.y@example.com",
        "gender": "Male",            "dob": "2000-06-18",
        "current_city": "Patna",     "current_state": "Bihar",           "locality": "Boring Road",
        "family_in_ncr": False,
        "education_level": "12th",
        "computer_skill_level": "basic",        "excel_skill_level": "none",
        "has_ongoing_degree": True,             "degree_exam_mode": "online",
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
        "_batch": "B",
    },
    {
        "name": "Divya Malhotra",    "phone": "9810000017", "email": "divya.m@example.com",
        "gender": "Female",          "dob": "1994-09-06",
        "current_city": "Delhi",     "current_state": "Delhi",           "locality": "Karol Bagh",
        "family_in_ncr": True,
        "education_level": "graduate",
        "computer_skill_level": "confident",    "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 21,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": True,
        "pf_deduction_preference": "yes",
        "_batch": "B",
    },
    {
        "name": "Karan Saxena",      "phone": "9810000018", "email": "karan.s@example.com",
        "gender": "Male",            "dob": "1999-04-22",
        "current_city": "Noida",     "current_state": "Uttar Pradesh",   "locality": "Sector 71",
        "family_in_ncr": True,
        "education_level": "10th",
        "computer_skill_level": "basic",        "excel_skill_level": "none",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,   "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
        "_batch": "B",
    },
]

# Status overrides to make dashboard look realistic
# (name → status to patch after submission)
STATUS_MAP = {
    "Priya Sharma":   "Hired",
    "Ravi Shankar":   "Hired",
    "Neha Kapoor":    "Hired",
    "Vikram Nair":    "Hired",
    "Rekha Bhatnagar":"Shortlisted",
    "Pooja Mehta":    "Shortlisted",
    "Anjali Singh":   "Shortlisted",
    "Shalini Dubey":  "Background Check",
    "Divya Malhotra": "On Hold",
    "Rahul Verma":    "On Hold",
    "Kavita Mishra":  "Rejected",
    "Suresh Pandey":  "Rejected",
    "Arjun Thakur":   "Rejected",
    "Tarun Yadav":    "Rejected",
}


def run():
    opening_ids = {}
    for opening in OPENINGS:
        batch = "A" if "Batch A" in opening["title"] else "B"
        print(f"\nCreating opening: {opening['title']}")
        r = requests.post(f"{BASE}/openings", headers=HEADERS, json=opening)
        r.raise_for_status()
        oid = r.json()["opening_id"]
        opening_ids[batch] = oid
        print(f"  → ID: {oid}")

    submitted = []
    print(f"\nSubmitting {len(CANDIDATES)} candidates...")
    for i, raw in enumerate(CANDIDATES, 1):
        c = {k: v for k, v in raw.items() if not k.startswith("_")}
        batch = raw["_batch"]
        c["opening_id"] = opening_ids[batch]
        print(f"  [{i:02d}/18] {c['name']:<20}", end=" ")
        r = requests.post(f"{BASE}/submit", json=c)
        if r.status_code in (200, 201):
            d = r.json()
            print(f"score={d.get('score',0):3d}  eligible={str(d.get('eligible','')):<5}  status={d.get('status','')}")
            submitted.append((d.get("row_id"), c["name"], d.get("status")))
        else:
            print(f"ERROR {r.status_code}: {r.text[:80]}")
        time.sleep(DELAY)

    print(f"\nPatching statuses for realistic demo dashboard...")
    for row_id, name, current_status in submitted:
        if not row_id:
            continue
        target = STATUS_MAP.get(name)
        if target and target != current_status:
            print(f"  {name:<20} → {target}")
            r = requests.patch(
                f"{BASE}/candidates/{row_id}/status",
                headers=HEADERS,
                json={"status": target, "changed_by": "HR Admin", "note": "Demo data"},
            )
            if r.status_code not in (200, 201):
                print(f"    WARN: {r.status_code} {r.text[:60]}")
            time.sleep(0.3)

    print(f"\n✅ Done — 2 openings, 18 candidates seeded.")
    print(f"   Dashboard: {BASE}/hr")
    for batch, oid in opening_ids.items():
        print(f"   Opening {batch}: {BASE}/hr/opening/{oid}")


if __name__ == "__main__":
    run()
