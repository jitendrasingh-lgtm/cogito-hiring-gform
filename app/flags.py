"""
Cogito Tech — Flags & Triggers Engine
"""

from datetime import datetime, date, timedelta


def _parse_date(s):
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None

BG_CHECK_AREAS = [
    "najafgarh", "tilokpuri", "mustafabad", "seelampur",
    "welcome colony", "gamri", "karawal nagar",
]
DISTANT_STATES = [
    "bihar", "jharkhand", "west bengal", "odisha", "assam",
    "madhya pradesh", "chhattisgarh", "gujarat", "maharashtra",
    "karnataka", "tamil nadu", "kerala", "andhra pradesh",
    "telangana", "punjab", "himachal pradesh",
]


def _needs_bg_check(data):
    haystack = " ".join([
        (data.get("current_city") or ""),
        (data.get("locality") or ""),
    ]).lower()
    for area in BG_CHECK_AREAS:
        if area in haystack:
            return True, area
    return False, None


def generate_flags(data: dict, opening: dict, score_result: dict) -> list:
    flags = []

    if not score_result.get("eligible"):
        flags.append({
            "type": "HARD_REJECT",
            "code": score_result.get("reject_type", "UNKNOWN"),
            "message": score_result.get("reject_reason", "Did not meet mandatory requirements."),
            "action_required": False,
            "escalate_to": None,
        })
        return flags

    # Background check areas
    needs_bg, bg_area = _needs_bg_check(data)
    if needs_bg:
        flags.append({
            "type": "WARNING",
            "code": "BG_CHECK_REQUIRED",
            "message": f"Candidate lives in {bg_area.title()} — background check mandatory before proceeding.",
            "action_required": True,
            "escalate_to": "recruiter",
        })

    # Location category
    loc_cat = score_result.get("location_category", "")
    state = data.get("current_state", "")

    if loc_cat == "distant_override":
        flags.append({
            "type": "INFO",
            "code": "LOCATION_OVERRIDE_APPLIED",
            "message": f"From {state} but family reported in Delhi NCR — score upgraded. Verify family address.",
            "action_required": True,
            "escalate_to": None,
        })
    elif loc_cat == "distant":
        flags.append({
            "type": "WARNING",
            "code": "LOCATION_RISK",
            "message": f"Candidate from {state} — attendance risk during emergencies. Confirm current residence.",
            "action_required": True,
            "escalate_to": "recruiter",
        })

    # Ongoing degree
    if str(data.get("has_ongoing_degree", False)).lower() in ("true", "1", "yes"):
        mode = (data.get("degree_exam_mode") or "online").lower()
        if mode == "offline":
            flags.append({
                "type": "WARNING",
                "code": "DEGREE_OFFLINE_EXAMS",
                "message": "Ongoing degree with offline exams — may need leave during exam periods.",
                "action_required": True,
                "escalate_to": "recruiter",
            })
        else:
            flags.append({
                "type": "INFO",
                "code": "DEGREE_ONLINE_EXAMS",
                "message": "Ongoing degree (online/distance) — low attendance conflict risk.",
                "action_required": False,
                "escalate_to": None,
            })

    # Rotating Sundays
    if str(data.get("comfortable_rotating_sundays", False)).lower() not in ("true", "1", "yes"):
        flags.append({
            "type": "WARNING",
            "code": "SUNDAY_SCHEDULE_CONFLICT",
            "message": "Not comfortable with rotating Sundays — direct impact on shift compliance.",
            "action_required": True,
            "escalate_to": "recruiter",
        })

    # Notice period vs joining deadline
    today = date.today()
    notice = int(data.get("notice_period_days") or 0)
    deadline = _parse_date((data.get("joining_deadline") or "") or (opening.get("joining_deadline") or ""))
    if notice > 0 and deadline:
        days_left = (deadline - today).days
        if notice > days_left:
            gap = notice - days_left
            flags.append({
                "type": "WARNING",
                "code": "NOTICE_PERIOD_EXCEEDED",
                "message": (
                    f"Notice period ({notice}d) exceeds joining deadline "
                    f"({days_left}d remaining). Gap: {gap} days. Contact candidate to explore early exit."
                ),
                "action_required": True,
                "escalate_to": "recruiter",
            })

    # Diploma bonus
    if str(data.get("has_diploma_or_certification", False)).lower() in ("true", "1", "yes"):
        flags.append({
            "type": "INFO",
            "code": "BONUS_QUALIFICATION",
            "message": f"Holds diploma/certification: {data.get('diploma_details') or 'details not provided'}.",
            "action_required": False,
            "escalate_to": None,
        })

    # Night shift + ongoing degree combo
    if score_result.get("night_shift_applicable"):
        if (str(data.get("comfortable_night_shift", False)).lower() in ("true","1","yes")
                and str(data.get("has_ongoing_degree", False)).lower() in ("true","1","yes")):
            flags.append({
                "type": "INFO",
                "code": "DEGREE_FLEXIBLE_CANDIDATE",
                "message": "Comfortable with night shift despite ongoing degree — high flexibility.",
                "action_required": False,
                "escalate_to": None,
            })

    # Escalation: 2+ warnings
    warn_count = sum(1 for f in flags if f["type"] == "WARNING")
    if warn_count >= 2:
        flags.append({
            "type": "ESCALATE",
            "code": "MULTIPLE_WARNINGS",
            "message": f"{warn_count} warning flags — requires senior HR review before shortlisting.",
            "action_required": True,
            "escalate_to": "senior_hr",
        })

    return flags


def generate_pipeline_triggers(candidates: list, opening: dict) -> list:
    triggers = []
    today = date.today()

    deadline_str = opening.get("joining_deadline", "")
    try:
        deadline = datetime.strptime(deadline_str, "%Y-%m-%d").date()
        days_left = (deadline - today).days
        hired     = [c for c in candidates if c.get("status") == "Hired"]
        shortlist = [c for c in candidates if c.get("status") == "Shortlisted"]

        if days_left <= 3 and not hired:
            triggers.append({
                "type": "URGENT",
                "code": "DEADLINE_IMMINENT",
                "message": f"Only {days_left} day(s) to joining deadline — no candidate hired yet.",
                "escalate_to": "hiring_manager",
            })
        elif days_left <= 7 and not shortlist and not hired:
            triggers.append({
                "type": "WARNING",
                "code": "NO_SHORTLIST_NEAR_DEADLINE",
                "message": f"{days_left} days left — no candidates shortlisted yet.",
                "escalate_to": "recruiter",
            })
    except Exception:
        pass

    # Batch BG check
    bg_pending = [
        c for c in candidates
        if "BG_CHECK_REQUIRED" in (c.get("flags_raw") or "")
        and c.get("status") not in ("Rejected", "Auto-Rejected", "Hired")
    ]
    if len(bg_pending) >= 2:
        triggers.append({
            "type": "INFO",
            "code": "BATCH_BG_CHECK",
            "message": f"{len(bg_pending)} candidates pending background check — process as a batch.",
            "escalate_to": "recruiter",
        })

    return triggers
