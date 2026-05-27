"""
Cogito Tech — Reports
Builds structured HR reports from Google Sheets data.
"""

from datetime import datetime, date, timedelta
from app.sheets import get_all_candidates, get_opening_by_id


def build_opening_report(opening_id: str) -> dict:
    opening   = get_opening_by_id(opening_id)
    if not opening:
        return {}

    candidates = get_all_candidates(opening_id)
    total      = len(candidates)

    auto_rej   = [c for c in candidates if c.get("status") == "Auto-Rejected"]
    shortlist  = [c for c in candidates if c.get("status") == "Shortlisted"]
    hired      = [c for c in candidates if c.get("status") == "Hired"]
    on_hold    = [c for c in candidates if c.get("status") == "On Hold"]
    bg_pending = [
        c for c in candidates
        if "BG_CHECK_REQUIRED" in (c.get("flags_raw") or "")
        and c.get("status") not in ("Rejected", "Auto-Rejected", "Hired")
    ]
    flagged    = [
        c for c in candidates
        if int(c.get("warning_count", 0) or 0) > 0
        and c.get("status") != "Auto-Rejected"
    ]
    clean      = [
        c for c in candidates
        if str(c.get("eligible", "")).lower() == "true"
        and int(c.get("warning_count", 0) or 0) == 0
    ]

    # Rejection breakdown
    reject_reasons: dict = {}
    for c in auto_rej:
        rt = c.get("reject_type") or "OTHER"
        reject_reasons[rt] = reject_reasons.get(rt, 0) + 1

    # Days to deadline
    days_to_deadline = None
    try:
        deadline = datetime.strptime(str(opening.get("joining_deadline", "")), "%Y-%m-%d").date()
        days_to_deadline = (deadline - date.today()).days
    except Exception:
        pass

    # Top 5 eligible candidates
    eligible = [c for c in candidates if str(c.get("eligible", "")).lower() == "true"]
    top5 = sorted(eligible, key=lambda c: int(c.get("final_score", 0) or 0), reverse=True)[:5]

    pending_actions = []
    if bg_pending:
        pending_actions.append(f"{len(bg_pending)} candidate(s) awaiting background check clearance.")
    if on_hold:
        pending_actions.append(f"{len(on_hold)} candidate(s) On Hold — review recommended.")
    if days_to_deadline is not None and days_to_deadline <= 5 and not hired:
        pending_actions.append(f"URGENT: {days_to_deadline} day(s) to deadline — no candidate hired yet.")

    return {
        "opening": opening,
        "days_to_deadline": days_to_deadline,
        "summary": {
            "total_applicants":     total,
            "auto_rejected":        len(auto_rej),
            "reject_breakdown":     reject_reasons,
            "flagged_for_review":   len(flagged),
            "clean_shortlist":      len(clean),
            "shortlisted":          len(shortlist),
            "on_hold":              len(on_hold),
            "hired":                len(hired),
            "bg_check_pending":     len(bg_pending),
        },
        "top_candidates": [
            {
                "rank":          i + 1,
                "row_id":        c.get("row_id"),
                "name":          c.get("name"),
                "score":         int(c.get("final_score", 0) or 0),
                "system_score":  int(c.get("system_score", 0) or 0),
                "hr_adjustment": int(c.get("hr_adjustment", 0) or 0),
                "status":        c.get("status"),
                "flags":         (c.get("flags_raw") or "").split("|"),
            }
            for i, c in enumerate(top5)
        ],
        "pending_actions": pending_actions,
    }


def get_stale_candidates(days_threshold: int = 7) -> list:
    candidates = get_all_candidates()
    cutoff     = datetime.utcnow() - timedelta(days=days_threshold)
    stale      = []

    for c in candidates:
        if c.get("status") not in ("New", "On Hold", "Shortlisted"):
            continue
        try:
            last = datetime.strptime(
                str(c.get("last_updated") or c.get("applied_at", "")),
                "%Y-%m-%d %H:%M:%S"
            )
            if last < cutoff:
                stale.append({
                    "row_id":        c.get("row_id"),
                    "name":          c.get("name"),
                    "status":        c.get("status"),
                    "days_stale":    (datetime.utcnow() - last).days,
                    "opening_id":    c.get("opening_id"),
                    "opening_title": c.get("opening_title"),
                })
        except Exception:
            pass

    return sorted(stale, key=lambda x: x["days_stale"], reverse=True)
