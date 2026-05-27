#!/usr/bin/env python3
"""
Send every email template to a test address for visual QA.
Usage:  python3 scripts/send_test_emails.py shivam.gupta@anolytics.in
        python3 scripts/send_test_emails.py  (uses EMAIL_RECRUITER from .env)
"""

import sys
import os

# Load .env from project root
from pathlib import Path
env_path = Path(__file__).parent.parent / ".env"
if env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(env_path)

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.email_service import (
    send_email,
    send_screening_pass_email,
    send_screening_fail_email,
    send_interview_result_email,
    send_hr_alert_email,
)
from app.retention import send_all_templates_to, RETENTION_TEMPLATES

RECIPIENT = sys.argv[1] if len(sys.argv) > 1 else os.getenv("EMAIL_RECRUITER", "")
if not RECIPIENT:
    print("ERROR: Pass email as argument or set EMAIL_RECRUITER in .env")
    sys.exit(1)

COMPANY = os.getenv("COMPANY_NAME", "Cogito Tech")
BASE_URL = os.getenv("INTERVIEW_BASE_URL", "https://cogito-hiring-production.up.railway.app")
TEST_NAME = "Shivam (Test)"

results = []

def send(label, subject, fn, *args):
    ok = fn(*args)
    status = "SENT" if ok else "FAIL"
    print(f"  [{status}] {label}: {subject}")
    results.append((label, subject, ok))


print(f"\n{'='*60}")
print(f"  Sending all email templates to: {RECIPIENT}")
print(f"  Total: 6 transactional + {len(RETENTION_TEMPLATES)} retention = "
      f"{6 + len(RETENTION_TEMPLATES)} emails")
print(f"{'='*60}\n")

# ── Transactional emails ─────────────────────────────────────────────────────
print("TRANSACTIONAL EMAILS:")
send("screening_pass", "Aapka Interview Link",
     send_screening_pass_email, RECIPIENT, TEST_NAME, f"{BASE_URL}/interview/test-xxx")

send("screening_fail", "Application Update",
     send_screening_fail_email, RECIPIENT, TEST_NAME)

send("interview_shortlist", "Interview Result — Shortlist",
     send_interview_result_email, RECIPIENT, TEST_NAME, "Shortlist",
     "Aapne bahut achha interview diya — hum aapko jald hi contact karenge.")

send("interview_review", "Interview Result — Review",
     send_interview_result_email, RECIPIENT, TEST_NAME, "Review",
     "Aapka interview detailed review mein hai — 2-3 working days mein update milega.")

send("interview_reject", "Interview Result — Not Selected",
     send_interview_result_email, RECIPIENT, TEST_NAME, "Reject", "")

send("hr_alert", "[HR Internal] Candidate Review Required",
     send_hr_alert_email,
     f"[{COMPANY}] TEST — HR Alert",
     f"Candidate: {TEST_NAME}\nEmail: {RECIPIENT}\nScore: 72\nFlags: LOCATION_RISK\n\nTest alert.")

# ── All 16 retention templates ───────────────────────────────────────────────
print(f"\nRETENTION EMAILS ({len(RETENTION_TEMPLATES)} templates):")
retention_results = send_all_templates_to(RECIPIENT, TEST_NAME)
for r in retention_results:
    status = "SENT" if r["sent"] else "FAIL"
    print(f"  [{status}] {r['key']}: {r['subject']}")
    results.append((f"retention_{r['key']}", r["subject"], r["sent"]))

# ── Summary ──────────────────────────────────────────────────────────────────
sent = sum(1 for _, _, ok in results if ok)
failed = len(results) - sent
print(f"\n{'='*60}")
print(f"  DONE: {sent} sent, {failed} failed — {len(results)} total")
if failed:
    print(f"\n  Failed emails:")
    for label, subj, ok in results:
        if not ok:
            print(f"    - {label}: {subj}")
print(f"{'='*60}\n")
