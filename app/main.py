"""
Cogito Tech Hiring Platform — FastAPI Backend
"""

import os
import json
import base64
import tempfile

# Decode base64 Google credentials when deployed to Railway/cloud
_creds_b64 = os.getenv("GOOGLE_CREDENTIALS_B64", "")
if _creds_b64:
    _f = tempfile.NamedTemporaryFile(delete=False, suffix=".json", mode="wb")
    _f.write(base64.b64decode(_creds_b64))
    _f.close()
    os.environ["GOOGLE_CREDENTIALS_FILE"] = _f.name

import uvicorn
from fastapi import FastAPI, HTTPException, Request, BackgroundTasks, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from app.auth import (
    make_token, get_user, get_user_info, check_auth, check_admin,
    hash_password, verify_password, COOKIE, EXPIRE_H, HR_USER, HR_PASS,
)
from app.models import CandidateSubmission, OverrideRequest, StatusUpdateRequest
from app.scoring import score_candidate
from app.flags import generate_flags, generate_pipeline_triggers
from app.database import (
    append_candidate_row, update_candidate_row,
    get_all_candidates, get_candidate_by_id,
    append_audit_row, get_opening_by_id,
    get_all_openings, create_opening, update_opening,
    delete_opening, get_score_breakdown,
    get_candidate_by_phone_and_opening,
    get_user_by_username, get_user_by_id,
    create_user, list_users, delete_user,
    toggle_user_active, update_user_password, count_admins,
    schedule_retention_sequence,
    get_due_messages, mark_message_sent, mark_message_failed,
    get_all_retention_candidates, get_retention_timeline,
    get_silent_candidates, log_silent_candidate,
)
from app.notifications import send_hr_alert
from app.database import init_new_tables

# Import new feature routers
from app.screening import router as screening_router
from app.interview import router as interview_router

app = FastAPI(
    title="Cogito Tech Hiring API",
    description="Automated candidate scoring and pipeline management",
    version="2.0.0",
)

_ALLOWED_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS or ["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH"],
    allow_headers=["Content-Type", "X-API-Key"],
)

templates = Jinja2Templates(directory="app/templates")

app.include_router(screening_router)
app.include_router(interview_router)

STATUS_OPTIONS = [
    "New", "Shortlisted", "On Hold",
    "Background Check", "Hired", "Rejected",
]

_API_KEY = os.getenv("API_KEY", "")

JOB_TYPE_LABELS = {
    "general":          "General",
    "data_entry":       "Data Entry Executive",
    "customer_support": "Customer Support Executive",
    "telecalling":      "Telecalling / Tele-sales",
    "back_office":      "Back Office Executive",
    "sales":            "Sales Executive",
    "team_lead":        "Team Leader",
}


def _require_api_key(request: Request):
    if get_user(request):
        return
    if _API_KEY and request.headers.get("X-API-Key") == _API_KEY:
        return
    raise HTTPException(status_code=401, detail="Unauthorized")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("X-XSS-Protection", "1; mode=block")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


@app.on_event("startup")
def startup_seed():
    """Create the initial admin user if no admin exists yet."""
    init_new_tables()
    if count_admins() > 0:
        return
    username = HR_USER or "admin"
    password = HR_PASS or "cogito@2024"
    if get_user_by_username(username):
        return
    create_user({
        "username":      username,
        "password_hash": hash_password(password),
        "full_name":     "System Administrator",
        "email":         "",
        "role":          "admin",
        "created_by":    "system",
    })
    print(f"[Cogito] Admin user '{username}' created from environment variables.")


# ── Auth ────────────────────────────────────────────────────────────────────────

@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    info = get_user_info(request)
    if info:
        return RedirectResponse("/admin" if info.get("role") == "admin" else "/hr", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/login", response_class=HTMLResponse)
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    user_record = get_user_by_username(username.strip())
    if user_record and user_record.get("is_active") and verify_password(password, user_record["password_hash"]):
        role = user_record["role"]
        token = make_token(username.strip(), role)
        redirect_url = "/admin" if role == "admin" else "/hr"
        resp = RedirectResponse(redirect_url, status_code=302)
        resp.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=EXPIRE_H * 3600)
        return resp
    return templates.TemplateResponse("login.html", {
        "request": request, "error": "Incorrect username or password."
    })


@app.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=302)
    resp.delete_cookie(COOKIE)
    return resp


# ── Root ─────────────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def root(request: Request):
    info = get_user_info(request)
    if info:
        return RedirectResponse("/admin" if info.get("role") == "admin" else "/hr", status_code=302)
    return RedirectResponse("/login", status_code=302)


# ── Admin Dashboard ───────────────────────────────────────────────────────────────

@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request, created: str = None, error: str = None):
    info, redir = check_admin(request)
    if redir:
        return redir

    users    = list_users()
    openings = get_all_openings()
    total_candidates = total_hired = 0
    for o in openings:
        candidates = get_all_candidates(str(o["opening_id"]))
        total_candidates += len(candidates)
        total_hired      += sum(1 for c in candidates if c.get("status") == "Hired")

    return templates.TemplateResponse("admin_dashboard.html", {
        "request":           request,
        "user":              info["username"],
        "role":              "admin",
        "users":             users,
        "total_openings":    len(openings),
        "total_candidates":  total_candidates,
        "total_hired":       total_hired,
        "total_hr_users":    len([u for u in users if u["role"] == "hr"]),
        "created":           created,
        "error":             error,
    })


