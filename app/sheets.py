"""
Cogito Tech — Google Sheets Storage Layer

Sheet structure (one Google Spreadsheet, multiple tabs):
  - Candidates      : one row per applicant
  - Openings        : job openings config
  - Audit_Log       : every HR action
  - Score_Breakdown : per-criterion scores

All sheet IDs are read from .env / environment variables.
"""

import os
import json
import uuid
import time
from datetime import datetime
from typing import Optional

import gspread
from gspread.exceptions import APIError
from google.oauth2.service_account import Credentials
from dotenv import load_dotenv

load_dotenv()

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SPREADSHEET_ID   = os.getenv("SPREADSHEET_ID", "")
CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials/service_account.json")

_gc_client = None
_openings_cache: Optional[list] = None
_openings_cache_ts: float = 0
_candidates_cache: Optional[list] = None
_candidates_cache_ts: float = 0
_CACHE_TTL = 30  # seconds


def _client() -> gspread.Client:
    global _gc_client
    if _gc_client is None:
        creds = Credentials.from_service_account_file(CREDENTIALS_FILE, scopes=SCOPES)
        _gc_client = gspread.Client(auth=creds)
    return _gc_client


def _spreadsheet():
    return _client().open_by_key(SPREADSHEET_ID)


def _sheet(name: str) -> gspread.Worksheet:
    return _spreadsheet().worksheet(name)


def _now():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def _retry(fn, retries=3, backoff=5):
    """Retry a Sheets API call on 429 rate-limit errors."""
    for attempt in range(retries):
        try:
            return fn()
        except APIError as e:
            if e.response.status_code == 429 and attempt < retries - 1:
                wait = backoff * (attempt + 1)
                print(f"[SHEETS] Rate limit hit, retrying in {wait}s...")
                time.sleep(wait)
            else:
                raise


# ── Column definitions (order matters — matches sheet header row) ──────────────

CANDIDATES_HEADERS = [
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
    "status", "status_note",
    "override_reason",
    "applied_at", "last_updated",
]

OPENINGS_HEADERS = [
    "opening_id", "title", "shift_type", "joining_deadline",
    "location", "positions", "pf_enabled", "description",
    "created_by", "created_at", "status",
]

AUDIT_HEADERS = [
    "audit_id", "candidate_row_id", "action", "actor",
    "timestamp", "details_json",
]

BREAKDOWN_HEADERS = [
    "row_id", "name",
    "education_score", "location_score", "computer_score",
    "sunday_score", "excel_score", "diploma_score", "night_score",
    "system_score", "hr_adjustment", "final_score",
    "applied_at",
]


def _ensure_headers(ws: gspread.Worksheet, headers: list):
    """Write header row if sheet is empty."""
    existing = ws.row_values(1)
    if not existing:
        ws.append_row(headers, value_input_option="RAW")


def _get_sheet_safe(name: str) -> gspread.Worksheet:
    ss = _spreadsheet()
    try:
        ws = ss.worksheet(name)
    except gspread.WorksheetNotFound:
        ws = ss.add_worksheet(title=name, rows=1000, cols=50)
    return ws


# ── Openings ───────────────────────────────────────────────────────────────────

def create_opening(data: dict) -> dict:
    ws = _get_sheet_safe("Openings")
    _ensure_headers(ws, OPENINGS_HEADERS)

    opening = {
        "opening_id": str(uuid.uuid4())[:8],
        "title": data["title"],
        "shift_type": data["shift_type"],
        "joining_deadline": data["joining_deadline"],
        "location": data.get("location", "Noida"),
        "positions": data.get("positions", 1),
        "pf_enabled": data.get("pf_enabled", False),
        "description": data.get("description", ""),
        "created_by": data["created_by"],
        "created_at": _now(),
        "status": "Open",
    }
    ws.append_row([opening[h] for h in OPENINGS_HEADERS], value_input_option="RAW")
    _invalidate_openings_cache()
    return opening


def get_all_openings() -> list:
    global _openings_cache, _openings_cache_ts
    if _openings_cache is not None and (time.time() - _openings_cache_ts) < _CACHE_TTL:
        return _openings_cache
    ws = _get_sheet_safe("Openings")
    _ensure_headers(ws, OPENINGS_HEADERS)
    records = _retry(lambda: ws.get_all_records())
    _openings_cache = records
    _openings_cache_ts = time.time()
    return records


def _invalidate_openings_cache():
    global _openings_cache
    _openings_cache = None


def _invalidate_candidates_cache():
    global _candidates_cache
    _candidates_cache = None


def _all_candidates_cached() -> list:
    """Load ALL candidates once, cache for TTL seconds."""
    global _candidates_cache, _candidates_cache_ts
    if _candidates_cache is not None and (time.time() - _candidates_cache_ts) < _CACHE_TTL:
        return _candidates_cache
    ws = _get_sheet_safe("Candidates")
    _ensure_headers(ws, CANDIDATES_HEADERS)
    records = _retry(lambda: ws.get_all_records())
    _candidates_cache = records
    _candidates_cache_ts = time.time()
    return records


def get_opening_by_id(opening_id: str) -> Optional[dict]:
    for o in get_all_openings():
        if str(o.get("opening_id")) == str(opening_id):
            return o
    return None


