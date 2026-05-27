# Cogito Tech Hiring Platform

**Google Forms → FastAPI → Google Sheets**
Automated candidate scoring, flag generation, HR overrides, audit trail, and Excel export.

---

## Architecture

```
Candidate fills Google Form
         │
         ▼
Google Apps Script (onFormSubmit trigger)
         │  POST /submit  (JSON payload)
         ▼
FastAPI Backend
  ├─ scoring.py       → Weighted score (hard gates + 7 criteria)
  ├─ flags.py         → Flags, warnings, escalation triggers
  ├─ sheets.py        → Read / write Google Sheets
  ├─ reports.py       → Pipeline reports
  └─ notifications.py → Email alerts to HR roles
         │
         ▼
Google Sheets (4 tabs)
  ├─ Candidates       → Ranked by final score, all fields + flags
  ├─ Openings         → Job openings config
  ├─ Score_Breakdown  → Per-criterion scores per candidate
  └─ Audit_Log        → Every HR action, timestamped
         │
         ▼
Excel Export (scripts/export_to_excel.py)
  ├─ Sheet 1: Ranked Candidates (colour-coded)
  ├─ Sheet 2: Score Breakdown + Bar Chart
  ├─ Sheet 3: Audit Log
  └─ Sheet 4: Summary Report
```

---

## Scoring System

### Hard Gates (instant rejection, no score calculated)

| Gate | Condition | Reject Code |

|---|---|---|
| Computer Skills | Level = "none" | `NO_COMPUTER_SKILLS` |
| Notice Period | Notice days > days until deadline | `NOTICE_PERIOD_EXCEEDED` |

### Weighted Criteria (100 pts base)

| Criterion | Max Pts | Sub-scoring |
|---|---|---|
| Education | 25 | Graduate=25, 12th=17, 10th=10 |
| Location | 20 | NCR/Noida=20, Nearby=14, Distant=4, Distant+family NCR=20 |
| Computer Skills | 20 | Confident=20, Basic=12, None=0 (gate) |
| Rotating Sundays | 15 | Comfortable=15, No=0 |
| Excel Skills | 10 | Proficient=10, Basic=5, None=0 |
| Diploma Bonus | 5 | Yes=5, No=0 |
| Night Shift *(conditional)* | 10 | Only shown for night/rotational openings |

### Flag Types

| Type | Icon | Meaning |
|---|---|---|
| `HARD_REJECT` | 🚫 | Auto-rejected, no score |
| `WARNING` | ⚠️ | HR must review before proceeding |
| `INFO` | ℹ️ | Useful context, no action needed |
| `ESCALATE` | 🔺 | 2+ warnings → auto-escalate to senior HR |

### Flag Codes

| Code | Trigger | Escalate To |
|---|---|---|
| `BG_CHECK_REQUIRED` | Lives in Najafgarh, Tilokpuri, etc. | recruiter |
| `LOCATION_RISK` | Distant state, family NOT in NCR | recruiter |
| `LOCATION_OVERRIDE_APPLIED` | Distant state but family in NCR | — (info) |
| `DEGREE_OFFLINE_EXAMS` | Ongoing degree with offline exams | recruiter |
| `DEGREE_ONLINE_EXAMS` | Ongoing degree, online only | — (info) |
| `SUNDAY_SCHEDULE_CONFLICT` | Not comfortable with rotating Sundays | recruiter |
| `PF_DEDUCTION_REQUESTED` | Wants PF (check employer policy) | — (info) |
| `BONUS_QUALIFICATION` | Has diploma/certification | — (info) |
| `DEGREE_FLEXIBLE_CANDIDATE` | Night shift + ongoing degree — OK | — (info) |
| `MULTIPLE_WARNINGS` | 2+ warning flags | senior_hr |

---

## Setup Guide

### Step 1 — Python environment

```bash
cd cogito_gforms
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Step 2 — Google Cloud Service Account

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project (or use existing)
3. Enable these APIs:
   - **Google Sheets API**
   - **Google Drive API**
4. Go to **IAM & Admin → Service Accounts → Create Service Account**
5. Name it `cogito-hiring`, click Create
6. Skip role assignment, click Done
7. Click the service account → **Keys → Add Key → JSON**
8. Download the JSON → save as `credentials/service_account.json`

### Step 3 — Google Spreadsheet

1. Create a new Google Spreadsheet at [sheets.new](https://sheets.new)
2. Copy the ID from the URL:
   `https://docs.google.com/spreadsheets/d/**SPREADSHEET_ID**/edit`