@app.post("/admin/users/create", response_class=RedirectResponse)
async def admin_create_user(
    request: Request,
    username:  str = Form(...),
    full_name: str = Form(...),
    email:     str = Form(""),
    password:  str = Form(...),
    role:      str = Form("hr"),
):
    info, redir = check_admin(request)
    if redir:
        return redir
    if role not in ("hr", "admin"):
        role = "hr"
    if get_user_by_username(username.strip()):
        return RedirectResponse("/admin?error=username_taken", status_code=303)
    create_user({
        "username":      username.strip(),
        "password_hash": hash_password(password),
        "full_name":     full_name.strip(),
        "email":         email.strip(),
        "role":          role,
        "created_by":    info["username"],
    })
    return RedirectResponse("/admin?created=1", status_code=303)


@app.post("/admin/users/{user_id}/delete", response_class=RedirectResponse)
def admin_delete_user(request: Request, user_id: int):
    info, redir = check_admin(request)
    if redir:
        return redir
    target = get_user_by_id(user_id)
    if target and target["role"] == "admin" and count_admins() <= 1:
        return RedirectResponse("/admin?error=last_admin", status_code=303)
    if target and target["username"] == info["username"]:
        return RedirectResponse("/admin?error=self_delete", status_code=303)
    delete_user(user_id)
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/users/{user_id}/toggle", response_class=RedirectResponse)
def admin_toggle_user(request: Request, user_id: int):
    info, redir = check_admin(request)
    if redir:
        return redir
    target = get_user_by_id(user_id)
    if target and target["username"] == info["username"]:
        return RedirectResponse("/admin?error=self_disable", status_code=303)
    toggle_user_active(user_id)
    return RedirectResponse("/admin", status_code=303)


@app.post("/admin/users/{user_id}/password", response_class=RedirectResponse)
async def admin_reset_password(
    request:      Request,
    user_id:      int,
    new_password: str = Form(...),
):
    info, redir = check_admin(request)
    if redir:
        return redir
    if len(new_password) < 6:
        return RedirectResponse("/admin?error=short_password", status_code=303)
    update_user_password(user_id, hash_password(new_password))
    return RedirectResponse("/admin", status_code=303)


# ── HR Dashboard ─────────────────────────────────────────────────────────────────

@app.get("/hr", response_class=HTMLResponse)
def hr_dashboard(request: Request, created: str = None):
    user, redir = check_auth(request)
    if redir:
        return redir

    info = get_user_info(request)
    role = info.get("role", "hr") if info else "hr"

    openings = get_all_openings()
    total_candidates = total_hired = 0

    for o in openings:
        candidates  = get_all_candidates(str(o["opening_id"]))
        eligible    = [c for c in candidates if str(c.get("eligible", "")).lower() == "true"]
        shortlisted = [c for c in candidates if c.get("status") == "Shortlisted"]
        hired       = [c for c in candidates if c.get("status") == "Hired"]
        rejected    = [c for c in candidates if c.get("status") in ("Rejected", "Auto-Rejected")]
        o["stats"] = {
            "total": len(candidates), "eligible": len(eligible),
            "shortlisted": len(shortlisted), "hired": len(hired),
            "rejected": len(rejected),
        }
        total_candidates += len(candidates)
        total_hired      += len(hired)

    return templates.TemplateResponse("hr_dashboard.html", {
        "request":           request,
        "user":              user,
        "role":              role,
        "openings":          openings,
        "created_id":        created,
        "base_url":          str(request.base_url).rstrip("/"),
        "total_openings":    len(openings),
        "total_candidates":  total_candidates,
        "total_hired":       total_hired,
        "job_type_labels":   JOB_TYPE_LABELS,
    })


@app.post("/hr/opening/{opening_id}/edit", response_class=RedirectResponse)
def hr_edit_opening(
    request:          Request,
    opening_id:       str,
    title:            str = Form(...),
    shift_type:       str = Form(...),
    joining_deadline: str = Form(...),
    location:         str = Form("Noida"),
    positions:        int = Form(1),
    status:           str = Form("Open"),
    job_type:         str = Form("general"),
):
    user, redir = check_auth(request)
    if redir:
        return redir
    _VALID_OPENING_STATUSES = {"Open", "Closed", "On Hold"}
    if status not in _VALID_OPENING_STATUSES:
        raise HTTPException(400, f"Invalid status. Must be one of: {', '.join(_VALID_OPENING_STATUSES)}")
    update_opening(opening_id, {
        "title":            title,
        "shift_type":       shift_type,
        "joining_deadline": joining_deadline,
        "location":         location,
        "positions":        positions,
        "status":           status,
        "job_type":         job_type if job_type in JOB_TYPE_LABELS else "general",
    })
    return RedirectResponse("/hr", status_code=303)


