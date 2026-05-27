"""
Cogito Tech — Web Chat Screening (PIECE 1)
Routes: /screen/{candidate_id}, /hr/screening-queue
"""

import os
import json
import uuid
from datetime import datetime

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from app.database import (
    get_candidate_by_id,
    update_candidate_row,
    get_screening_session,
    get_screening_session_by_candidate,
    create_screening_session,
    update_screening_session,
    get_all_screening_sessions,
    create_interview_session,
    get_opening_by_id,
)
from app.auth import check_auth
from app import llm
from app.email_service import (
    send_screening_pass_email,
    send_screening_fail_email,
    send_hr_alert_email,
)

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

COMPANY = os.getenv("COMPANY_NAME", "Cogito Tech")
BASE_URL = os.getenv("INTERVIEW_BASE_URL", "https://your-app.railway.app")

SYSTEM_PROMPT = (
    f"You are a warm, friendly HR screening assistant for {COMPANY}, a BPO data annotation "
    "company in Noida, India. You are chatting with a job applicant on their phone. "
    "Respond in Hinglish (Hindi written in Roman script, mixed with English) unless the "
    "candidate writes in English — then switch to English and stay in English. "
    "Be conversational and human — like a friendly WhatsApp message, never formal HR language. "
    "Keep each reply under 3 sentences. Never mention you are an AI unless directly asked. "
    "Your job is to make the candidate comfortable while honestly assessing fit. "
    "NEVER end the conversation or tell the candidate they are rejected — always finish all steps "
    "and let HR make the final decision."
)


def _now():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def _build_step_context(step: int, name: str, lang: str, custom_notes: str = "") -> str:
    """Return additional context for the LLM based on current step."""
    custom_part = f"\n\nAdditional HR notes for this role: {custom_notes}" if custom_notes else ""
    contexts = {
        0: f"Step 0: Candidate just arrived. Greet warmly: 'Namaste {name} ji! Main {COMPANY} ki taraf se hoon. Aapka application mila — bahut achha laga! Bas 5 minute ki baat hai. Kya aap abhi baat kar sakte hain? (Feel free to reply in English too)'",
        1: f"Step 1: Candidate is ready to talk. Ask where they live and how they plan to commute daily. The office is at {COMPANY}, Sector 59, Noida.",
        2: f"Step 2: Acknowledge commute reply. If they live very far (another state or city) note it as LOCATION_RISK but continue anyway — do not end the chat. Ask: 'Is role mein mahine mein 1-2 baar Sunday ko bhi kaam hota hai — rotating basis pe. Kya aap comfortable hain?'",
        3: f"Step 3: Accept whatever the candidate says about Sundays — note their response positively or neutrally. Do NOT end the chat for any reason. Proceed to ask the reality-check question: 'Ek honest baat share karna chahta hoon — is kaam mein 8 ghante ek hi type ka kaam hoga: images label karna, text tag karna, data verify karna. Thoda repetitive hota hai. Kya aap iske liye ready hain?'",
        4: f"Step 4: Note the reality-check response. Ask: 'Agar offer mile — kya aap kam se kam 6 mahine tak kaam karne ka commitment de sakte hain?'",
        5: f"Step 5: Note commitment response. Send the aptitude test: 'Ek quick test — is list mein se galat entry dhundho:\nID001 - Rahul - Delhi\nID002 - Priya - Mumbai\nID003 - Amit - Delhi\nID0O4 - Sneha - Chennai\nKaunsi entry galat hai aur kyun?'",
        6: f"Step 6: Note aptitude response. Correct answer: ID0O4 uses letter O not number 0. Score 10 if correct, 5 if partially right, 0 if missed. Thank the candidate warmly: 'Bahut shukriya {name} ji! Aapne bahut achha participate kiya. Hum aapka response review karenge aur 24 ghante mein update denge.' Then include [FINAL_STEP] at the end of your message.",
    }
    return contexts.get(step, "Continue the conversation naturally based on where you left off.") + custom_part


