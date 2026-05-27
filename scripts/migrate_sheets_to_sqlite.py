"""
scripts/migrate_sheets_to_sqlite.py
────────────────────────────────────────────────────────────
One-shot migration: copies all data from Google Sheets into
the local SQLite database (cogito.db or $DATABASE_PATH).

Usage:
    python scripts/migrate_sheets_to_sqlite.py

Notes:
  - Existing SQLite rows with the same primary key are left
    untouched (INSERT OR IGNORE).  Run-twice is safe.
  - IDs are preserved as-is; we bypass the high-level
    database.py helpers and use raw SQL to avoid ID
    regeneration.
  - If Google Sheets credentials are unavailable the script
    prints a warning and exits with code 1.
"""

import os
import sys
import json
import sqlite3

# Ensure the project root is on sys.path so app.* imports work
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()


# ── Attempt to import the Sheets layer ────────────────────────────────────────

def _load_sheets_module():
    """
    Try to import app.sheets.  Returns the module or None if credentials
    are missing / gspread is not installed.
    """
    try:
        import app.sheets as sheets
        # Trigger a lightweight Sheets call to verify connectivity
        sheets.get_all_openings()
        return sheets
    except Exception as exc:
        print(f"[WARN] Cannot connect to Google Sheets: {exc}")
        print("[WARN] Ensure SPREADSHEET_ID and GOOGLE_CREDENTIALS_FILE are set "
              "and the service account has access to the spreadsheet.")
        return None


# ── SQLite helpers (direct SQL, no high-level database.py functions) ──────────

def _db_conn() -> sqlite3.Connection:
    from app.database import DB_PATH
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL")
    return con


def _migrate_openings(con: sqlite3.Connection, openings: list) -> int:
    """Insert openings rows, skip duplicates.  Returns count inserted."""
    from app.sheets import OPENINGS_HEADERS

    inserted = 0
    for o in openings:
        values = [str(o.get(h, "")) for h in OPENINGS_HEADERS]
        try:
            con.execute(
                f"INSERT OR IGNORE INTO openings ({', '.join(OPENINGS_HEADERS)}) "
                f"VALUES ({', '.join('?' * len(OPENINGS_HEADERS))})",
                values,
            )
            if con.execute("SELECT changes()").fetchone()[0]:
                inserted += 1
        except Exception as exc:
            print(f"  [ERROR] Failed to insert opening {o.get('opening_id')}: {exc}")
    return inserted


def _migrate_candidates(con: sqlite3.Connection, candidates: list) -> int:
    """Insert candidate rows, skip duplicates.  Returns count inserted."""
    from app.sheets import CANDIDATES_HEADERS

    inserted = 0
    for c in candidates:
        values = [str(c.get(h, "")) if c.get(h) is not None else "" for h in CANDIDATES_HEADERS]
        try:
            con.execute(
                f"INSERT OR IGNORE INTO candidates ({', '.join(CANDIDATES_HEADERS)}) "
                f"VALUES ({', '.join('?' * len(CANDIDATES_HEADERS))})",
                values,
            )
            if con.execute("SELECT changes()").fetchone()[0]:
                inserted += 1
        except Exception as exc:
            print(f"  [ERROR] Failed to insert candidate {c.get('row_id')}: {exc}")
    return inserted


def _migrate_score_breakdown(con: sqlite3.Connection, sheets_module) -> int:
    """
    Pull score_breakdown records directly from the Score_Breakdown sheet tab
    and insert them.  Returns count inserted.
    """
    from app.sheets import BREAKDOWN_HEADERS

    try:
        ws = sheets_module._get_sheet_safe("Score_Breakdown")
        records = sheets_module._retry(lambda: ws.get_all_records())
    except Exception as exc:
        print(f"  [WARN] Could not read Score_Breakdown sheet: {exc}")
        return 0

    inserted = 0
    for rec in records:
        values = [str(rec.get(h, "")) for h in BREAKDOWN_HEADERS]
        try:
            con.execute(
                f"INSERT OR IGNORE INTO score_breakdown ({', '.join(BREAKDOWN_HEADERS)}) "
                f"VALUES ({', '.join('?' * len(BREAKDOWN_HEADERS))})",
                values,
            )
            if con.execute("SELECT changes()").fetchone()[0]:
                inserted += 1
        except Exception as exc:
            print(f"  [ERROR] Failed to insert breakdown for row {rec.get('row_id')}: {exc}")
    return inserted