@app.post("/hr/opening", response_class=RedirectResponse)
def hr_create_opening(
    request:          Request,
    title:            str = Form(...),
    shift_type:       str = Form(...),
    joining_deadline: str = Form(...),
    location:         str = Form("Noida"),
    positions:        int = Form(1),
    job_type:         str = Form("general"),
):
    user, redir = check_auth(request)
    if redir:
        return redir
    opening = create_opening({
        "title":            title,
        "shift_type":       shift_type,
        "joining_deadline": joining_deadline,
        "location":         location,
        "positions":        positions,
        "created_by":       user,
        "job_type":         job_type if job_type in JOB_TYPE_LABELS else "general",
    })
    return RedirectResponse(f"/hr?created={opening['opening_id']}", status_code=303)


# ── Opening Detail (ranked candidates) ──────────────────────────────────────────

@app.get("/hr/opening/{opening_id}", response_class=HTMLResponse)
def hr_opening(request: Request, opening_id: str, status_filter: str = "all"):
    user, redir = check_auth(request)
    if redir:
        return redir

    info = get_user_info(request)
    role = info.get("role", "hr") if info else "hr"

    opening = get_opening_by_id(opening_id)
    if not opening:
        raise HTTPException(404, "Opening not found")

    all_candidates = get_all_candidates(opening_id)

    rank = 1
    for c in all_candidates:
        if str(c.get("eligible", "")).lower() == "true" and c.get("status") != "Auto-Rejected":
            c["rank"] = rank
            rank += 1
        else:
            c["rank"] = None

    status_counts = {"all": len(all_candidates)}
    for s in STATUS_OPTIONS + ["Auto-Rejected"]:
        status_counts[s] = sum(1 for c in all_candidates if c.get("status") == s)

    notice_period_candidates = [
        c for c in all_candidates
        if c.get("flags_raw") and "NOTICE_PERIOD_EXCEEDED" in c.get("flags_raw", "")
    ]
    notice_period_count = len(notice_period_candidates)

    if status_filter == "notice_period":
        display = notice_period_candidates
    elif status_filter != "all":
        display = [c for c in all_candidates if c.get("status") == status_filter]
    else:
        display = all_candidates

    # Parse custom interview questions for the template
    import json as _json
    raw_iq = opening.get("interview_questions_json") or ""
    try:
        interview_questions = _json.loads(raw_iq) if raw_iq else []
    except Exception:
        interview_questions = []

    from app.interview import DEFAULT_QUESTIONS as _DEFAULT_QUESTIONS

    return templates.TemplateResponse("hr_opening.html", {
        "request":              request,
        "user":                 user,
        "role":                 role,
        "opening":              opening,
        "candidates":           display,
        "status_counts":        status_counts,
        "status_filter":        status_filter,
        "status_options":       STATUS_OPTIONS,
        "eligible_count":       sum(1 for c in all_candidates if str(c.get("eligible", "")).lower() == "true"),
        "shortlisted_count":    status_counts.get("Shortlisted", 0),
        "hired_count":          status_counts.get("Hired", 0),
        "notice_period_count":  notice_period_count,
        "base_url":             str(request.base_url).rstrip("/"),
        "interview_questions":  interview_questions or _DEFAULT_QUESTIONS,
        "screening_notes":      opening.get("screening_notes", ""),
    })


# ── Custom Questions Management ─────────────────────────────────────────────────

@app.post("/hr/opening/{opening_id}/questions")
async def hr_save_questions(opening_id: str, request: Request):
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    opening = get_opening_by_id(opening_id)
    if not opening:
        raise HTTPException(404, "Opening not found")
    body = await request.json()
    questions = body.get("questions", [])
    screening_notes = body.get("screening_notes", "")
    import json as _json
    update_opening(opening_id, {
        "interview_questions_json": _json.dumps([q for q in questions if q.strip()]),
        "screening_notes": screening_notes.strip(),
    })
    return {"success": True, "questions_count": len(questions)}


# ── HR Status Update (AJAX from opening detail page) ────────────────────────────

@app.post("/hr/candidate/{row_id}/status")
def hr_update_status(row_id: str, request: Request, body: StatusUpdateRequest):
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    c = get_candidate_by_id(row_id)
    if not c:
        raise HTTPException(404, "Candidate not found")
    try:
        update_candidate_row(row_id, {"status": body.status, "status_note": body.note})
    except ValueError as e:
        raise HTTPException(404, str(e))
    append_audit_row(row_id, "STATUS_CHANGED", body.changed_by or user, {
        "from": c.get("status"), "to": body.status, "note": body.note,
    })
    if body.status == "Hired":
        try:
            joining_date = c.get("applied_at", "")[:10] or ""
            schedule_retention_sequence(
                row_id,
                c.get("email", ""),
                c.get("name", ""),
                joining_date,
            )
        except Exception as e:
            print(f"[RETENTION SCHEDULE ERROR] {e}")
    return {"row_id": row_id, "status": body.status}


# ── Delete Opening ───────────────────────────────────────────────────────────────

@app.post("/hr/opening/{opening_id}/delete", response_class=RedirectResponse)
def hr_delete_opening(request: Request, opening_id: str):
    user, redir = check_auth(request)
    if redir:
        return redir
    try:
        delete_opening(opening_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    return RedirectResponse("/hr", status_code=303)


# ── Score Breakdown (AJAX) ───────────────────────────────────────────────────────

@app.get("/hr/candidate/{row_id}/breakdown")
def candidate_breakdown(row_id: str, request: Request):
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)
    bd = get_score_breakdown(row_id)
    if not bd:
        raise HTTPException(404, "Breakdown not found")
    return bd


