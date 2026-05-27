"""
scripts/export_to_excel.py
──────────────────────────────────────────────────────────
Pulls all candidate data for an opening from Google Sheets
and exports a formatted Excel report with 4 tabs:
  1. Ranked Candidates
  2. Score Breakdown
  3. Audit Log
  4. Summary Report

Usage:
    python scripts/export_to_excel.py <opening_id> [output_path]

Example:
    python scripts/export_to_excel.py abc12345
    python scripts/export_to_excel.py abc12345 exports/report.xlsx
"""

import os
import sys
import json
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv
load_dotenv()

import openpyxl
from openpyxl.styles import (
    Font, PatternFill, Alignment, Border, Side, GradientFill
)
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, Reference
from datetime import datetime

from app.sheets import get_all_candidates, get_opening_by_id, _get_sheet_safe
from app.reports import build_opening_report

# ── Styles ────────────────────────────────────────────────────────────────────
DARK_BG   = "1A1A2E"
PURPLE    = "6C63FF"
GREEN     = "10B981"
RED       = "EF4444"
YELLOW    = "F59E0B"
BLUE      = "3B82F6"
LIGHT_BG  = "F5F5F5"
MID_GRAY  = "E0E0E0"

def _hdr_font():   return Font(name="Arial", bold=True, color="FFFFFF", size=10)
def _hdr_fill():   return PatternFill("solid", start_color=DARK_BG, end_color=DARK_BG)
def _alt_fill():   return PatternFill("solid", start_color=LIGHT_BG, end_color=LIGHT_BG)
def _red_fill():   return PatternFill("solid", start_color="FFCCCC", end_color="FFCCCC")
def _green_fill(): return PatternFill("solid", start_color="D4EDDA", end_color="D4EDDA")
def _yellow_fill():return PatternFill("solid", start_color="FFF3CD", end_color="FFF3CD")
def _center():     return Alignment(horizontal="center", vertical="center", wrap_text=True)
def _left():       return Alignment(horizontal="left",   vertical="center", wrap_text=True)

def _thin_border():
    s = Side(style="thin", color=MID_GRAY)
    return Border(left=s, right=s, top=s, bottom=s)


def _write_headers(ws, headers, row=1):
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=h)
        cell.font      = _hdr_font()
        cell.fill      = _hdr_fill()
        cell.alignment = _center()
        cell.border    = _thin_border()


def _set_widths(ws, widths: list):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ── Sheet 1: Ranked Candidates ────────────────────────────────────────────────

def _sheet_candidates(wb, candidates):
    ws = wb.active
    ws.title = "Ranked Candidates"

    headers = [
        "Rank", "Name", "Phone", "Email", "Education",
        "City", "State", "Computer", "Excel",
        "System Score", "HR Adj.", "Final Score",
        "Status", "Flags", "Applied Date",
    ]
    _write_headers(ws, headers)
    ws.freeze_panes = "A2"

    for rank, c in enumerate(candidates, 1):
        status  = str(c.get("status", ""))
        flags   = str(c.get("flags_raw", "")).replace("|", "\n")
        adj     = int(c.get("hr_adjustment", 0) or 0)
        fscore  = int(c.get("final_score",   0) or 0)

        row_data = [
            rank,
            c.get("name", ""),
            str(c.get("phone", "")),
            c.get("email", ""),
            c.get("education_level", ""),
            c.get("current_city", ""),
            c.get("current_state", ""),
            c.get("computer_skill_level", ""),
            c.get("excel_skill_level", ""),
            int(c.get("system_score", 0) or 0),
            f"+{adj}" if adj > 0 else str(adj),
            fscore,
            status,
            flags,
            str(c.get("applied_at", ""))[:10],
        ]

        row_idx = rank + 1
        ws.append(row_data)

        # Row fill
        if status == "Auto-Rejected":
            fill = _red_fill()
        elif status == "Hired":
            fill = _green_fill()
        elif int(c.get("warning_count", 0) or 0) > 0:
            fill = _yellow_fill()
        elif rank % 2 == 0:
            fill = _alt_fill()
        else:
            fill = None

        for col in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col)
            if fill:
                cell.fill = fill
            cell.border    = _thin_border()
            cell.alignment = _center() if col in (1, 10, 11, 12) else _left()
            cell.font      = Font(name="Arial", size=10)

        # Bold name
        ws.cell(row=row_idx, column=2).font = Font(name="Arial", bold=True, size=10)

        # Colour score cell
        score_cell = ws.cell(row=row_idx, column=12)
        if fscore >= 70:
            score_cell.font = Font(name="Arial", bold=True, color=GREEN, size=10)
        elif fscore >= 50:
            score_cell.font = Font(name="Arial", bold=True, color=YELLOW, size=10)
        else:
            score_cell.font = Font(name="Arial", bold=True, color=RED, size=10)

        # Colour HR adj
        adj_cell = ws.cell(row=row_idx, column=11)
        if adj > 0:
            adj_cell.font = Font(name="Arial", color=GREEN, size=10)
        elif adj < 0:
            adj_cell.font = Font(name="Arial", color=RED, size=10)

    _set_widths(ws, [6, 22, 14, 26, 12, 16, 16, 14, 12, 12, 8, 12, 16, 36, 14])
    ws.row_dimensions[1].height = 30


