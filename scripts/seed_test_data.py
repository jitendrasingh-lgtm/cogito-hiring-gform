"""
scripts/seed_test_data.py
────────────────────────────────────────────────────────────
Creates one test opening and submits 12 diverse candidate
profiles covering all scoring paths, flag types, and
rejection scenarios.

Usage:
    python scripts/seed_test_data.py
"""

import os
import sys
import json
import time
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv()

import requests

BASE   = os.getenv("API_BASE_URL", "http://localhost:8000")
DELAY  = 0.8   # seconds between API calls (avoid Sheets rate limit)


CANDIDATES = [
    {
        "name": "Priya Sharma",
        "phone": "9876543201",
        "email": "priya@example.com",
        "gender": "Female",
        "dob": "1999-05-14",
        "current_city": "Noida",
        "current_state": "Uttar Pradesh",
        "locality": "Sector 62",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": True,
        "diploma_details": "NIELIT O Level",
        "computer_skill_level": "confident",
        "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
    },
    {
        "name": "Rahul Verma",
        "phone": "9876543202",
        "email": "rahul@example.com",
        "gender": "Male",
        "current_city": "Delhi",
        "current_state": "Delhi",
        "locality": "Dwarka",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": False,
        "computer_skill_level": "confident",
        "excel_skill_level": "basic",
        "has_ongoing_degree": False,
        "notice_period_days": 7,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
    },
    {
        "name": "Sunita Devi",
        "phone": "9876543203",
        "gender": "Female",
        "current_city": "Najafgarh",
        "current_state": "Delhi",
        "locality": "Najafgarh",
        "family_in_ncr": True,
        "education_level": "12th",
        "computer_skill_level": "basic",
        "excel_skill_level": "none",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
    },
    {
        "name": "Amit Kumar",
        "phone": "9876543204",
        "gender": "Male",
        "current_city": "Patna",
        "current_state": "Bihar",
        "locality": "Boring Road",
        "family_in_ncr": False,
        "education_level": "12th",
        "computer_skill_level": "basic",
        "excel_skill_level": "none",
        "has_ongoing_degree": True,
        "degree_exam_mode": "online",
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
    },
    {
        "name": "Anjali Singh",
        "phone": "9876543205",
        "gender": "Female",
        "current_city": "Muzaffarpur",
        "current_state": "Bihar",
        "locality": "Station Road",
        "family_in_ncr": True,
        "family_city": "Noida",
        "education_level": "graduate",
        "has_diploma_or_certification": True,
        "diploma_details": "Diploma in Computer Science",
        "computer_skill_level": "confident",
        "excel_skill_level": "basic",
        "has_ongoing_degree": False,
        "notice_period_days": 10,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": True,
        "pf_deduction_preference": "yes",
    },
    {
        "name": "Deepak Tiwari",
        "phone": "9876543206",
        "gender": "Male",
        "current_city": "Ghaziabad",
        "current_state": "Uttar Pradesh",
        "locality": "Indirapuram",
        "family_in_ncr": True,
        "education_level": "12th",
        "computer_skill_level": "basic",
        "excel_skill_level": "basic",
        "has_ongoing_degree": True,
        "degree_exam_mode": "offline",
        "notice_period_days": 0,
        "comfortable_rotating_sundays": False,
        "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
    },
    {
        "name": "Meena Yadav",
        "phone": "9876543207",
        "gender": "Female",
        "current_city": "Faridabad",
        "current_state": "Haryana",
        "locality": "Sector 15",
        "family_in_ncr": True,
        "education_level": "10th",
        "computer_skill_level": "basic",
        "excel_skill_level": "none",
        "has_ongoing_degree": False,
        "notice_period_days": 5,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
    },
    {
        "name": "Ravi Shankar",
        "phone": "9876543208",
        "gender": "Male",
        "current_city": "Noida",
        "current_state": "Uttar Pradesh",
        "locality": "Tilokpuri",
        "family_in_ncr": True,
        "education_level": "graduate",
        "computer_skill_level": "confident",
        "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
    },
    # Hard reject: no computer skills
    {
        "name": "Kavita Mishra",
        "phone": "9876543209",
        "gender": "Female",
        "current_city": "Lucknow",
        "current_state": "Uttar Pradesh",
        "locality": "Hazratganj",
        "family_in_ncr": False,
        "education_level": "12th",
        "computer_skill_level": "none",
        "excel_skill_level": "none",
        "has_ongoing_degree": False,
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": False,
        "pf_deduction_preference": "no",
    },
    # Hard reject: notice period too long
    {
        "name": "Suresh Pandey",
        "phone": "9876543210",
        "gender": "Male",
        "current_city": "Delhi",
        "current_state": "Delhi",
        "locality": "Rohini",
        "family_in_ncr": True,
        "education_level": "graduate",
        "computer_skill_level": "confident",
        "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 90,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
    },
    {
        "name": "Pooja Gupta",
        "phone": "9876543211",
        "gender": "Female",
        "current_city": "Gurugram",
        "current_state": "Haryana",
        "locality": "DLF Phase 2",
        "family_in_ncr": True,
        "education_level": "graduate",
        "has_diploma_or_certification": True,
        "diploma_details": "Tally Certification",
        "computer_skill_level": "confident",
        "excel_skill_level": "proficient",
        "has_ongoing_degree": False,
        "notice_period_days": 14,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
    },
    {
        "name": "Arjun Thakur",
        "phone": "9876543212",
        "gender": "Male",
        "current_city": "Ranchi",
        "current_state": "Jharkhand",
        "locality": "Doranda",
        "family_in_ncr": False,
        "education_level": "12th",
        "computer_skill_level": "basic",
        "excel_skill_level": "none",
        "has_ongoing_degree": True,
        "degree_exam_mode": "online",
        "notice_period_days": 0,
        "comfortable_rotating_sundays": True,
        "comfortable_night_shift": True,
        "pf_deduction_preference": "no",
    },
]


def seed():
    # 1. Create opening
    from datetime import date, timedelta
    deadline = (date.today() + timedelta(days=20)).strftime("%Y-%m-%d")

    print("Creating test opening ...")
    resp = requests.post(f"{BASE}/openings", json={
        "title":            "Data Labelling Associate (Test Batch)",
        "shift_type":       "day",
        "joining_deadline": deadline,
        "location":         "Noida",
        "positions":        5,
        "pf_enabled":       False,
        "description":      "Test opening created by seed script.",
        "created_by":       "HR Admin",
    })
    resp.raise_for_status()
    opening    = resp.json()
    opening_id = opening["opening_id"]
    print(f"  Opening ID: {opening_id}  (deadline: {deadline})\n")

    # 2. Submit candidates
    results = []
    for i, c in enumerate(CANDIDATES, 1):
        c["opening_id"] = opening_id
        print(f"  [{i:02d}/{len(CANDIDATES)}] Submitting: {c['name']} ...", end=" ")
        r = requests.post(f"{BASE}/submit", json=c)
        if r.status_code in (200, 201):
            data = r.json()
            print(f"score={data.get('score', 0):3d}  eligible={str(data.get('eligible','')):<5}  flags={data.get('flags', [])}")
            results.append(data)
        else:
            print(f"ERROR {r.status_code}: {r.text}")
        time.sleep(DELAY)

    print(f"\n✅ Seeded {len(CANDIDATES)} candidates for opening {opening_id}")
    print(f"\nNow run:")
    print(f"  python scripts/export_to_excel.py {opening_id}")
    print(f"  curl {BASE}/reports/opening/{opening_id} | python -m json.tool")

    return opening_id


if __name__ == "__main__":
    seed()