# ── Test Email (debug) ───────────────────────────────────────────────────────────

@app.get("/hr/test-email")
def test_email(request: Request):
    user, redir = check_auth(request)
    if redir:
        return redir
    result = send_hr_alert(
        subject="[Cogito Hiring] Test Email",
        body="This is a test email from your Cogito Tech Hiring Platform.\nIf you receive this, SMTP is working correctly.",
        escalate_to="recruiter",
    )
    return result


# ── Health ───────────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


# ── Candidate Application Form (public) ─────────────────────────────────────────

@app.get("/apply/{opening_id}", response_class=HTMLResponse)
def apply_form(request: Request, opening_id: str):
    opening = get_opening_by_id(opening_id)
    if not opening:
        return templates.TemplateResponse("apply_error.html", {
            "request": request,
            "message": "This application link is invalid or the opening no longer exists.",
        })
    if str(opening.get("status", "Open")).lower() != "open":
        return templates.TemplateResponse("apply_error.html", {
            "request": request,
            "message": f"Applications for '{opening['title']}' are currently closed.",
        })
    return templates.TemplateResponse("apply.html", {
        "request": request,
        "opening": opening,
        "job_type_labels": JOB_TYPE_LABELS,
    })


@app.post("/apply/{opening_id}", response_class=HTMLResponse)
async def apply_submit(request: Request, opening_id: str, background_tasks: BackgroundTasks):
    opening = get_opening_by_id(opening_id)
    if not opening:
        return templates.TemplateResponse("apply_error.html", {
            "request": request,
            "message": "Opening not found. Please contact HR for a valid link.",
        })

    try:
        form_data = await request.form()
        data = {k: v for k, v in form_data.items()}
        data["opening_id"] = opening_id

        for bool_field in ["family_in_ncr", "has_diploma_or_certification",
                            "has_ongoing_degree", "comfortable_rotating_sundays"]:
            data[bool_field] = bool_field in form_data

        shift = (opening.get("shift_type") or "day").lower()
        data["comfortable_night_shift"] = (
            ("comfortable_night_shift" in form_data)
            if shift in ("night", "rotational")
            else None
        )

        data["notice_period_days"] = int(data.get("notice_period_days") or 0)

        # Collect job-type specific additional fields
        job_type = opening.get("job_type", "general")
        additional: dict = {}
        if job_type in ("customer_support", "telecalling"):
            langs = form_data.getlist("languages") if hasattr(form_data, "getlist") else []
            additional["languages"] = langs
            additional["english_comfortable"] = "english_comfortable" in form_data
        elif job_type == "sales":
            additional["owns_vehicle"] = "owns_vehicle" in form_data
            additional["vehicle_type"] = data.get("vehicle_type", "")
        elif job_type == "data_entry":
            additional["typing_speed"] = data.get("typing_speed", "")
        elif job_type == "team_lead":
            additional["years_experience"] = data.get("years_experience", "0")
        data["additional_info"] = json.dumps(additional) if additional else ""

        phone = data.get("phone", "").strip()
        if phone and get_candidate_by_phone_and_opening(phone, opening_id):
            return templates.TemplateResponse("apply_error.html", {
                "request": request,
                "message": "You have already applied for this opening. Our HR team will review your application and reach out if shortlisted.",
            })

        score_result = score_candidate(data, opening)
        flags        = generate_flags(data, opening, score_result)
        row_id       = append_candidate_row(data, opening, score_result, flags)

        background_tasks.add_task(_post_submit_alerts, row_id, score_result, flags, opening)

        return templates.TemplateResponse("apply_success.html", {
            "request": request, "opening": opening,
            "eligible": score_result["eligible"],
        })

    except Exception as e:
        print(f"[APPLY ERROR] {e}")
        return templates.TemplateResponse("apply_error.html", {
            "request": request,
            "message": "Something went wrong saving your application. Please try again or contact HR.",
        })