# ── Sheet 2: Score Breakdown ──────────────────────────────────────────────────

def _sheet_breakdown(wb, candidates):
    ws = wb.create_sheet("Score Breakdown")

    headers = [
        "Name", "Education", "Location", "Computer",
        "Sundays", "Excel", "Diploma", "Night Shift",
        "System Score", "HR Adj.", "Final Score",
    ]
    _write_headers(ws, headers)
    ws.freeze_panes = "A2"

    # Max values for bar-style shading
    max_scores = [25, 20, 20, 15, 10, 5, 10]

    eligible = [c for c in candidates if str(c.get("eligible","")).lower() == "true"]

    for rank, c in enumerate(eligible, 1):
        scores = [
            int(c.get("education_score",  0) or 0),
            int(c.get("location_score",   0) or 0),
            int(c.get("computer_score",   0) or 0),
            int(c.get("sunday_score",     0) or 0),
            int(c.get("excel_score",      0) or 0),
            int(c.get("diploma_score",    0) or 0),
            int(c.get("night_score",      0) or 0),
        ]
        adj = int(c.get("hr_adjustment", 0) or 0)

        row_data = [c.get("name", "")] + scores + [
            int(c.get("system_score", 0) or 0),
            f"+{adj}" if adj > 0 else str(adj),
            int(c.get("final_score", 0) or 0),
        ]
        ws.append(row_data)

        row_idx = rank + 1
        for col in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col)
            cell.font      = Font(name="Arial", size=10)
            cell.border    = _thin_border()
            cell.alignment = _center() if col > 1 else _left()
            if rank % 2 == 0:
                cell.fill = _alt_fill()

        # Colour score cells by fullness
        for col_offset, (score, max_s) in enumerate(zip(scores, max_scores), 2):
            cell = ws.cell(row=row_idx, column=col_offset)
            pct  = score / max_s if max_s else 0
            if pct >= 0.9:
                cell.font = Font(name="Arial", bold=True, color=GREEN, size=10)
            elif pct >= 0.5:
                cell.font = Font(name="Arial", color="000000", size=10)
            else:
                cell.font = Font(name="Arial", color=RED, size=10)

    _set_widths(ws, [22, 12, 12, 12, 12, 10, 10, 12, 14, 10, 14])
    ws.row_dimensions[1].height = 30

    # Add a bar chart for top 10 final scores
    try:
        n      = min(len(eligible), 10)
        chart  = BarChart()
        chart.type       = "col"
        chart.title      = "Top Candidate Final Scores"
        chart.y_axis.title = "Score"
        chart.x_axis.title = "Candidate"
        chart.grouping   = "clustered"
        chart.shape      = 4
        chart.width      = 20
        chart.height     = 12

        data  = Reference(ws, min_col=11, max_col=11, min_row=1, max_row=n + 1)
        cats  = Reference(ws, min_col=1,  max_col=1,  min_row=2, max_row=n + 1)
        chart.add_data(data, titles_from_data=True)
        chart.set_categories(cats)
        ws.add_chart(chart, f"M2")
    except Exception:
        pass


# ── Sheet 3: Audit Log ────────────────────────────────────────────────────────

