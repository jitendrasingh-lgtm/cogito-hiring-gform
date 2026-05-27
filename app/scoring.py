"""
Cogito Tech — Candidate Scoring Engine
Weighted scoring with hard gates, conditional logic, location overrides.
Max score: 100 base + 10 conditional (night shift)
"""

from datetime import datetime, date

WEIGHTS = {
    "education":        25,
    "location":         20,
    "computer_skills":  20,
    "rotating_sundays": 15,
    "excel_skills":     10,
    "diploma_bonus":     5,
    "night_shift":      10,
}

EDUCATION_SCORES  = {"graduate": 25, "12th": 17, "10th": 10}
COMPUTER_SCORES   = {"confident": 20, "basic": 12, "none": 0}
EXCEL_SCORES      = {"proficient": 10, "basic": 5, "none": 0}

NCR_KEYWORDS = [
    "noida", "greater noida", "delhi", "new delhi", "ghaziabad",
    "faridabad", "gurugram", "gurgaon", "noida extension",
    "indirapuram", "vaishali", "dwarka", "rohini", "janakpuri",
]
NEARBY_STATES  = ["uttar pradesh", "haryana", "rajasthan", "uttarakhand"]
DISTANT_STATES = [
    "bihar", "jharkhand", "west bengal", "odisha", "assam",
    "madhya pradesh", "chhattisgarh", "gujarat", "maharashtra",
    "karnataka", "tamil nadu", "kerala", "andhra pradesh",
    "telangana", "punjab", "himachal pradesh",
]


def _parse_date(s):
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except Exception:
            pass
    return None


def _gate_computer(data):
    if (data.get("computer_skill_level") or "none").lower() == "none":
        return False, "No basic computer skills — mandatory requirement not met."
    return True, ""


def _gate_notice(data, opening):
    today = date.today()
    notice = int(data.get("notice_period_days") or 0)
    deadline = _parse_date(opening.get("joining_deadline", ""))
    if not deadline:
        return True, 0, ""
    days_left = (deadline - today).days
    if notice > days_left:
        gap = notice - days_left
        return False, gap, (
            f"Notice period ({notice}d) exceeds joining deadline "
            f"({days_left}d remaining). Gap: {gap} days."
        )
    return True, 0, ""


def _location_score(data):
    city  = (data.get("current_city")  or "").lower()
    state = (data.get("current_state") or "").lower()
    family_ncr = str(data.get("family_in_ncr", "false")).lower() in ("true", "1", "yes")

    for kw in NCR_KEYWORDS:
        if kw in city:
            return 20, "ncr_noida"

    for ds in DISTANT_STATES:
        if ds in state:
            if family_ncr:
                return 20, "distant_override"
            return 4, "distant"

    for ns in NEARBY_STATES:
        if ns in state:
            return 14, "nearby"

    return 14, "unknown"


def score_candidate(data: dict, opening: dict) -> dict:
    # ── Hard gate 1: computer skills
    ok_comp, comp_reason = _gate_computer(data)
    if not ok_comp:
        return {
            "eligible": False,
            "reject_type": "NO_COMPUTER_SKILLS",
            "reject_reason": comp_reason,
            "system_score": 0,
            "final_score": 0,
            "breakdown": {},
        }

    # ── Scoring
    edu   = EDUCATION_SCORES.get((data.get("education_level") or "10th").lower(), 10)
    loc, loc_cat = _location_score(data)
    comp  = COMPUTER_SCORES.get((data.get("computer_skill_level") or "basic").lower(), 12)
    sun   = WEIGHTS["rotating_sundays"] if str(data.get("comfortable_rotating_sundays", False)).lower() in ("true","1","yes") else 0
    excel = EXCEL_SCORES.get((data.get("excel_skill_level") or "none").lower(), 0)
    dip   = WEIGHTS["diploma_bonus"] if str(data.get("has_diploma_or_certification", False)).lower() in ("true","1","yes") else 0

    shift = (opening.get("shift_type") or "day").lower()
    night_applicable = shift in ("night", "rotational")
    night = 0
    if night_applicable:
        night = WEIGHTS["night_shift"] if str(data.get("comfortable_night_shift", False)).lower() in ("true","1","yes") else 0

    breakdown = {
        "education":        {"score": edu,   "max": WEIGHTS["education"]},
        "location":         {"score": loc,   "max": WEIGHTS["location"], "category": loc_cat},
        "computer_skills":  {"score": comp,  "max": WEIGHTS["computer_skills"]},
        "rotating_sundays": {"score": sun,   "max": WEIGHTS["rotating_sundays"]},
        "excel_skills":     {"score": excel, "max": WEIGHTS["excel_skills"]},
        "diploma_bonus":    {"score": dip,   "max": WEIGHTS["diploma_bonus"]},
    }
    if night_applicable:
        breakdown["night_shift"] = {"score": night, "max": WEIGHTS["night_shift"]}

    system_score = sum(v["score"] for v in breakdown.values())

    return {
        "eligible": True,
        "system_score": system_score,
        "final_score": system_score,
        "breakdown": breakdown,
        "location_category": loc_cat,
        "night_shift_applicable": night_applicable,
    }