def _post_submit_alerts(row_id, score_result, flags, opening):
    try:
        for flag in flags:
            if flag["type"] in ("ESCALATE", "HARD_REJECT"):
                send_hr_alert(
                    subject=f"[Cogito Hiring] {flag['type']}: {flag['code']}",
                    body=f"Candidate row {row_id}\nOpening: {opening['title']}\n\n{flag['message']}",
                    escalate_to=flag.get("escalate_to") or "recruiter",
                )
        # Auto-trigger screening email if env var set and candidate is eligible
        if os.getenv("WHATSAPP_TRIGGER", "manual") == "auto" and score_result.get("eligible"):
            try:
                from app.database import get_candidate_by_id
                from app.email_service import send_email
                candidate = get_candidate_by_id(row_id)
                if candidate and candidate.get("email"):
                    base_url = os.getenv("INTERVIEW_BASE_URL", "https://your-app.railway.app")
                    company = os.getenv("COMPANY_NAME", "Cogito Tech")
                    screen_link = f"{base_url}/screen/{row_id}"
                    name = (candidate.get("name") or "").split()[0]
                    html = f"""<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;border:1px solid #e5e7eb">
                    <div style="background:#1d4ed8;padding:20px 30px">
                      <h1 style="color:white;margin:0;font-size:20px;font-weight:600">{company}</h1></div>
                    <div style="padding:30px;background:#fff;color:#374151;font-size:15px;line-height:1.8">
                      <p>Namaste {name} ji,</p>
                      <p>{company} mein apply karne ke liye bahut shukriya! Aapka application humein mila.</p>
                      <p>Hum aapko ek short initial screening ke liye invite karna chahte hain — sirf <strong>5 minute</strong> lagenge aur yeh aapke phone pe hi ho sakta hai.</p>
                      <div style="text-align:center;margin:24px 0">
                        <a href="{screen_link}" style="background:#1d4ed8;color:white;padding:14px 28px;
                           text-decoration:none;border-radius:6px;font-size:16px;font-weight:600;display:inline-block">
                          Screening Shuru Karein</a></div>
                      <p style="color:#6b7280;font-size:13px">Yeh link mobile pe bhi kaam karta hai.</p>
                      <p>Koi sawaal ho toh reply karein.</p>
                      <p>Dhanyawad,<br><strong>{company} HR Team</strong></p>
                    </div>
                    <div style="padding:14px 30px;background:#f9fafb;font-size:12px;color:#6b7280;text-align:center;border-top:1px solid #e5e7eb">
                      {company} | Yeh ek automated message hai.
                    </div></div>"""
                    send_email(
                        candidate["email"],
                        f"{company} — Aapka Screening Link",
                        html
                    )
            except Exception as e2:
                print(f"[SCREENING EMAIL ERROR] {e2}")
    except Exception as e:
        print(f"[ALERT ERROR] {e}")


# ── Openings API (public read) ────────────────────────────────────────────────────

@app.get("/openings")
def list_openings():
    return get_all_openings()


@app.get("/openings/{opening_id}")
def get_opening(opening_id: str):
    o = get_opening_by_id(opening_id)
    if not o:
        raise HTTPException(404, "Opening not found")
    return o


@app.post("/openings", status_code=201, dependencies=[Depends(_require_api_key)])
def add_opening(data: dict):
    for f in ["title", "shift_type", "joining_deadline", "created_by"]:
        if not data.get(f):
            raise HTTPException(400, f"Missing field: {f}")
    return create_opening(data)


# ── Candidate Submission (Apps Script webhook) ───────────────────────────────────

@app.post("/submit", status_code=201)
async def submit_candidate(payload: CandidateSubmission, background_tasks: BackgroundTasks):
    opening = get_opening_by_id(payload.opening_id)
    if not opening:
        raise HTTPException(400, f"Opening '{payload.opening_id}' not found")

    data         = payload.model_dump()
    score_result = score_candidate(data, opening)
    flags        = generate_flags(data, opening, score_result)
    row_id       = append_candidate_row(data, opening, score_result, flags)

    background_tasks.add_task(_post_submit_alerts, row_id, score_result, flags, opening)

    return {
        "row_id": row_id,
        "eligible": score_result["eligible"],
        "score": score_result.get("final_score", 0),
        "flags": [f["code"] for f in flags],
        "message": (
            "Application submitted and scored successfully."
            if score_result["eligible"]
            else score_result.get("reject_reason", "Not eligible")
        ),
    }


# ── HR Actions API (protected) ─────────────────────────────────────────────────────

@app.get("/candidates", dependencies=[Depends(_require_api_key)])
def list_candidates(opening_id: str = None, status: str = None):
    candidates = get_all_candidates(opening_id)
    if status:
        candidates = [c for c in candidates if c.get("status") == status]
    return candidates


@app.get("/candidates/{row_id}", dependencies=[Depends(_require_api_key)])
def get_candidate(row_id: str):
    c = get_candidate_by_id(row_id)
    if not c:
        raise HTTPException(404, "Candidate not found")
    return c


@app.patch("/candidates/{row_id}/status", dependencies=[Depends(_require_api_key)])
def update_status(row_id: str, body: StatusUpdateRequest):
    c = get_candidate_by_id(row_id)
    if not c:
        raise HTTPException(404, "Candidate not found")
    try:
        update_candidate_row(row_id, {"status": body.status, "status_note": body.note})
    except ValueError as e:
        raise HTTPException(404, str(e))
    append_audit_row(row_id, "STATUS_CHANGED", body.changed_by, {
        "from": c.get("status"), "to": body.status, "note": body.note,
    })
    return {"row_id": row_id, "status": body.status}


@app.post("/candidates/{row_id}/override", dependencies=[Depends(_require_api_key)])
def override_score(row_id: str, body: OverrideRequest):
    c = get_candidate_by_id(row_id)
    if not c:
        raise HTTPException(404, "Candidate not found")

    old_final = int(c.get("final_score", 0))
    old_adj   = int(c.get("hr_adjustment", 0))
    new_adj   = old_adj + body.adjustment
    new_final = int(c.get("system_score", 0)) + new_adj

    try:
        update_candidate_row(row_id, {
            "hr_adjustment": new_adj, "final_score": new_final,
            "override_reason": body.reason,
        })
    except ValueError as e:
        raise HTTPException(404, str(e))

    append_audit_row(row_id, "SCORE_OVERRIDDEN", body.overridden_by, {
        "adjustment": body.adjustment, "reason": body.reason,
        "old_score": old_final, "new_score": new_final,
        "large_override": abs(body.adjustment) > 15,
    })

    if abs(body.adjustment) > 15:
        send_hr_alert(
            subject=f"[Cogito Hiring] Large Score Override on row {row_id}",
            body=f"Override by {body.overridden_by}: {body.adjustment:+d} pts\nReason: {body.reason}\nNew score: {new_final}",
            escalate_to="senior_hr",
        )

    return {"row_id": row_id, "new_final_score": new_final, "hr_adjustment": new_adj}


