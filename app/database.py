"""
Cogito Tech — SQLite Storage Layer (drop-in replacement for sheets.py)

Drop-in replacement for app/sheets.py.  All public function signatures are
identical so callers only need to change their import line.

DB_PATH defaults to "cogito.db" in the working directory; override with the
DATABASE_PATH environment variable.

Tables created automatically on first import:
  openings        – job openings
  candidates      – one row per applicant
  score_breakdown – per-criterion score detail
  audit_log       – every HR action
"""

import os
import json
import uuid
import sqlite3
from datetime import datetime
from typing import Optional

DB_PATH = os.getenv("DATABASE_PATH", "cogito.db")

# ── Column definitions (mirror sheets.py exactly) ─────────────────────────────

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
    "additional_info",
]

OPENINGS_HEADERS = [
    "opening_id", "title", "shift_type", "joining_deadline",
    "location", "positions", "pf_enabled", "description",
    "created_by", "created_at", "status", "job_type",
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

# ── Connection ─────────────────────────────────────────────────────────────────
# check_same_thread=False: FastAPI uses a thread pool; SQLite handles this
# safely when we create a connection per call (see _conn()).

def _conn() -> sqlite3.Connection:
    """Return a new connection with row-factory set to dict-like rows."""
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")   # better concurrent read performance
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _row_to_dict(row) -> dict:
    """Convert a sqlite3.Row (or None) to a plain Python dict."""
    if row is None:
        return None
    return dict(row)


def _now() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


# ── Schema bootstrap ───────────────────────────────────────────────────────────

def _init_db():
    """Create all tables if they don't exist.  Called once on import."""
    con = _conn()
    with con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS openings (
                opening_id       TEXT PRIMARY KEY,
                title            TEXT NOT NULL,
                shift_type       TEXT NOT NULL,
                joining_deadline TEXT NOT NULL,
                location         TEXT DEFAULT 'Noida',
                positions        INTEGER DEFAULT 1,
                pf_enabled       TEXT DEFAULT 'False',
                description      TEXT DEFAULT '',
                created_by       TEXT NOT NULL,
                created_at       TEXT NOT NULL,
                status           TEXT DEFAULT 'Open',
                job_type         TEXT DEFAULT 'general'
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS candidates (
                row_id                      TEXT PRIMARY KEY,
                opening_id                  TEXT,
                opening_title               TEXT,
                name                        TEXT,
                phone                       TEXT,
                email                       TEXT,
                dob                         TEXT,
                gender                      TEXT,
                current_city                TEXT,
                current_state               TEXT,
                locality                    TEXT,
                family_in_ncr               TEXT DEFAULT 'False',
                family_city                 TEXT,
                education_level             TEXT,
                has_diploma                 TEXT DEFAULT 'False',
                diploma_details             TEXT,
                computer_skill_level        TEXT,
                excel_skill_level           TEXT DEFAULT 'none',
                has_ongoing_degree          TEXT DEFAULT 'False',
                degree_exam_mode            TEXT,
                notice_period_days          INTEGER DEFAULT 0,
                comfortable_rotating_sundays TEXT DEFAULT 'False',
                comfortable_night_shift      TEXT,
                pf_deduction_preference     TEXT DEFAULT 'no',
                system_score                INTEGER DEFAULT 0,
                hr_adjustment               INTEGER DEFAULT 0,
                final_score                 INTEGER DEFAULT 0,
                location_category           TEXT,
                eligible                    TEXT DEFAULT 'False',
                reject_type                 TEXT,
                reject_reason               TEXT,
                flags_raw                   TEXT,
                flags_count                 INTEGER DEFAULT 0,
                warning_count               INTEGER DEFAULT 0,
                status                      TEXT DEFAULT 'New',
                status_note                 TEXT,
                override_reason             TEXT,
                applied_at                  TEXT,
                last_updated                TEXT,
                additional_info             TEXT DEFAULT ''
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS score_breakdown (
                row_id          TEXT PRIMARY KEY,
                name            TEXT,
                education_score INTEGER DEFAULT 0,
                location_score  INTEGER DEFAULT 0,
                computer_score  INTEGER DEFAULT 0,
                sunday_score    INTEGER DEFAULT 0,
                excel_score     INTEGER DEFAULT 0,
                diploma_score   INTEGER DEFAULT 0,
                night_score     INTEGER DEFAULT 0,
                system_score    INTEGER DEFAULT 0,
                hr_adjustment   INTEGER DEFAULT 0,
                final_score     INTEGER DEFAULT 0,
                applied_at      TEXT
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS audit_log (
                audit_id         TEXT PRIMARY KEY,
                candidate_row_id TEXT,
                action           TEXT,
                actor            TEXT,
                timestamp        TEXT,
                details_json     TEXT
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                username      TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name     TEXT NOT NULL,
                email         TEXT DEFAULT '',
                role          TEXT NOT NULL DEFAULT 'hr',
                is_active     INTEGER DEFAULT 1,
                created_by    TEXT DEFAULT 'system',
                created_at    TEXT NOT NULL
            )
        """)

        # Useful indexes for common query patterns
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_candidates_opening
            ON candidates (opening_id)
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_candidates_score
            ON candidates (final_score DESC)
        """)
        con.execute("""
            CREATE INDEX IF NOT EXISTS idx_audit_candidate
            ON audit_log (candidate_row_id)
        """)

        # Migrations for existing databases (safe to run repeatedly)
        for migration in [
            "ALTER TABLE openings ADD COLUMN job_type TEXT DEFAULT 'general'",
            "ALTER TABLE candidates ADD COLUMN additional_info TEXT DEFAULT ''",
            "ALTER TABLE openings ADD COLUMN interview_questions_json TEXT DEFAULT NULL",
            "ALTER TABLE openings ADD COLUMN screening_notes TEXT DEFAULT ''",
        ]:
            try:
                con.execute(migration)
            except Exception:
                pass  # Column already exists

    con.close()


# Bootstrap on import (same pattern as sheets.py's module-level setup)
_init_db()


# ── Openings ───────────────────────────────────────────────────────────────────

def create_opening(data: dict) -> dict:
    """Create a new job opening and return the full opening dict."""
    opening = {
        "opening_id":       str(uuid.uuid4())[:8],
        "title":            data["title"],
        "shift_type":       data["shift_type"],
        "joining_deadline": data["joining_deadline"],
        "location":         data.get("location", "Noida"),
        "positions":        data.get("positions", 1),
        "pf_enabled":       str(data.get("pf_enabled", False)),
        "description":      data.get("description", ""),
        "created_by":       data["created_by"],
        "created_at":       _now(),
        "status":           "Open",
        "job_type":         data.get("job_type", "general"),
    }
    con = _conn()
    with con:
        con.execute(
            f"INSERT INTO openings ({', '.join(OPENINGS_HEADERS)}) VALUES ({', '.join('?' * len(OPENINGS_HEADERS))})",
            [opening[h] for h in OPENINGS_HEADERS],
        )
    con.close()
    return opening


def get_all_openings() -> list:
    """Return all openings as a list of dicts."""
    con = _conn()
    rows = con.execute("SELECT * FROM openings").fetchall()
    con.close()
    return [_row_to_dict(r) for r in rows]


def get_opening_by_id(opening_id: str) -> Optional[dict]:
    """Return one opening dict, or None if not found."""
    con = _conn()
    row = con.execute(
        "SELECT * FROM openings WHERE opening_id = ?", (str(opening_id),)
    ).fetchone()
    con.close()
    return _row_to_dict(row)


def update_opening(opening_id: str, updates: dict):
    """Update named columns on an opening.  Raises ValueError if not found."""
    valid_cols = set(OPENINGS_HEADERS) - {"opening_id"}
    filtered = {k: v for k, v in updates.items() if k in valid_cols}
    if not filtered:
        return

    # Verify exists first (mirrors sheets.py contract)
    if not get_opening_by_id(opening_id):
        raise ValueError(f"opening_id {opening_id} not found")

    set_clause = ", ".join(f"{col} = ?" for col in filtered)
    values = list(filtered.values()) + [str(opening_id)]
    con = _conn()
    with con:
        con.execute(
            f"UPDATE openings SET {set_clause} WHERE opening_id = ?", values
        )
    con.close()


def delete_opening(opening_id: str):
    """Delete an opening by ID.  Raises ValueError if not found."""
    if not get_opening_by_id(opening_id):
        raise ValueError(f"opening_id {opening_id} not found")
    con = _conn()
    with con:
        con.execute("DELETE FROM openings WHERE opening_id = ?", (str(opening_id),))
    con.close()


# ── Candidates ─────────────────────────────────────────────────────────────────

def append_candidate_row(data: dict, opening: dict, score: dict, flags: list) -> str:
    """
    Persist a scored candidate and their score breakdown.
    Returns the new row_id (12-char UUID fragment).
    Mirrors sheets.py's append_candidate_row exactly.
    """
    row_id     = str(uuid.uuid4())[:12]
    bd         = score.get("breakdown", {})
    flag_codes = "|".join(f["code"] for f in flags)
    warn_count = sum(1 for f in flags if f["type"] == "WARNING")

    row = {
        "row_id":                        row_id,
        "opening_id":                    opening.get("opening_id", ""),
        "opening_title":                 opening.get("title", ""),
        "name":                          data.get("name", ""),
        "phone":                         data.get("phone", ""),
        "email":                         data.get("email", ""),
        "dob":                           data.get("dob", ""),
        "gender":                        data.get("gender", ""),
        "current_city":                  data.get("current_city", ""),
        "current_state":                 data.get("current_state", ""),
        "locality":                      data.get("locality", ""),
        "family_in_ncr":                 str(data.get("family_in_ncr", False)),
        "family_city":                   data.get("family_city", ""),
        "education_level":               data.get("education_level", ""),
        "has_diploma":                   str(data.get("has_diploma_or_certification", False)),
        "diploma_details":               data.get("diploma_details", ""),
        "computer_skill_level":          data.get("computer_skill_level", ""),
        "excel_skill_level":             data.get("excel_skill_level", "none"),
        "has_ongoing_degree":            str(data.get("has_ongoing_degree", False)),
        "degree_exam_mode":              data.get("degree_exam_mode", ""),
        "notice_period_days":            data.get("notice_period_days", 0),
        "comfortable_rotating_sundays":  str(data.get("comfortable_rotating_sundays", False)),
        "comfortable_night_shift":       str(data.get("comfortable_night_shift", "")),
        "pf_deduction_preference":       data.get("pf_deduction_preference", "no"),
        "system_score":                  score.get("system_score", 0),
        "hr_adjustment":                 0,
        "final_score":                   score.get("final_score", 0),
        "location_category":             score.get("location_category", ""),
        "eligible":                      str(score.get("eligible", False)),
        "reject_type":                   score.get("reject_type", ""),
        "reject_reason":                 score.get("reject_reason", ""),
        "flags_raw":                     flag_codes,
        "flags_count":                   len(flags),
        "warning_count":                 warn_count,
        "status":                        "Auto-Rejected" if not score.get("eligible") else "New",
        "status_note":                   "",
        "override_reason":               "",
        "applied_at":                    _now(),
        "last_updated":                  _now(),
        "additional_info":               data.get("additional_info", ""),
    }

    con = _conn()
    with con:
        con.execute(
            f"INSERT INTO candidates ({', '.join(CANDIDATES_HEADERS)}) VALUES ({', '.join('?' * len(CANDIDATES_HEADERS))})",
            [row[h] for h in CANDIDATES_HEADERS],
        )
    con.close()

    _append_breakdown_row(row_id, data.get("name", ""), score)
    return row_id


def _append_breakdown_row(row_id: str, name: str, score: dict):
    """Insert a score_breakdown record.  Called internally by append_candidate_row."""
    bd = score.get("breakdown", {})
    now = _now()
    con = _conn()
    with con:
        con.execute(
            f"INSERT OR REPLACE INTO score_breakdown ({', '.join(BREAKDOWN_HEADERS)}) VALUES ({', '.join('?' * len(BREAKDOWN_HEADERS))})",
            [
                row_id,
                name,
                bd.get("education",        {}).get("score", 0),
                bd.get("location",         {}).get("score", 0),
                bd.get("computer_skills",  {}).get("score", 0),
                bd.get("rotating_sundays", {}).get("score", 0),
                bd.get("excel_skills",     {}).get("score", 0),
                bd.get("diploma_bonus",    {}).get("score", 0),
                bd.get("night_shift",      {}).get("score", 0),
                score.get("system_score", 0),
                0,
                score.get("final_score", 0),
                now,
            ],
        )
    con.close()


def get_all_candidates(opening_id: str = None) -> list:
    """
    Return all candidates sorted by final_score DESC.
    If opening_id is provided, filter to that opening only.
    """
    con = _conn()
    if opening_id:
        rows = con.execute(
            "SELECT * FROM candidates WHERE opening_id = ? ORDER BY CAST(final_score AS INTEGER) DESC",
            (str(opening_id),),
        ).fetchall()
    else:
        rows = con.execute(
            "SELECT * FROM candidates ORDER BY CAST(final_score AS INTEGER) DESC"
        ).fetchall()
    con.close()
    return [_row_to_dict(r) for r in rows]


def get_candidate_by_id(row_id: str) -> Optional[dict]:
    """Return one candidate dict, or None if not found."""
    con = _conn()
    row = con.execute(
        "SELECT * FROM candidates WHERE row_id = ?", (str(row_id),)
    ).fetchone()
    con.close()
    return _row_to_dict(row)


def update_candidate_row(row_id: str, updates: dict):
    """
    Update named columns on a candidate row.
    Always stamps last_updated.
    Raises ValueError if row_id is not found (same contract as sheets.py).
    """
    if not get_candidate_by_id(row_id):
        raise ValueError(f"row_id {row_id} not found")

    valid_cols = set(CANDIDATES_HEADERS) - {"row_id"}
    filtered = {k: v for k, v in updates.items() if k in valid_cols}
    filtered["last_updated"] = _now()

    set_clause = ", ".join(f"{col} = ?" for col in filtered)
    values = list(filtered.values()) + [str(row_id)]
    con = _conn()
    with con:
        con.execute(
            f"UPDATE candidates SET {set_clause} WHERE row_id = ?", values
        )
    con.close()


# ── Audit Log ──────────────────────────────────────────────────────────────────

def append_audit_row(candidate_row_id: str, action: str, actor: str, details: dict):
    """Append one audit entry.  details will be JSON-serialised."""
    con = _conn()
    with con:
        con.execute(
            f"INSERT INTO audit_log ({', '.join(AUDIT_HEADERS)}) VALUES ({', '.join('?' * len(AUDIT_HEADERS))})",
            [
                str(uuid.uuid4())[:8],
                candidate_row_id,
                action,
                actor,
                _now(),
                json.dumps(details),
            ],
        )
    con.close()


# ── Score Breakdown (NEW — not in sheets.py) ───────────────────────────────────

def get_candidate_by_phone_and_opening(phone: str, opening_id: str) -> Optional[dict]:
    """Return an existing candidate with the same phone + opening_id, or None."""
    con = _conn()
    row = con.execute(
        "SELECT row_id FROM candidates WHERE phone = ? AND opening_id = ?",
        (str(phone), str(opening_id)),
    ).fetchone()
    con.close()
    return _row_to_dict(row)


def get_score_breakdown(row_id: str) -> Optional[dict]:
    """
    Return the score_breakdown record for a candidate, or None if not found.

    Returned dict keys:
        education_score, location_score, computer_score, sunday_score,
        excel_score, diploma_score, night_score, system_score,
        hr_adjustment, final_score, name
    """
    con = _conn()
    row = con.execute(
        "SELECT * FROM score_breakdown WHERE row_id = ?", (str(row_id),)
    ).fetchone()
    con.close()
    return _row_to_dict(row)


# ── Users ──────────────────────────────────────────────────────────────────────

def get_user_by_username(username: str) -> Optional[dict]:
    con = _conn()
    row = con.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    con.close()
    return _row_to_dict(row)


def get_user_by_id(user_id: int) -> Optional[dict]:
    con = _conn()
    row = con.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    con.close()
    return _row_to_dict(row)


def create_user(data: dict) -> dict:
    con = _conn()
    now = _now()
    with con:
        con.execute(
            "INSERT INTO users (username, password_hash, full_name, email, role, is_active, created_by, created_at) "
            "VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
            [
                data["username"], data["password_hash"], data["full_name"],
                data.get("email", ""), data.get("role", "hr"),
                data.get("created_by", "system"), now,
            ],
        )
        row = con.execute("SELECT * FROM users WHERE username = ?", (data["username"],)).fetchone()
    con.close()
    return _row_to_dict(row)


def list_users() -> list:
    con = _conn()
    rows = con.execute("SELECT * FROM users ORDER BY role DESC, created_at ASC").fetchall()
    con.close()
    return [_row_to_dict(r) for r in rows]


def delete_user(user_id: int):
    con = _conn()
    with con:
        con.execute("DELETE FROM users WHERE id = ?", (user_id,))
    con.close()


def toggle_user_active(user_id: int) -> bool:
    con = _conn()
    row = con.execute("SELECT is_active FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        con.close()
        return False
    new_status = 0 if row["is_active"] else 1
    with con:
        con.execute("UPDATE users SET is_active = ? WHERE id = ?", (new_status, user_id))
    con.close()
    return bool(new_status)


def update_user_password(user_id: int, new_hash: str):
    con = _conn()
    with con:
        con.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
    con.close()


def count_admins() -> int:
    con = _conn()
    count = con.execute("SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1").fetchone()[0]
    con.close()
    return count


# === NEW TABLES ===

def init_new_tables():
    """Create new feature tables. Called once at app startup."""
    con = _conn()
    with con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS screening_sessions (
                session_id          TEXT PRIMARY KEY,
                candidate_id        TEXT,
                candidate_email     TEXT,
                candidate_name      TEXT,
                current_step        INTEGER DEFAULT 0,
                language            TEXT DEFAULT 'hi',
                conversation_json   TEXT DEFAULT '[]',
                step_scores_json    TEXT DEFAULT '{}',
                status              TEXT DEFAULT 'active',
                interview_session_id TEXT DEFAULT '',
                created_at          TEXT,
                updated_at          TEXT
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS interview_sessions (
                session_id          TEXT PRIMARY KEY,
                candidate_id        TEXT,
                status              TEXT DEFAULT 'pending',
                answers_json        TEXT DEFAULT '[]',
                dimension_scores_json TEXT DEFAULT '{}',
                final_score         REAL DEFAULT 0,
                recommendation      TEXT DEFAULT '',
                summary             TEXT DEFAULT '',
                hindi_summary       TEXT DEFAULT '',
                created_at          TEXT,
                completed_at        TEXT
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS retention_messages (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id    TEXT,
                candidate_email TEXT,
                candidate_name  TEXT,
                message_key     TEXT,
                subject         TEXT,
                scheduled_at    TEXT,
                sent_at         TEXT,
                status          TEXT DEFAULT 'pending',
                is_silent_protocol INTEGER DEFAULT 0
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS silent_candidate_log (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id    TEXT,
                detected_at     TEXT,
                protocol_step   INTEGER DEFAULT 0,
                resolved        INTEGER DEFAULT 0,
                resolution      TEXT DEFAULT ''
            )
        """)

        con.execute("CREATE INDEX IF NOT EXISTS idx_screening_candidate ON screening_sessions (candidate_id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_interview_candidate ON interview_sessions (candidate_id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_retention_candidate ON retention_messages (candidate_id)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_retention_status ON retention_messages (status, scheduled_at)")
    con.close()


# ── Screening Sessions ──────────────────────────────────────────────────────────

def create_screening_session(data: dict) -> dict:
    session = {
        "session_id":       str(uuid.uuid4()),
        "candidate_id":     data["candidate_id"],
        "candidate_email":  data.get("candidate_email", ""),
        "candidate_name":   data.get("candidate_name", ""),
        "current_step":     0,
        "language":         data.get("language", "hi"),
        "conversation_json": "[]",
        "step_scores_json": "{}",
        "status":           "active",
        "interview_session_id": "",
        "created_at":       _now(),
        "updated_at":       _now(),
    }
    con = _conn()
    with con:
        con.execute("""
            INSERT INTO screening_sessions
            (session_id, candidate_id, candidate_email, candidate_name, current_step,
             language, conversation_json, step_scores_json, status, interview_session_id,
             created_at, updated_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, [
            session["session_id"], session["candidate_id"], session["candidate_email"],
            session["candidate_name"], session["current_step"], session["language"],
            session["conversation_json"], session["step_scores_json"], session["status"],
            session["interview_session_id"], session["created_at"], session["updated_at"],
        ])
    con.close()
    return session


def get_screening_session(session_id: str) -> Optional[dict]:
    con = _conn()
    row = con.execute("SELECT * FROM screening_sessions WHERE session_id = ?", (session_id,)).fetchone()
    con.close()
    return _row_to_dict(row)


def get_screening_session_by_candidate(candidate_id: str) -> Optional[dict]:
    con = _conn()
    row = con.execute(
        "SELECT * FROM screening_sessions WHERE candidate_id = ? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()
    con.close()
    return _row_to_dict(row)


def update_screening_session(session_id: str, updates: dict):
    valid_cols = {
        "current_step", "language", "conversation_json", "step_scores_json",
        "status", "interview_session_id", "updated_at",
    }
    filtered = {k: v for k, v in updates.items() if k in valid_cols}
    filtered["updated_at"] = _now()
    if not filtered:
        return
    set_clause = ", ".join(f"{col} = ?" for col in filtered)
    values = list(filtered.values()) + [session_id]
    con = _conn()
    with con:
        con.execute(f"UPDATE screening_sessions SET {set_clause} WHERE session_id = ?", values)
    con.close()


def get_all_screening_sessions() -> list:
    con = _conn()
    rows = con.execute(
        "SELECT * FROM screening_sessions ORDER BY updated_at DESC"
    ).fetchall()
    con.close()
    return [_row_to_dict(r) for r in rows]


# ── Interview Sessions ──────────────────────────────────────────────────────────

def create_interview_session(data: dict) -> dict:
    session = {
        "session_id":           str(uuid.uuid4()),
        "candidate_id":         data["candidate_id"],
        "status":               "pending",
        "answers_json":         "[]",
        "dimension_scores_json": "{}",
        "final_score":          0,
        "recommendation":       "",
        "summary":              "",
        "hindi_summary":        "",
        "created_at":           _now(),
        "completed_at":         "",
    }
    con = _conn()
    with con:
        con.execute("""
            INSERT INTO interview_sessions
            (session_id, candidate_id, status, answers_json, dimension_scores_json,
             final_score, recommendation, summary, hindi_summary, created_at, completed_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, [
            session["session_id"], session["candidate_id"], session["status"],
            session["answers_json"], session["dimension_scores_json"], session["final_score"],
            session["recommendation"], session["summary"], session["hindi_summary"],
            session["created_at"], session["completed_at"],
        ])
    con.close()
    return session


def get_interview_session(session_id: str) -> Optional[dict]:
    con = _conn()
    row = con.execute("SELECT * FROM interview_sessions WHERE session_id = ?", (session_id,)).fetchone()
    con.close()
    return _row_to_dict(row)


def get_interview_session_by_candidate(candidate_id: str) -> Optional[dict]:
    con = _conn()
    row = con.execute(
        "SELECT * FROM interview_sessions WHERE candidate_id = ? ORDER BY created_at DESC LIMIT 1",
        (candidate_id,)
    ).fetchone()
    con.close()
    return _row_to_dict(row)


def update_interview_session(session_id: str, updates: dict):
    valid_cols = {
        "status", "answers_json", "dimension_scores_json", "final_score",
        "recommendation", "summary", "hindi_summary", "completed_at",
    }
    filtered = {k: v for k, v in updates.items() if k in valid_cols}
    if not filtered:
        return
    set_clause = ", ".join(f"{col} = ?" for col in filtered)
    values = list(filtered.values()) + [session_id]
    con = _conn()
    with con:
        con.execute(f"UPDATE interview_sessions SET {set_clause} WHERE session_id = ?", values)
    con.close()


# ── Retention Messages ──────────────────────────────────────────────────────────

def schedule_retention_sequence(candidate_id: str, email: str, name: str, joining_date_str: str):
    """Schedule all 16 retention emails relative to joining_date_str (YYYY-MM-DD)."""
    from datetime import datetime, timedelta
    try:
        j = datetime.strptime(joining_date_str[:10], "%Y-%m-%d")
    except Exception:
        j = datetime.utcnow()

    offsets = {
        "day_0_offer":      j - timedelta(days=7),
        "j_minus_3":        j - timedelta(days=3),
        "day_3_preview":    j - timedelta(days=4),
        "j_minus_2":        j - timedelta(days=2),
        "day_5_documents":  j - timedelta(days=2),
        "day_7_checkin":    j - timedelta(days=1),
        "j_plus_1":         j + timedelta(days=1),
        "day_3_retention":  j + timedelta(days=3),
        "day_7_retention":  j + timedelta(days=7),
        "day_12_retention": j + timedelta(days=12),
        "day_18_retention": j + timedelta(days=18),
        "day_25_retention": j + timedelta(days=25),
        "day_30_retention": j + timedelta(days=30),
        "day_40_retention": j + timedelta(days=40),
        "day_50_retention": j + timedelta(days=50),
        "day_60_retention": j + timedelta(days=60),
    }

    subjects = {
        "day_0_offer":      "Aapka offer confirm hua! 🎉",
        "j_minus_3":        "3 din baad milenge!",
        "day_3_preview":    "Joining se pehle — ek zaroori baat",
        "j_minus_2":        "Koi sawaal? Pooch lo abhi",
        "day_5_documents":  "Kal ke liye documents ready kar lein 📋",
        "day_7_checkin":    "Kal milenge! 😊",
        "j_plus_1":         "Kaisa raha pehla din? 😊",
        "day_3_retention":  "Pehla hafte kaisa ja raha hai?",
        "day_7_retention":  "Ek hafte ho gaya! 🎉",
        "day_12_retention": "Kaam thoda mushkil lag raha hai?",
        "day_18_retention": "2 hafte se zyada ho gaye — aap kar rahe ho!",
        "day_25_retention": "Salary credit hone wali hai",
        "day_30_retention": "Ek mahina complete! 🏆",
        "day_40_retention": "Appraisal ke baare mein baat karein",
        "day_50_retention": "Almost 2 mahine! Aap team ka hissa hain",
        "day_60_retention": "2 mahine complete — congratulations! 🎊",
    }

    now = datetime.utcnow()
    con = _conn()
    with con:
        for key, scheduled in offsets.items():
            if scheduled < now:
                scheduled = now
            con.execute("""
                INSERT INTO retention_messages
                (candidate_id, candidate_email, candidate_name, message_key, subject, scheduled_at, status)
                VALUES (?,?,?,?,?,?,?)
            """, [
                candidate_id, email, name, key,
                subjects.get(key, key),
                scheduled.strftime("%Y-%m-%d %H:%M:%S"),
                "pending",
            ])
    con.close()


def get_due_messages() -> list:
    from datetime import datetime
    now = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
    con = _conn()
    rows = con.execute(
        "SELECT * FROM retention_messages WHERE status = 'pending' AND scheduled_at <= ? ORDER BY scheduled_at ASC",
        (now,)
    ).fetchall()
    con.close()
    return [_row_to_dict(r) for r in rows]


def mark_message_sent(msg_id: int):
    con = _conn()
    with con:
        con.execute(
            "UPDATE retention_messages SET status = 'sent', sent_at = ? WHERE id = ?",
            (_now(), msg_id)
        )
    con.close()


def mark_message_failed(msg_id: int):
    con = _conn()
    with con:
        con.execute("UPDATE retention_messages SET status = 'failed' WHERE id = ?", (msg_id,))
    con.close()


def get_retention_timeline(candidate_id: str) -> list:
    con = _conn()
    rows = con.execute(
        "SELECT * FROM retention_messages WHERE candidate_id = ? ORDER BY scheduled_at ASC",
        (candidate_id,)
    ).fetchall()
    con.close()
    return [_row_to_dict(r) for r in rows]


def get_silent_candidates() -> list:
    con = _conn()
    rows = con.execute(
        "SELECT * FROM silent_candidate_log WHERE resolved = 0 ORDER BY detected_at DESC"
    ).fetchall()
    con.close()
    return [_row_to_dict(r) for r in rows]


def log_silent_candidate(candidate_id: str) -> int:
    con = _conn()
    with con:
        cur = con.execute(
            "INSERT INTO silent_candidate_log (candidate_id, detected_at, protocol_step) VALUES (?,?,0)",
            (candidate_id, _now())
        )
    row_id = cur.lastrowid
    con.close()
    return row_id


def get_all_retention_candidates() -> list:
    con = _conn()
    rows = con.execute("""
        SELECT DISTINCT candidate_id, candidate_email, candidate_name,
               MIN(scheduled_at) as first_scheduled
        FROM retention_messages
        GROUP BY candidate_id
        ORDER BY first_scheduled DESC
    """).fetchall()
    con.close()
    return [_row_to_dict(r) for r in rows]