3. Share the spreadsheet with your service account email
   (found in the JSON as `"client_email"`)
   — give it **Editor** permission

### Step 4 — Configure .env

```bash
cp .env.example .env
```

Edit `.env`:
```
SPREADSHEET_ID=your_spreadsheet_id_here
GOOGLE_CREDENTIALS_FILE=credentials/service_account.json
SMTP_USER=your_gmail@gmail.com
SMTP_PASSWORD=your_16_char_app_password
EMAIL_RECRUITER=recruiter@cogito.com
EMAIL_SENIOR_HR=senior_hr@cogito.com
EMAIL_HIRING_MANAGER=manager@cogito.com
```

> **Gmail App Password**: Go to Google Account → Security → 2-Step Verification → App passwords → Generate one for "Mail"

### Step 5 — Initialise Google Sheets tabs

```bash
python scripts/setup_sheets.py
```

Expected output:
```
  Setting up sheet: Candidates ... created ✓
  Setting up sheet: Openings ... created ✓
  Setting up sheet: Audit_Log ... created ✓
  Setting up sheet: Score_Breakdown ... created ✓
✅ Spreadsheet ready: https://docs.google.com/spreadsheets/d/...
```

### Step 6 — Run the API

```bash
uvicorn app.main:app --reload --port 8000
```