# ── Reports ──────────────────────────────────────────────────────────────────────

@app.get("/reports/opening/{opening_id}", dependencies=[Depends(_require_api_key)])
def opening_report(opening_id: str):
    from app.reports import build_opening_report
    if not get_opening_by_id(opening_id):
        raise HTTPException(404, "Opening not found")
    return build_opening_report(opening_id)


@app.get("/reports/stale", dependencies=[Depends(_require_api_key)])
def stale_report(days: int = 7):
    from app.reports import get_stale_candidates
    return {"stale_candidates": get_stale_candidates(days), "threshold_days": days}


@app.get("/reports/pipeline-triggers/{opening_id}", dependencies=[Depends(_require_api_key)])
def pipeline_triggers(opening_id: str):
    opening = get_opening_by_id(opening_id)
    if not opening:
        raise HTTPException(404, "Opening not found")
    triggers = generate_pipeline_triggers(get_all_candidates(opening_id), opening)
    return {"triggers": triggers}


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


# ── Interview Results (HR panel) ──────────────────────────────────────────────────

@app.get("/hr/candidate/{row_id}/interview")
def candidate_interview_data(row_id: str, request: Request):
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    import json as _json
    from app.database import get_interview_session_by_candidate, get_screening_session_by_candidate

    candidate = get_candidate_by_id(row_id)
    form_score = float(candidate.get("final_score", 0)) if candidate else 0

    # ── Screening data (always included) ──
    sc = get_screening_session_by_candidate(row_id)
    screening_score = 0.0
    screening_data = None
    if sc:
        try:
            step_scores = _json.loads(sc.get("step_scores_json", "{}"))
            screening_score = float(step_scores.get("final", {}).get("screening_score", 0))
            flags = step_scores.get("final", {}).get("flag_codes", [])
            sc_summary = step_scores.get("final", {}).get("summary", "")
        except Exception:
            flags = []
            sc_summary = ""
        conv = []
        try:
            conv = _json.loads(sc.get("conversation_json", "[]"))
        except Exception:
            pass
        screening_data = {
            "session_id": sc.get("session_id", ""),
            "status": sc.get("status", ""),
            "score": round(screening_score, 1),
            "flags": flags,
            "summary": sc_summary,
            "step": sc.get("current_step", 0),
            "conversation": conv,
            "interview_session_id": sc.get("interview_session_id", ""),
        }

    # ── Interview data ──
    iv = get_interview_session_by_candidate(row_id)
    if not iv:
        return JSONResponse({
            "has_interview": False,
            "has_screening": screening_data is not None,
            "screening": screening_data,
            "form_score": form_score,
        })

    answers = []
    try:
        answers = _json.loads(iv.get("answers_json", "[]"))
    except Exception:
        pass

    dim_scores = {}
    try:
        dim_scores = _json.loads(iv.get("dimension_scores_json", "{}"))
    except Exception:
        pass

    dim_sum = sum(dim_scores.get(k, 0) for k in [
        "commute_reliability", "job_fit_awareness", "commitment_signal",
        "communication_clarity", "family_support"
    ])
    video_score = (dim_sum / 50) * 100 if dim_sum else 0
    combined = (form_score * 0.40) + (screening_score * 0.20) + (video_score * 0.40)

    return {
        "has_interview": True,
        "has_screening": screening_data is not None,
        "screening": screening_data,
        "interview_status": iv.get("status", "pending"),
        "interview_session_id": iv.get("session_id", ""),
        "recommendation": iv.get("recommendation", ""),
        "summary": iv.get("summary", ""),
        "hindi_summary": iv.get("hindi_summary", ""),
        "dimension_scores": dim_scores,
        "answers": answers,
        "form_score": form_score,
        "screening_score": screening_score,
        "video_score": round(video_score, 1),
        "combined_score": round(combined, 1),
        "completed_at": iv.get("completed_at", ""),
    }


@app.post("/hr/candidate/{row_id}/create-interview")
def hr_create_interview(row_id: str, request: Request):
    """Create interview session for a candidate (without sending email). HR copies the link manually."""
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    from app.database import get_interview_session_by_candidate, create_interview_session
    candidate = get_candidate_by_id(row_id)
    if not candidate:
        raise HTTPException(404, "Candidate not found")

    existing = get_interview_session_by_candidate(row_id)
    if existing:
        base_url = os.getenv("INTERVIEW_BASE_URL", "")
        return {
            "created": False,
            "session_id": existing["session_id"],
            "interview_link": f"{base_url}/interview/{existing['session_id']}",
            "note": "Interview session already exists",
        }

    iv = create_interview_session({"candidate_id": row_id})
    base_url = os.getenv("INTERVIEW_BASE_URL", "")
    interview_link = f"{base_url}/interview/{iv['session_id']}"

    update_candidate_row(row_id, {"status": "Shortlisted"})
    append_audit_row(row_id, "INTERVIEW_CREATED", user, {"session_id": iv["session_id"]})

    return {
        "created": True,
        "session_id": iv["session_id"],
        "interview_link": interview_link,
    }