def _sheet_audit(wb, opening_id):
    ws = wb.create_sheet("Audit Log")

    headers = [
        "Audit ID", "Candidate Row ID", "Action",
        "Actor", "Timestamp", "Details",
    ]
    _write_headers(ws, headers)
    ws.freeze_panes = "A2"

    try:
        audit_ws = _get_sheet_safe("Audit_Log")
        all_rows = audit_ws.get_all_records()

        # Get candidate row_ids for this opening
        candidates  = get_all_candidates(opening_id)
        valid_ids   = {str(c.get("row_id")) for c in candidates}

        row_idx = 2
        for entry in all_rows:
            if str(entry.get("candidate_row_id")) not in valid_ids:
                continue
            ws.append([
                entry.get("audit_id", ""),
                entry.get("candidate_row_id", ""),
                entry.get("action", ""),
                entry.get("actor", ""),
                entry.get("timestamp", ""),
                entry.get("details_json", ""),
            ])
            for col in range(1, 7):
                cell = ws.cell(row=row_idx, column=col)
                cell.font      = Font(name="Arial", size=10)
                cell.border    = _thin_border()
                cell.alignment = _left()
                if row_idx % 2 == 0:
                    cell.fill = _alt_fill()

            action = str(entry.get("action", ""))
            if "OVERRIDE" in action:
                ws.cell(row=row_idx, column=3).font = Font(name="Arial", bold=True, color=YELLOW, size=10)
            elif "REJECT" in action:
                ws.cell(row=row_idx, column=3).font = Font(name="Arial", bold=True, color=RED, size=10)
            elif "HIRED" in action or "SHORTLIST" in action:
                ws.cell(row=row_idx, column=3).font = Font(name="Arial", bold=True, color=GREEN, size=10)
            row_idx += 1
    except Exception as e:
        ws.append([f"Could not load audit log: {e}"])

    _set_widths(ws, [12, 16, 26, 18, 22, 60])
    ws.row_dimensions[1].height = 30


# ── Sheet 4: Summary Report ───────────────────────────────────────────────────

def _sheet_summary(wb, opening_id):
    ws  = wb.create_sheet("Summary Report")
    rep = build_opening_report(opening_id)
    if not rep:
        return

    opening = rep.get("opening", {})
    summary = rep.get("summary", {})
    top5    = rep.get("top_candidates", [])
    actions = rep.get("pending_actions", [])
    dtd     = rep.get("days_to_deadline")

    title_font  = Font(name="Arial", bold=True, size=14, color="FFFFFF")
    title_fill  = PatternFill("solid", start_color=DARK_BG, end_color=DARK_BG)
    label_font  = Font(name="Arial", bold=True, size=10)
    value_font  = Font(name="Arial", size=10)
    big_font    = Font(name="Arial", bold=True, size=22, color=PURPLE)
    section_fill = PatternFill("solid", start_color="EDEDF5", end_color="EDEDF5")

    def title_row(text, row):
        cell = ws.cell(row=row, column=1, value=text)
        cell.font = title_font
        cell.fill = title_fill
        cell.alignment = _left()
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=6)
        ws.row_dimensions[row].height = 28
        return row + 1

    def kv(label, value, row, col=1, bold_val=False):
        lc = ws.cell(row=row, column=col, value=label)
        vc = ws.cell(row=row, column=col+1, value=value)
        lc.font = label_font
        vc.font = Font(name="Arial", bold=bold_val, size=10)
        lc.fill = section_fill
        ws.row_dimensions[row].height = 20
        return row + 1

    r = 1

    # ── Header block
    r = title_row(f"  Hiring Report  ·  {opening.get('title', '')}  ·  Generated {datetime.now().strftime('%d %b %Y')}", r)
    r += 1

    r = title_row("  Opening Details", r)
    r = kv("Opening ID",      opening.get("opening_id", ""),        r)
    r = kv("Job Title",       opening.get("title", ""),              r)
    r = kv("Shift Type",      opening.get("shift_type", ""),         r)
    r = kv("Joining Deadline",opening.get("joining_deadline", ""),   r)
    r = kv("Location",        opening.get("location", ""),           r)
    r = kv("Positions",       opening.get("positions", ""),          r)
    r = kv("Days to Deadline",
           f"{dtd} days" if dtd is not None else "N/A",              r, bold_val=(dtd is not None and dtd <= 5))
    r += 1

    # ── Summary stats
    r = title_row("  Pipeline Summary", r)
    stats = [
        ("Total Applicants",    summary.get("total_applicants", 0)),
        ("Auto Rejected",       summary.get("auto_rejected", 0)),
        ("Flagged for Review",  summary.get("flagged_for_review", 0)),
        ("Clean Shortlist",     summary.get("clean_shortlist", 0)),
        ("Shortlisted",         summary.get("shortlisted", 0)),
        ("On Hold",             summary.get("on_hold", 0)),
        ("Hired",               summary.get("hired", 0)),
        ("BG Check Pending",    summary.get("bg_check_pending", 0)),
    ]
    for label, val in stats:
        lc = ws.cell(row=r, column=1, value=label)
        vc = ws.cell(row=r, column=2, value=val)
        lc.font = label_font
        vc.font = big_font
        lc.fill = section_fill
        vc.alignment = _center()
        ws.row_dimensions[r].height = 32
        r += 1
    r += 1

    # ── Rejection breakdown
    reject_bd = summary.get("reject_breakdown", {})
    if reject_bd:
        r = title_row("  Rejection Breakdown", r)
        for rt, count in reject_bd.items():
            r = kv(rt.replace("_", " "), count, r)
        r += 1

    # ── Top candidates
    r = title_row("  Top Candidates", r)
    th = ["Rank", "Name", "System Score", "HR Adj.", "Final Score", "Status"]
    for col, h in enumerate(th, 1):
        cell = ws.cell(row=r, column=col, value=h)
        cell.font = _hdr_font()
        cell.fill = _hdr_fill()
        cell.alignment = _center()
    r += 1
    for cand in top5:
        adj = cand.get("hr_adjustment", 0)
        ws.cell(row=r, column=1, value=cand.get("rank")).alignment      = _center()
        ws.cell(row=r, column=2, value=cand.get("name")).font           = Font(name="Arial", bold=True, size=10)
        ws.cell(row=r, column=3, value=cand.get("system_score")).alignment = _center()
        ws.cell(row=r, column=4, value=f"+{adj}" if adj > 0 else str(adj)).alignment = _center()
        ws.cell(row=r, column=5, value=cand.get("score")).font          = Font(name="Arial", bold=True, size=10, color=GREEN)
        ws.cell(row=r, column=5).alignment                              = _center()
        ws.cell(row=r, column=6, value=cand.get("status"))
        if r % 2 == 0:
            for col in range(1, 7):
                ws.cell(row=r, column=col).fill = _alt_fill()
        ws.row_dimensions[r].height = 20
        r += 1
    r += 1

    # ── Pending actions
    if actions:
        r = title_row("  ⚠  Pending Actions", r)
        for action in actions:
            cell = ws.cell(row=r, column=1, value=f"→  {action}")
            cell.font = Font(name="Arial", size=10, color=RED)
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
            ws.row_dimensions[r].height = 20
            r += 1

    _set_widths(ws, [28, 28, 16, 12, 14, 18])