API docs available at: [http://localhost:8000/docs](http://localhost:8000/docs)

### Step 7 — Create your first Opening

```bash
curl -X POST http://localhost:8000/openings \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Data Labelling Associate",
    "shift_type": "day",
    "joining_deadline": "2025-07-15",
    "location": "Noida",
    "positions": 5,
    "created_by": "HR Admin"
  }'
```

Note the `opening_id` in the response (e.g. `"abc12345"`).

### Step 8 — Google Form Setup

1. Create a new Google Form at [forms.new](https://forms.new)
2. Add questions with **exact titles** matching the `FIELD_MAP` in `scripts/google_apps_script.js`:

| Question Title | Type | Options |
|---|---|---|
| Full Name | Short answer | — |
| Phone Number | Short answer | — |
| Email Address | Short answer | — |
| Date of Birth (DD-MM-YYYY) | Short answer | — |
| Gender | Multiple choice | Male / Female / Other / Prefer not to say |
| Current City | Short answer | — |
| Current State | Dropdown | All Indian states |
| Locality / Area | Short answer | — |
| Does your family live in Delhi NCR? | Multiple choice | Yes, family is in Delhi NCR / No, family is in home state |
| Family City (if NCR) | Short answer | — |
| Highest Education Level | Multiple choice | 10th Pass / 12th Pass / Graduate (Any Stream) |
| Do you have a Diploma or Certification? | Multiple choice | Yes / No |
| Diploma / Certification Details | Short answer | — |
| Computer Skills Level | Multiple choice | No computer skills / Basic (can use browser, email) / Confident (MS Office, data entry) |
| Excel / Spreadsheet Skills | Multiple choice | No experience / Basic (can open/edit files) / Proficient (formulas, filters) |
| Are you currently pursuing a degree? | Multiple choice | Yes (Distance / Correspondence) / No |
| Exam Mode (if pursuing degree) | Multiple choice | Online exams / Offline / Centre-based exams |
| Notice Period (in days) | Short answer | — |
| Comfortable with Rotating Sundays? | Multiple choice | Yes, I'm comfortable / No, I need fixed Sundays |
| Comfortable with Night Shifts? | Multiple choice | Yes, I'm comfortable / No, I prefer day shifts only |
| PF Deduction Preference | Multiple choice | No PF deduction preferred / I want PF deduction |

3. Open **⋮ → Script editor**
4. Paste the full contents of `scripts/google_apps_script.js`
5. Update the config at the top:
   ```javascript
   var FASTAPI_URL = "https://your-server.com";  // or ngrok URL for local testing
   var OPENING_ID  = "abc12345";                  // from step 7
   ```
6. Save → **Triggers (clock icon) → Add Trigger**:
   - Function: `onFormSubmit`
   - Event source: From form
   - Event type: On form submit
7. Click Save, grant permissions

### Step 9 — Test locally with ngrok

To test form submissions locally before deploying:
```bash
# In terminal 1
uvicorn app.main:app --reload --port 8000

# In terminal 2
ngrok http 8000
# Copy the https URL → paste as FASTAPI_URL in Apps Script
```

---

## HR API Reference

All endpoints are available at `/docs` when the server is running.

### Submit a candidate (called by Apps Script)
```
POST /submit
Body: CandidateSubmission JSON
```

### List candidates (ranked)
```
GET /candidates
GET /candidates?opening_id=abc12345
GET /candidates?status=Shortlisted
```

### Update candidate status
```
PATCH /candidates/{row_id}/status
Body: { "status": "Shortlisted", "changed_by": "Rekha", "note": "Strong profile" }

Valid statuses: New | Shortlisted | Rejected | On Hold | Hired | Background Check
```

### Override score (with audit trail)
```
POST /candidates/{row_id}/override
Body: { "adjustment": 5, "reason": "Has relevant data entry experience", "overridden_by": "Rekha" }
```
> Overrides > ±15 points auto-alert senior HR via email.

### Get full report for an opening
```
GET /reports/opening/{opening_id}
```

### Get stale candidates (no action in N days)
```
GET /reports/stale?days=7
```

### Get pipeline triggers
```
GET /reports/pipeline-triggers/{opening_id}
```

---

## Scripts

### Seed test data (12 candidates, covers all edge cases)
```bash
python scripts/seed_test_data.py
```

### Export full Excel report
```bash
python scripts/export_to_excel.py <opening_id>
python scripts/export_to_excel.py abc12345 exports/my_report.xlsx
```

Excel report contains 4 sheets:
- **Ranked Candidates** — colour-coded (green=hired, red=rejected, yellow=flagged)
- **Score Breakdown** — per-criterion with bar chart
- **Audit Log** — every action with actor + timestamp
- **Summary Report** — dashboard view with pending actions

---

## Project Structure

```
cogito_gforms/
├── app/
│   ├── __init__.py
│   ├── main.py          ← FastAPI app, all routes
│   ├── models.py        ← Pydantic request models
│   ├── scoring.py       ← Weighted scoring engine
│   ├── flags.py         ← Flag + trigger generation
│   ├── sheets.py        ← Google Sheets read/write
│   ├── reports.py       ← Report builder
│   └── notifications.py ← SMTP email alerts
├── scripts/
│   ├── google_apps_script.js  ← Paste into Google Form Script Editor
│   ├── setup_sheets.py        ← One-time sheet initialisation
│   ├── seed_test_data.py      ← Create test opening + 12 candidates
│   └── export_to_excel.py     ← Export .xlsx report
├── credentials/
│   └── service_account.json   ← (you add this — not in repo)
├── .env.example
├── .gitignore
└── requirements.txt
```

---

## Deployment (Production)

### Option A — Railway (simplest)
```bash
railway login
railway init
railway up
```
Add all `.env` values in Railway dashboard under Variables.
Upload `service_account.json` as a secret file or encode as base64 env var.

### Option B — EC2 / VPS
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2
```
Use nginx as reverse proxy. Use `supervisor` or `systemd` to keep it running.

### Option C — Docker
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `gspread.exceptions.SpreadsheetNotFound` | Check `SPREADSHEET_ID` in `.env` and that service account has Editor access |
| `google.auth.exceptions.DefaultCredentialsError` | Check `GOOGLE_CREDENTIALS_FILE` path |
| `Apps Script: FastAPI returned HTTP 422` | A field name in `FIELD_MAP` doesn't match the Pydantic model. Check console logs |
| Email alerts not sending | Verify `SMTP_USER`, `SMTP_PASSWORD` (must be App Password, not login password) |
| Score seems wrong | Run `GET /candidates/{row_id}` and check the `score_breakdown` field |
| Sheets writes are slow | Normal — gspread writes take 1-3s per row. Use batch imports for >50 candidates |