# ── HR Test Endpoints ─────────────────────────────────────────────────────────────

_EMAIL_TEST_TYPES = [
    "basic", "screening_pass", "screening_fail",
    "interview_shortlist", "interview_review", "interview_reject",
    "retention_offer", "retention_day3", "retention_day7", "retention_day30",
    "retention_silent1", "hr_alert",
]

@app.get("/hr/test-email")
def hr_test_email(request: Request, to: str = None, type: str = "basic"):
    user, redir = check_auth(request)
    if redir:
        return redir
    from app.email_service import (
        send_email, send_screening_pass_email, send_screening_fail_email,
        send_interview_result_email, send_hr_alert_email,
    )
    from app.retention import _get_template_html, _get_template_subject, COMPANY as RET_COMPANY
    recipient = to or os.getenv("EMAIL_RECRUITER", "")
    if not recipient:
        return JSONResponse({"success": False, "error": "No recipient — pass ?to=email or set EMAIL_RECRUITER"})

    test_name = "Test Candidate"
    base_url = os.getenv("INTERVIEW_BASE_URL", "https://your-app.railway.app")
    ok = False

    if type == "screening_pass":
        ok = send_screening_pass_email(recipient, test_name, f"{base_url}/interview/test-session-id")
    elif type == "screening_fail":
        ok = send_screening_fail_email(recipient, test_name)
    elif type == "interview_shortlist":
        ok = send_interview_result_email(recipient, test_name, "Shortlist",
            "Based on your interview, you performed well across all evaluated dimensions.")
    elif type == "interview_review":
        ok = send_interview_result_email(recipient, test_name, "Review",
            "Your interview responses are currently under detailed review by our HR team.")
    elif type == "interview_reject":
        ok = send_interview_result_email(recipient, test_name, "Reject", "")
    elif type.startswith("retention_"):
        key_map = {
            "retention_offer": "day_0_offer",
            "retention_day3": "day_3_preview",
            "retention_day7": "day_7_retention",
            "retention_day30": "day_30_retention",
            "retention_silent1": "silent_1",
        }
        key = key_map.get(type, "day_0_offer")
        subject = _get_template_subject(key)
        html = _get_template_html(key, test_name)
        company = os.getenv("COMPANY_NAME", "Cogito Tech")
        ok = send_email(recipient, f"{company} — {subject}", html)
    elif type == "hr_alert":
        ok = send_hr_alert_email(
            "[Cogito Hiring] TEST — HR Alert",
            "Candidate: Test Candidate\nEmail: test@example.com\n\nThis is a test HR alert email.",
        )
    else:
        ok = send_email(
            recipient,
            "Cogito Tech — Email System Test",
            "<p style='font-family:Arial;padding:20px'>This is a basic connectivity test from your Cogito Tech Hiring Platform. Email is working correctly.</p>",
            "Basic email test from Cogito Tech Hiring Platform.",
        )

    return JSONResponse({"success": ok, "to": recipient, "type": type,
                         "available_types": _EMAIL_TEST_TYPES})


@app.get("/hr/test-llm")
def hr_test_llm(request: Request):
    user, redir = check_auth(request)
    if redir:
        return redir
    from app import llm
    result = llm.chat(
        messages=[{"role": "user", "content": "Say hello in Hindi in one sentence."}]
    )
    return JSONResponse({"response": result, "model": os.getenv("LLM_MODEL", "llama-3.1-8b-instant")})


