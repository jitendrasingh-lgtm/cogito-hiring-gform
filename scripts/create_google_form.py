"""
scripts/create_google_form.py
──────────────────────────────────────────────────────────────────
Creates the Cogito Tech candidate application Google Form automatically.
Run ONCE. The form ID is saved to .env and the HR dashboard uses it.

SETUP (one-time, ~3 minutes):
  1. Google Cloud Console → APIs & Services → Library
     → Search "Google Forms API" → Enable it
  2. APIs & Services → Credentials → + Create Credentials
     → OAuth 2.0 Client IDs → Desktop app → name it anything
     → Download JSON → save as: credentials/oauth_credentials.json
  3. python3 scripts/create_google_form.py
     (browser will open → sign in with your Google account → Allow)
  4. Done — form link appears in your HR dashboard automatically.
"""

import os
import sys
import json
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from dotenv import load_dotenv
load_dotenv()

from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES     = ["https://www.googleapis.com/auth/forms.body"]
OAUTH_FILE = os.getenv("OAUTH_CREDENTIALS_FILE", "credentials/oauth_credentials.json")
ENV_FILE   = ".env"


# ── Form question definitions ─────────────────────────────────────────────────

def _short(required=False):
    return {"textQuestion": {"paragraph": False}, "required": required}

def _radio(options, required=False):
    return {
        "choiceQuestion": {
            "type": "RADIO",
            "options": [{"value": v} for v in options],
        },
        "required": required,
    }

QUESTIONS = [
    # title, question_spec (None = section header text item)
    ("── Personal Information", None),
    ("Full Name",                       _short(required=True)),
    ("Phone Number",                    _short(required=True)),
    ("Email Address",                   _short()),
    ("Date of Birth (DD-MM-YYYY)",      _short()),
    ("Gender",                          _radio(["Male", "Female", "Other"])),

    ("── Location", None),
    ("Current City",                    _short(required=True)),
    ("Current State",                   _short(required=True)),
    ("Locality / Area",                 _short()),
    ("Does your family live in Delhi NCR?",
                                        _radio(["Yes, family is in Delhi NCR", "No"])),
    ("Family City (if NCR)",            _short()),

    ("── Education", None),
    ("Highest Education Level",         _radio(
        ["10th pass", "12th pass", "Graduate (any stream)"], required=True)),
    ("Do you have a Diploma or Certification?",
                                        _radio(["Yes", "No"])),
    ("Diploma / Certification Details", _short()),
    ("Are you currently pursuing a degree?",
                                        _radio(["Yes", "No"])),
    ("Exam Mode (if pursuing degree)",  _radio(
        ["Yes (distance / correspondence)", "Offline"])),

    ("── Skills", None),
    ("Computer Skills Level",           _radio([
        "No computer skills",
        "Basic (can use browser, email)",
        "Confident (MS Office, data entry)",
    ], required=True)),
    ("Excel / Spreadsheet Skills",      _radio([
        "No experience",
        "Basic (can open/edit files)",
        "Proficient (formulas, filters)",
    ])),

    ("── Availability", None),
    ("Notice Period (in days)",         _short()),
    ("Comfortable with Rotating Sundays?",
                                        _radio(["Yes, I'm comfortable", "No"])),
    ("Comfortable with Night Shifts?",  _radio(["Yes, I'm comfortable", "No"])),
    ("PF Deduction Preference",         _radio([
        "No PF deduction",
        "I want PF deduction",
    ])),

    # Hidden pre-fill field — HR sends pre-filled URL with this set per opening
    ("Opening ID",                      _short()),
]


def create_form(service):
    body = {"info": {"title": "Cogito Tech — Job Application",
                     "documentTitle": "Cogito Tech Job Application"}}
    return service.forms().create(body=body).execute()["formId"]