def update_opening(opening_id: str, updates: dict):
    ws = _get_sheet_safe("Openings")
    records = ws.get_all_records()
    headers = ws.row_values(1)
    for i, rec in enumerate(records, start=2):
        if str(rec.get("opening_id")) == str(opening_id):
            for col_name, value in updates.items():
                if col_name in headers:
                    col_idx = headers.index(col_name) + 1
                    ws.update_cell(i, col_idx, value)
            _invalidate_openings_cache()
            return
    raise ValueError(f"opening_id {opening_id} not found")


# ── Candidates ─────────────────────────────────────────────────────────────────

def append_candidate_row(data: dict, opening: dict, score: dict, flags: list) -> str:
    ws = _get_sheet_safe("Candidates")
    _ensure_headers(ws, CANDIDATES_HEADERS)

    row_id = str(uuid.uuid4())[:12]
    bd = score.get("breakdown", {})
    flag_codes = "|".join(f["code"] for f in flags)
    warn_count = sum(1 for f in flags if f["type"] == "WARNING")

    row = {
        "row_id": row_id,
        "opening_id": opening.get("opening_id", ""),
        "opening_title": opening.get("title", ""),
        "name": data.get("name", ""),
        "phone": data.get("phone", ""),
        "email": data.get("email", ""),
        "dob": data.get("dob", ""),
        "gender": data.get("gender", ""),
        "current_city": data.get("current_city", ""),
        "current_state": data.get("current_state", ""),
        "locality": data.get("locality", ""),
        "family_in_ncr": str(data.get("family_in_ncr", False)),
        "family_city": data.get("family_city", ""),
        "education_level": data.get("education_level", ""),
        "has_diploma": str(data.get("has_diploma_or_certification", False)),
        "diploma_details": data.get("diploma_details", ""),
        "computer_skill_level": data.get("computer_skill_level", ""),
        "excel_skill_level": data.get("excel_skill_level", "none"),
        "has_ongoing_degree": str(data.get("has_ongoing_degree", False)),
        "degree_exam_mode": data.get("degree_exam_mode", ""),
        "notice_period_days": data.get("notice_period_days", 0),
        "comfortable_rotating_sundays": str(data.get("comfortable_rotating_sundays", False)),
        "comfortable_night_shift": str(data.get("comfortable_night_shift", "")),
        "pf_deduction_preference": data.get("pf_deduction_preference", "no"),
        "system_score": score.get("system_score", 0),
        "hr_adjustment": 0,
        "final_score": score.get("final_score", 0),
        "location_category": score.get("location_category", ""),
        "eligible": str(score.get("eligible", False)),
        "reject_type": score.get("reject_type", ""),
        "reject_reason": score.get("reject_reason", ""),
        "flags_raw": flag_codes,
        "flags_count": len(flags),
        "warning_count": warn_count,
        "status": "Auto-Rejected" if not score.get("eligible") else "New",
        "status_note": "",
        "override_reason": "",
        "applied_at": _now(),
        "last_updated": _now(),
    }

    ws.append_row([row[h] for h in CANDIDATES_HEADERS], value_input_option="RAW")
    _invalidate_candidates_cache()

    _append_breakdown_row(row_id, data.get("name", ""), score)
    return row_id


def _append_breakdown_row(row_id, name, score):
    ws = _get_sheet_safe("Score_Breakdown")
    _ensure_headers(ws, BREAKDOWN_HEADERS)
    bd = score.get("breakdown", {})
    ws.append_row([
        row_id, name,
        bd.get("education", {}).get("score", 0),
        bd.get("location", {}).get("score", 0),
        bd.get("computer_skills", {}).get("score", 0),
        bd.get("rotating_sundays", {}).get("score", 0),
        bd.get("excel_skills", {}).get("score", 0),
        bd.get("diploma_bonus", {}).get("score", 0),
        bd.get("night_shift", {}).get("score", 0),
        score.get("system_score", 0),
        0,
        score.get("final_score", 0),
        _now(),
    ], value_input_option="RAW")


def get_all_candidates(opening_id: str = None) -> list:
    records = _all_candidates_cached()
    if opening_id:
        records = [r for r in records if str(r.get("opening_id")) == str(opening_id)]
    return sorted(records, key=lambda r: int(r.get("final_score", 0) or 0), reverse=True)


def get_candidate_by_id(row_id: str) -> Optional[dict]:
    for c in _all_candidates_cached():
        if str(c.get("row_id")) == str(row_id):
            return c
    return None


def update_candidate_row(row_id: str, updates: dict):
    ws = _get_sheet_safe("Candidates")
    records = ws.get_all_records()
    headers = ws.row_values(1)

    for i, rec in enumerate(records, start=2):  # row 1 = headers
        if str(rec.get("row_id")) == str(row_id):
            updates["last_updated"] = _now()
            for col_name, value in updates.items():
                if col_name in headers:
                    col_idx = headers.index(col_name) + 1
                    ws.update_cell(i, col_idx, value)
            _invalidate_candidates_cache()
            return
    raise ValueError(f"row_id {row_id} not found")


# ── Audit Log ──────────────────────────────────────────────────────────────────

def append_audit_row(candidate_row_id: str, action: str, actor: str, details: dict):
    ws = _get_sheet_safe("Audit_Log")
    _ensure_headers(ws, AUDIT_HEADERS)
    ws.append_row([
        str(uuid.uuid4())[:8],
        candidate_row_id,
        action,
        actor,
        _now(),
        json.dumps(details),
    ], value_input_option="RAW")