@app.get("/hr/send-all-test-emails")
def hr_send_all_test_emails(request: Request, to: str = None):
    """Send every email template (all 16 retention + all transactional) to a specified address."""
    user, redir = check_auth(request)
    if redir:
        return redir

    from app.email_service import (
        send_email, send_screening_pass_email, send_screening_fail_email,
        send_interview_result_email, send_hr_alert_email,
    )
    from app.retention import send_all_templates_to

    recipient = to or os.getenv("EMAIL_RECRUITER", "")
    if not recipient:
        return JSONResponse({
            "error": "Pass ?to=your@email.com in the URL",
            "example": "/hr/send-all-test-emails?to=you@example.com"
        }, status_code=400)

    company = os.getenv("COMPANY_NAME", "Cogito Tech")
    base_url = os.getenv("INTERVIEW_BASE_URL", "https://your-app.railway.app")
    test_name = "Shivam (Test)"
    results = []

    # ── Transactional emails ────────────────────────────────────────────────────
    ok = send_screening_pass_email(recipient, test_name, f"{base_url}/interview/test-xxx")
    results.append({"type": "screening_pass", "subject": "Aapka Interview Link", "sent": ok})

    ok = send_screening_fail_email(recipient, test_name)
    results.append({"type": "screening_fail", "subject": "Application Update", "sent": ok})

    ok = send_interview_result_email(recipient, test_name, "Shortlist",
        "Aapne bahut achha interview diya — hum aapko next steps ke baare mein soon contact karenge.")
    results.append({"type": "interview_shortlist", "subject": "Interview Result — Shortlist", "sent": ok})

    ok = send_interview_result_email(recipient, test_name, "Review",
        "Aapka interview detailed review mein hai — 2-3 working days mein update milega.")
    results.append({"type": "interview_review", "subject": "Interview Result — Review", "sent": ok})

    ok = send_interview_result_email(recipient, test_name, "Reject", "")
    results.append({"type": "interview_reject", "subject": "Interview Result — Not Selected", "sent": ok})

    ok = send_hr_alert_email(
        f"[{company}] TEST — HR Alert: Candidate Review Required",
        f"Candidate: {test_name}\nEmail: {recipient}\nScreening Score: 72\nFlags: LOCATION_RISK\n\nSummary: Test alert — candidate requires manual review.\nInterview link: {base_url}/interview/test-xxx",
    )
    results.append({"type": "hr_alert", "subject": "HR Internal Alert", "sent": ok})

    # ── All 16 retention templates ─────────────────────────────────────────────
    retention_results = send_all_templates_to(recipient, test_name)
    for r in retention_results:
        results.append({"type": f"retention_{r['key']}", "subject": r["subject"], "sent": r["sent"]})

    sent_count = sum(1 for r in results if r["sent"])
    failed_count = len(results) - sent_count

    return JSONResponse({
        "summary": f"{sent_count} sent, {failed_count} failed — {len(results)} total emails",
        "recipient": recipient,
        "results": results,
    })


# ── Internal Cron Endpoint ─────────────────────────────────────────────────────────

_INTERNAL_KEY = os.getenv("INTERNAL_API_KEY", "")


@app.post("/internal/send-due-messages")
def send_due_messages(request: Request):
    provided_key = request.headers.get("X-Internal-Key", "")
    if _INTERNAL_KEY and provided_key != _INTERNAL_KEY:
        raise HTTPException(401, "Unauthorized")

    from app.retention import send_retention_message, check_silent_candidates
    messages = get_due_messages()
    sent = failed = 0
    for msg in messages:
        try:
            ok = send_retention_message(msg)
            if ok:
                mark_message_sent(msg["id"])
                sent += 1
            else:
                mark_message_failed(msg["id"])
                failed += 1
        except Exception as e:
            print(f"[CRON ERROR] {e}")
            mark_message_failed(msg["id"])
            failed += 1

    silent_detected = 0
    try:
        silent_detected = check_silent_candidates()
    except Exception as e:
        print(f"[SILENT CHECK ERROR] {e}")

    return {"sent": sent, "failed": failed, "silent_detected": silent_detected}


# ── HR Retention Tracker ───────────────────────────────────────────────────────────

@app.get("/hr/retention-tracker", response_class=HTMLResponse)
def hr_retention_tracker(request: Request):
    user, redir = check_auth(request)
    if redir:
        return redir

    info = get_user_info(request)
    role = info.get("role", "hr") if info else "hr"

    retention_candidates = get_all_retention_candidates()
    timelines = {}
    candidates_map = {}
    for rc in retention_candidates:
        cid = rc["candidate_id"]
        timelines[cid] = get_retention_timeline(cid)
        c = get_candidate_by_id(cid)
        if c:
            candidates_map[cid] = c

    silent_log = get_silent_candidates()
    from datetime import datetime
    now = datetime.utcnow()
    for sc in silent_log:
        try:
            detected = datetime.strptime(sc["detected_at"], "%Y-%m-%d %H:%M:%S")
            sc["days_silent"] = (now - detected).days
        except Exception:
            sc["days_silent"] = None
        cid = sc.get("candidate_id", "")
        if cid and cid not in candidates_map:
            c = get_candidate_by_id(cid)
            if c:
                candidates_map[cid] = c

    return templates.TemplateResponse("hr_retention_tracker.html", {
        "request": request,
        "user": user,
        "role": role,
        "retention_candidates": retention_candidates,
        "timelines": timelines,
        "candidates_map": candidates_map,
        "silent_candidates": silent_log,
    })


@app.post("/hr/retention/send/{msg_id}")
def hr_send_retention_now(msg_id: int, request: Request):
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    from app.database import _conn, _row_to_dict
    from app.retention import send_retention_message
    con = _conn()
    row = con.execute("SELECT * FROM retention_messages WHERE id = ?", (msg_id,)).fetchone()
    con.close()
    if not row:
        raise HTTPException(404, "Message not found")

    msg = _row_to_dict(row)
    ok = send_retention_message(msg)
    if ok:
        mark_message_sent(msg_id)
        return {"success": True}
    else:
        mark_message_failed(msg_id)
        return {"success": False, "error": "Email send failed"}


@app.post("/hr/retention/resolve/{candidate_id}")
def hr_resolve_silent(candidate_id: str, request: Request):
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    from app.database import _conn
    con = _conn()
    with con:
        con.execute(
            "UPDATE silent_candidate_log SET resolved = 1, resolution = 'HR marked resolved' WHERE candidate_id = ?",
            (candidate_id,)
        )
    con.close()
    return {"success": True}


if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