def _migrate_audit_log(con: sqlite3.Connection, sheets_module) -> int:
    """
    Pull audit_log records directly from the Audit_Log sheet tab.
    Returns count inserted.
    """
    from app.sheets import AUDIT_HEADERS

    try:
        ws = sheets_module._get_sheet_safe("Audit_Log")
        records = sheets_module._retry(lambda: ws.get_all_records())
    except Exception as exc:
        print(f"  [WARN] Could not read Audit_Log sheet: {exc}")
        return 0

    inserted = 0
    for rec in records:
        values = [str(rec.get(h, "")) for h in AUDIT_HEADERS]
        try:
            con.execute(
                f"INSERT OR IGNORE INTO audit_log ({', '.join(AUDIT_HEADERS)}) "
                f"VALUES ({', '.join('?' * len(AUDIT_HEADERS))})",
                values,
            )
            if con.execute("SELECT changes()").fetchone()[0]:
                inserted += 1
        except Exception as exc:
            print(f"  [ERROR] Failed to insert audit row {rec.get('audit_id')}: {exc}")
    return inserted


# ── Main migration entry point ─────────────────────────────────────────────────

def migrate():
    print("=" * 60)
    print("Cogito Tech — Google Sheets → SQLite migration")
    print("=" * 60)

    # 1. Verify SQLite DB is ready (import triggers _init_db)
    import app.database as db
    from app.database import DB_PATH
    print(f"\nSQLite target: {os.path.abspath(DB_PATH)}")

    # 2. Load Sheets module; bail gracefully if unavailable
    print("\nConnecting to Google Sheets …")
    sheets = _load_sheets_module()
    if sheets is None:
        print("\n[ABORT] Migration cannot proceed without Google Sheets access.")
        sys.exit(1)

    print("  Connected.\n")

    # 3. Fetch all data from Sheets up front (minimise API calls)
    print("Fetching openings from Sheets …", end=" ", flush=True)
    try:
        openings = sheets.get_all_openings()
    except Exception as exc:
        print(f"FAILED\n[ERROR] {exc}")
        sys.exit(1)
    print(f"{len(openings)} found.")

    print("Fetching candidates from Sheets …", end=" ", flush=True)
    try:
        # get_all_candidates with no filter returns every candidate
        candidates = sheets.get_all_candidates()
    except Exception as exc:
        print(f"FAILED\n[ERROR] {exc}")
        sys.exit(1)
    print(f"{len(candidates)} found.")

    # 4. Open one SQLite connection for the whole migration
    con = _db_conn()

    # 5. Migrate each table inside a single transaction
    print("\nMigrating openings …", end=" ", flush=True)
    n_openings = _migrate_openings(con, openings)
    con.commit()
    print(f"{n_openings} inserted  ({len(openings) - n_openings} already existed / skipped).")

    print("Migrating candidates …", end=" ", flush=True)
    n_candidates = _migrate_candidates(con, candidates)
    con.commit()
    print(f"{n_candidates} inserted  ({len(candidates) - n_candidates} already existed / skipped).")

    print("Migrating score_breakdown …", end=" ", flush=True)
    n_breakdown = _migrate_score_breakdown(con, sheets)
    con.commit()
    print(f"{n_breakdown} inserted.")

    print("Migrating audit_log …", end=" ", flush=True)
    n_audit = _migrate_audit_log(con, sheets)
    con.commit()
    print(f"{n_audit} inserted.")

    con.close()

    # 6. Summary
    print("\n" + "=" * 60)
    print("Migration complete.")
    print(f"  Openings   : {n_openings:>6} migrated")
    print(f"  Candidates : {n_candidates:>6} migrated")
    print(f"  Breakdowns : {n_breakdown:>6} migrated")
    print(f"  Audit rows : {n_audit:>6} migrated")
    print(f"\nDatabase path: {os.path.abspath(DB_PATH)}")
    print("=" * 60)


if __name__ == "__main__":
    migrate()