def _run_final_scoring(session: dict, candidate: dict) -> dict:
    """Call LLM for final scoring after all steps."""
    conversation = json.loads(session.get("conversation_json", "[]"))
    conv_text = "\n".join(
        f"{'Candidate' if m['role'] == 'user' else 'HR'}: {m['content']}"
        for m in conversation
    )
    name = session.get("candidate_name", "")
    result_raw = llm.chat(
        messages=[{"role": "user", "content": f"Screening conversation for {name}:\n\n{conv_text}"}],
        system=(
            "You are an expert BPO hiring evaluator for a data annotation company in India. "
            "Analyze this screening conversation and return ONLY valid JSON with these keys: "
            "location_risk (integer 0-10, higher means more risk), sunday_ok (0 or 10), "
            "reality_acceptance (integer 0-10), commitment_score (integer 0-10), "
            "aptitude_signal (integer 0-10), overall_recommendation (string, exactly one of: "
            "'Pass', 'Review', 'Fail'), flag_codes (array of strings, choose any that apply from: "
            "LOCATION_RISK, EVASIVE_ANSWERS, LOW_COMMITMENT, REALITY_SHOCK, GOOD_APTITUDE), "
            "summary (string, one sentence in English describing the candidate)."
        ),
        json_mode=True,
    )
    try:
        scores = json.loads(result_raw)
    except Exception:
        scores = {
            "location_risk": 5, "sunday_ok": 10, "reality_acceptance": 5,
            "commitment_score": 5, "aptitude_signal": 5,
            "overall_recommendation": "Review", "flag_codes": [], "summary": "Could not evaluate.",
        }

    sunday_ok = scores.get("sunday_ok", 0)
    reality_acceptance = scores.get("reality_acceptance", 5)
    commitment_score = scores.get("commitment_score", 5)
    aptitude_signal = scores.get("aptitude_signal", 5)
    screening_score = ((sunday_ok + reality_acceptance + commitment_score + aptitude_signal) / 40) * 100
    scores["screening_score"] = round(screening_score, 1)
    return scores


def _apply_screening_result(session: dict, candidate: dict, scores: dict):
    """Update candidate status and create interview session based on scoring. No auto emails."""
    recommendation = scores.get("overall_recommendation", "Review")
    candidate_id = session["candidate_id"]
    candidate_email = session.get("candidate_email", "") or candidate.get("email", "")
    candidate_name = session.get("candidate_name", "") or candidate.get("name", "")

    interview_session_id = ""

    if recommendation == "Pass":
        update_candidate_row(candidate_id, {"status": "Shortlisted"})
        iv_session = create_interview_session({"candidate_id": candidate_id})
        interview_session_id = iv_session["session_id"]
        interview_link = f"{BASE_URL}/interview/{interview_session_id}"
        if candidate_email:
            send_screening_pass_email(candidate_email, candidate_name, interview_link)
        update_screening_session(session["session_id"], {
            "status": "passed",
            "interview_session_id": interview_session_id,
        })

    elif recommendation == "Fail":
        update_candidate_row(candidate_id, {"status": "On Hold"})
        update_screening_session(session["session_id"], {"status": "failed"})

    else:  # Review
        update_candidate_row(candidate_id, {"status": "On Hold"})
        iv_session = create_interview_session({"candidate_id": candidate_id})
        interview_session_id = iv_session["session_id"]
        summary_text = scores.get("summary", "")
        send_hr_alert_email(
            subject=f"[{COMPANY}] Review Required: {candidate_name}",
            body=f"Candidate: {candidate_name}\nEmail: {candidate_email}\n\nScreening Score: {scores.get('screening_score', 0)}\nFlags: {', '.join(scores.get('flag_codes', []))}\nSummary: {summary_text}\n\nInterview link: {BASE_URL}/interview/{interview_session_id}",
        )
        update_screening_session(session["session_id"], {
            "status": "passed",
            "interview_session_id": interview_session_id,
        })


# ── Public Routes ──────────────────────────────────────────────────────────────

@router.get("/screen/{candidate_id}", response_class=HTMLResponse)
def screening_page(request: Request, candidate_id: str):
    candidate = get_candidate_by_id(candidate_id)
    if not candidate:
        raise HTTPException(404, "Candidate not found")

    session = get_screening_session_by_candidate(candidate_id)
    conversation = []
    if session:
        try:
            conversation = json.loads(session.get("conversation_json", "[]"))
        except Exception:
            conversation = []

    first_name = (candidate.get("name") or "").split()[0]
    status = session.get("status", "active") if session else "none"
    interview_link = ""
    if session and session.get("interview_session_id"):
        interview_link = f"/interview/{session['interview_session_id']}"

    return templates.TemplateResponse("screening_chat.html", {
        "request": request,
        "candidate": candidate,
        "candidate_id": candidate_id,
        "first_name": first_name,
        "company": COMPANY,
        "session": session,
        "conversation": conversation,
        "status": status,
        "interview_link": interview_link,
    })