# ── Main ──────────────────────────────────────────────────────────────────────

def export(opening_id: str, output_path: str = None) -> str:
    print(f"Fetching data for opening: {opening_id} ...")

    candidates = get_all_candidates(opening_id)
    if not candidates:
        print("No candidates found for this opening.")
        sys.exit(1)

    print(f"  Found {len(candidates)} candidates")

    # Merge breakdown sheet data into candidates list
    try:
        bd_ws      = _get_sheet_safe("Score_Breakdown")
        bd_records = {str(r["row_id"]): r for r in bd_ws.get_all_records()}
        for c in candidates:
            bd = bd_records.get(str(c.get("row_id")), {})
            for key in ["education_score","location_score","computer_score",
                        "sunday_score","excel_score","diploma_score","night_score"]:
                c[key] = bd.get(key, 0)
    except Exception as e:
        print(f"  (Could not load score breakdown: {e})")

    wb = openpyxl.Workbook()

    print("  Building Sheet 1: Ranked Candidates ...")
    _sheet_candidates(wb, candidates)

    print("  Building Sheet 2: Score Breakdown ...")
    _sheet_breakdown(wb, candidates)

    print("  Building Sheet 3: Audit Log ...")
    _sheet_audit(wb, opening_id)

    print("  Building Sheet 4: Summary Report ...")
    _sheet_summary(wb, opening_id)

    if not output_path:
        os.makedirs("exports", exist_ok=True)
        output_path = f"exports/report_{opening_id}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

    wb.save(output_path)
    print(f"\n✅ Report saved: {output_path}")
    return output_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/export_to_excel.py <opening_id> [output_path]")
        sys.exit(1)

    oid    = sys.argv[1]
    out    = sys.argv[2] if len(sys.argv) > 2 else None
    export(oid, out)