def add_questions(service, form_id):
    requests = []
    for idx, (title, spec) in enumerate(QUESTIONS):
        if spec is None:
            requests.append({"createItem": {
                "item": {"title": title, "textItem": {}},
                "location": {"index": idx},
            }})
        else:
            requests.append({"createItem": {
                "item": {
                    "title": title,
                    "questionItem": {"question": spec},
                },
                "location": {"index": idx},
            }})

    service.forms().batchUpdate(
        formId=form_id,
        body={"requests": requests},
    ).execute()

    # Fetch form back to get question IDs
    time.sleep(1)
    form = service.forms().get(formId=form_id).execute()
    q_ids = {}
    for item in form.get("items", []):
        if "questionItem" in item:
            q_ids[item["title"]] = item["questionItem"]["question"]["questionId"]
    return q_ids


def save_to_env(form_id, opening_entry_id):
    lines = []
    found_fid = found_eid = False

    if os.path.exists(ENV_FILE):
        with open(ENV_FILE) as f:
            for line in f:
                if line.startswith("GOOGLE_FORM_ID="):
                    lines.append(f"GOOGLE_FORM_ID={form_id}\n")
                    found_fid = True
                elif line.startswith("FORM_OPENING_ENTRY_ID="):
                    lines.append(f"FORM_OPENING_ENTRY_ID={opening_entry_id}\n")
                    found_eid = True
                else:
                    lines.append(line)

    if not found_fid:
        lines.append(f"\n# Google Forms integration\n")
        lines.append(f"GOOGLE_FORM_ID={form_id}\n")
    if not found_eid:
        lines.append(f"FORM_OPENING_ENTRY_ID={opening_entry_id}\n")

    with open(ENV_FILE, "w") as f:
        f.writelines(lines)


def main():
    if not os.path.exists(OAUTH_FILE):
        print(f"""
ERROR: OAuth credentials file not found at '{OAUTH_FILE}'

To create it:
  1. Go to console.cloud.google.com
  2. Select your project (cogito-hiring-demo)
  3. APIs & Services → Library → search "Google Forms API" → Enable
  4. APIs & Services → Credentials → + Create Credentials
     → OAuth 2.0 Client IDs → Application type: Desktop app
     → Name: anything → Create
  5. Click the download icon (↓) → save as: credentials/oauth_credentials.json
  6. Re-run: python3 scripts/create_google_form.py
""")
        sys.exit(1)

    print("Opening browser for Google authorization...")
    print("(Sign in with the Google account that owns your Cloud project)\n")
    flow = InstalledAppFlow.from_client_secrets_file(OAUTH_FILE, SCOPES)
    creds = flow.run_local_server(port=0, open_browser=True)

    service = build("forms", "v1", credentials=creds, cache_discovery=False)

    print("Creating Google Form...")
    form_id = create_form(service)
    print(f"  Form ID: {form_id}")

    print("Adding questions...")
    q_ids = add_questions(service, form_id)
    opening_entry_id = q_ids.get("Opening ID", "")
    print(f"  Opening ID entry: {opening_entry_id}")
    print(f"  Total questions: {len(q_ids)}")

    save_to_env(form_id, opening_entry_id)

    form_url    = f"https://docs.google.com/forms/d/{form_id}/edit"
    preview_url = f"https://docs.google.com/forms/d/{form_id}/viewform"

    print(f"""
✅  Google Form created and .env updated!

  Edit form  : {form_url}
  Preview    : {preview_url}

Next — add the Apps Script trigger (one-time, ~3 min):
  1. Open the edit link above
  2. Click ⋮ (three dots, top right) → Script editor
  3. Delete any existing code
  4. Paste the entire contents of: scripts/google_apps_script.js
  5. Update FASTAPI_URL at line 17 to your server's public URL
     (for local testing with ngrok: ngrok http 8000 → use the https URL)
  6. Save (Ctrl+S) → Triggers (clock icon) → + Add Trigger
     → onFormSubmit → On form submit → Save → grant permissions

That's it. HR dashboard now shows Google Forms links automatically.
""")


if __name__ == "__main__":
    main()