@router.post("/screen/{candidate_id}/start")
def screening_start(candidate_id: str, request: Request):
    candidate = get_candidate_by_id(candidate_id)
    if not candidate:
        raise HTTPException(404, "Candidate not found")

    existing = get_screening_session_by_candidate(candidate_id)
    if not existing:
        name = (candidate.get("name") or "").split()[0]
        greeting = (
            f"Namaste {name} ji! Main {COMPANY} ki taraf se hoon. "
            f"Aapka application mila — bahut achha laga! Bas 5 minute ki baat hai. "
            f"Kya aap abhi baat kar sakte hain? (Feel free to reply in English too)"
        )
        conversation = [{"role": "assistant", "content": greeting, "ts": _now()}]
        existing = create_screening_session({
            "candidate_id": candidate_id,
            "candidate_email": candidate.get("email", ""),
            "candidate_name": candidate.get("name", ""),
        })
        update_screening_session(existing["session_id"], {
            "conversation_json": json.dumps(conversation),
            "current_step": 1,
        })
        return {"reply": greeting, "step": 1, "status": "active"}
    else:
        conv = json.loads(existing.get("conversation_json", "[]"))
        last_msg = conv[-1]["content"] if conv else ""
        return {"reply": last_msg, "step": existing.get("current_step", 0), "status": existing.get("status", "active")}


@router.post("/screen/{candidate_id}/message")
async def screening_message(candidate_id: str, request: Request):
    candidate = get_candidate_by_id(candidate_id)
    if not candidate:
        raise HTTPException(404, "Candidate not found")

    body = await request.json()
    user_text = (body.get("text") or "").strip()
    if not user_text:
        raise HTTPException(400, "No text provided")

    session = get_screening_session_by_candidate(candidate_id)
    if not session:
        raise HTTPException(404, "No screening session found — call /start first")

    if session.get("status") in ("passed", "failed"):
        interview_link = ""
        if session.get("interview_session_id"):
            interview_link = f"/interview/{session['interview_session_id']}"
        return {"reply": "", "step": session["current_step"], "status": session["status"], "interview_link": interview_link}

    conversation = json.loads(session.get("conversation_json", "[]"))
    step_scores = json.loads(session.get("step_scores_json", "{}"))
    current_step = session.get("current_step", 1)
    name = session.get("candidate_name", "").split()[0] or "aap"

    # Get custom screening notes from the opening
    custom_notes = ""
    opening_id = candidate.get("opening_id", "")
    if opening_id:
        try:
            opening = get_opening_by_id(opening_id)
            if opening:
                custom_notes = opening.get("screening_notes", "") or ""
        except Exception:
            pass

    conversation.append({"role": "user", "content": user_text, "ts": _now()})

    step_context = _build_step_context(current_step, name, session.get("language", "hi"), custom_notes)
    llm_messages = [{"role": m["role"], "content": m["content"]} for m in conversation]

    ai_reply = llm.chat(
        messages=llm_messages,
        system=SYSTEM_PROMPT + f"\n\nCurrent step context: {step_context}",
    )

    final_step = "[FINAL_STEP]" in ai_reply
    ai_reply = ai_reply.replace("[FINAL_STEP]", "").strip()

    conversation.append({"role": "assistant", "content": ai_reply, "ts": _now()})

    new_step = current_step + 1 if current_step < 6 else 6
    new_status = "active"

    if final_step or (current_step == 6):
        session["conversation_json"] = json.dumps(conversation)
        scores = _run_final_scoring(session, candidate)
        step_scores["final"] = scores
        _apply_screening_result(session, candidate, scores)
        session = get_screening_session_by_candidate(candidate_id)
        new_status = session.get("status", "active") if session else "active"
        interview_link = ""
        if session and session.get("interview_session_id"):
            interview_link = f"/interview/{session['interview_session_id']}"
        if session:
            update_screening_session(session["session_id"], {
                "conversation_json": json.dumps(conversation),
                "step_scores_json": json.dumps(step_scores),
                "current_step": new_step,
            })
        return {
            "reply": ai_reply,
            "step": new_step,
            "status": new_status,
            "interview_link": interview_link,
        }

    update_screening_session(session["session_id"], {
        "conversation_json": json.dumps(conversation),
        "step_scores_json": json.dumps(step_scores),
        "current_step": new_step,
        "status": new_status,
    })

    return {"reply": ai_reply, "step": new_step, "status": new_status}


