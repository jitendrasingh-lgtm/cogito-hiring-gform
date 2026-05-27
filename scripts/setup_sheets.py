"""
scripts/setup_sheets.py
─────────────────────────────────────────────
Run ONCE after creating your Google Spreadsheet.
Creates all required tabs with correct headers and formatting.

Usage:
    python scripts/setup_sheets.py
"""

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv()

import gspread
from google.oauth2.service_account import Credentials
from gspread_formatting import (
    format_cell_range, CellFormat, TextFormat, Color,
    set_frozen, set_column_width
)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SPREADSHEET_ID   = os.getenv("SPREADSHEET_ID", "")
CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials/service_account.json")

# Sheet definitions: name → headers
SHEETS = {
    "Candidates": [
        "row_id", "opening_id", "opening_title",
        "name", "phone", "email", "dob", "gender",
        "current_city", "current_state", "locality",
        "family_in_ncr", "family_city",
        "education_level", "has_diploma", "diploma_details",
        "computer_skill_level", "excel_skill_level",
        "has_ongoing_degree", "degree_exam_mode",
        "notice_period_days",
        "comfortable_rotating_sundays", "comfortable_night_shift",
        "pf_deduction_preference",
        "system_score", "hr_adjustment", "final_score",
        "location_category", "eligible",
        "reject_type", "reject_reason",
        "flags_raw", "flags_count", "warning_count",
        "status", "status_note", "override_reason",
        "applied_at", "last_updated",
    ],
    "Openings": [
        "opening_id", "title", "shift_type", "joining_deadline",
        "location", "positions", "pf_enabled", "description",
        "created_by", "created_at", "status",
    ],
    "Audit_Log": [
        "audit_id", "candidate_row_id", "action", "actor",
        "timestamp", "details_json",
    ],
    "Score_Breakdown": [
        "row_id", "name",
        "education_score", "location_score", "computer_score",
        "sunday_score", "excel_score", "diploma_score", "night_score",
        "system_score", "hr_adjustment", "final_score",
        "applied_at",
    ],
}

HEADER_BG    = Color(0.102, 0.102, 0.180)   # #1a1a2e
HEADER_FG    = Color(1, 1, 1)
ALT_BG       = Color(0.965, 0.965, 0.965)


def setup():
    if not SPREADSHEET_ID:
        print("ERROR: SPREADSHEET_ID not set in .env")
        sys.exit(1)

    creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=SCOPES)
    gc    = gspread.Client(auth=creds)
    ss    = gc.open_by_key(SPREADSHEET_ID)

    existing = {ws.title for ws in ss.worksheets()}

    for sheet_name, headers in SHEETS.items():
        print(f"  Setting up sheet: {sheet_name} ...", end=" ")

        if sheet_name not in existing:
            ws = ss.add_worksheet(title=sheet_name, rows=2000, cols=len(headers) + 5)
            print("created", end=" ")
        else:
            ws = ss.worksheet(sheet_name)
            print("found", end=" ")

        # Write headers if empty
        first_row = ws.row_values(1)
        if not first_row:
            ws.append_row(headers, value_input_option="RAW")

        # Format header row
        try:
            header_fmt = CellFormat(
                backgroundColor=HEADER_BG,
                textFormat=TextFormat(bold=True, foregroundColor=HEADER_FG, fontSize=10),
            )
            format_cell_range(ws, "1:1", header_fmt)
            set_frozen(ws, rows=1)
        except Exception as e:
            print(f"(formatting skipped: {e})", end=" ")

        # Set reasonable column widths
        try:
            for i in range(1, len(headers) + 1):
                set_column_width(ws, chr(64 + i), 140)
            set_column_width(ws, "A", 100)   # row_id
            set_column_width(ws, "D", 180)   # name
        except Exception:
            pass

        print("✓")

    # Delete default "Sheet1" if present and empty
    try:
        sheet1 = ss.worksheet("Sheet1")
        if not sheet1.get_all_values():
            ss.del_worksheet(sheet1)
            print("  Deleted empty Sheet1")
    except Exception:
        pass

    print(f"\n✅ Spreadsheet ready: https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}")
    print("   Tabs created: " + ", ".join(SHEETS.keys()))


if __name__ == "__main__":
    setup()