@router.post("/screen/{candidate_id}/language")
async def toggle_language(candidate_id: str, request: Request):
    session = get_screening_session_by_candidate(candidate_id)
    if not session:
        raise HTTPException(404, "No screening session")
    new_lang = "en" if session.get("language", "hi") == "hi" else "hi"
    update_screening_session(session["session_id"], {"language": new_lang})
    return JSONResponse({"language": new_lang})


# ── HR Routes ──────────────────────────────────────────────────────────────────

@router.get("/hr/screening-queue", response_class=HTMLResponse)
def hr_screening_queue(request: Request):
    user, redir = check_auth(request)
    if redir:
        return redir

    from app.auth import get_user_info
    info = get_user_info(request)
    role = info.get("role", "hr") if info else "hr"

    sessions = get_all_screening_sessions()
    candidates_map = {}
    for s in sessions:
        cid = s.get("candidate_id", "")
        if cid and cid not in candidates_map:
            c = get_candidate_by_id(cid)
            if c:
                candidates_map[cid] = c

    now = datetime.utcnow()
    for s in sessions:
        conv = []
        try:
            conv = json.loads(s.get("conversation_json", "[]"))
        except Exception:
            pass
        if conv:
            last_ts_str = conv[-1].get("ts", "")
            try:
                last_ts = datetime.strptime(last_ts_str, "%Y-%m-%d %H:%M:%S")
                delta = now - last_ts
                hours = int(delta.total_seconds() // 3600)
                s["time_since"] = "Just now" if hours < 1 else (f"{hours}h ago" if hours < 24 else f"{hours // 24}d ago")
            except Exception:
                s["time_since"] = "Unknown"
        else:
            s["time_since"] = "Not started"

        step_scores = {}
        try:
            step_scores = json.loads(s.get("step_scores_json", "{}"))
        except Exception:
            pass
        flags = step_scores.get("final", {}).get("flag_codes", [])
        s["flags_display"] = flags
        s["conversation"] = conv

    return templates.TemplateResponse("hr_screening_queue.html", {
        "request": request,
        "user": user,
        "role": role,
        "sessions": sessions,
        "candidates_map": candidates_map,
    })


@router.post("/hr/screening/{session_id}/force-pass")
def hr_force_pass(session_id: str, request: Request):
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    session = get_screening_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    candidate_id = session["candidate_id"]
    candidate = get_candidate_by_id(candidate_id)
    if not candidate:
        raise HTTPException(404, "Candidate not found")

    # Reuse existing interview session if one already exists
    from app.database import get_interview_session_by_candidate
    existing_iv = get_interview_session_by_candidate(candidate_id)
    if existing_iv:
        interview_session_id = existing_iv["session_id"]
    else:
        iv_session = create_interview_session({"candidate_id": candidate_id})
        interview_session_id = iv_session["session_id"]

    interview_link = f"{BASE_URL}/interview/{interview_session_id}"
    candidate_email = session.get("candidate_email", "") or candidate.get("email", "")
    candidate_name = session.get("candidate_name", "") or candidate.get("name", "")
    if candidate_email:
        send_screening_pass_email(candidate_email, candidate_name, interview_link)

    update_candidate_row(candidate_id, {"status": "Shortlisted"})
    update_screening_session(session_id, {
        "status": "passed",
        "interview_session_id": interview_session_id,
    })

    return {"success": True, "interview_link": interview_link}


@router.post("/hr/screening/{session_id}/force-fail")
def hr_force_fail(session_id: str, request: Request):
    user, redir = check_auth(request)
    if redir:
        return JSONResponse({"error": "Unauthorized"}, status_code=401)

    session = get_screening_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    candidate_id = session["candidate_id"]
    candidate = get_candidate_by_id(candidate_id)
    if candidate:
        update_candidate_row(candidate_id, {"status": "Rejected"})

    candidate_email = session.get("candidate_email", "") or (candidate.get("email", "") if candidate else "")
    candidate_name = session.get("candidate_name", "") or (candidate.get("name", "") if candidate else "")
    if candidate_email:
        send_screening_fail_email(candidate_email, candidate_name)

    update_screening_session(session_id, {"status": "failed"})
    return {"success": True}
