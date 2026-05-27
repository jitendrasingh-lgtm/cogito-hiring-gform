"""
Cogito Tech — Browser Voice Interview (PIECE 2)
Routes: /interview/{session_id}
"""

import os
import json
from datetime import datetime

from fastapi import APIRouter, Request, HTTPException, File, UploadFile, Form
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from app.database import (
    get_interview_session,
    update_interview_session,
    get_candidate_by_id,
    get_opening_by_id,
)
from app import llm

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")

COMPANY = os.getenv("COMPANY_NAME", "Cogito Tech")

# Default questions — focused on basic computer skills for data entry role
DEFAULT_QUESTIONS = [
    "Apna thoda introduction dijiye — naam, aap kahan se hain, aur abhi kya kar rahe hain ya karte the?",
    "Computer ya laptop use karna aapko aata hai? Mouse, keyboard, minimize-maximize, copy-paste — yeh basic cheezein comfortable hain?",
    "MS Word ya Notepad mein kuch type karna, text bold karna, save karna — yeh kaam aap kar sakte hain? Koi example dein?",
    "Internet browser kya hota hai — Chrome, Firefox, Edge? Google pe kuch search karna, website kholna — yeh aap karte hain? Kaise use karte hain?",
    "Excel ya spreadsheet ka kuch basic use kiya hai? Rows aur columns mein data likhna, simple cheezein — experience hai?",
    "Agar screen pe koi error message aaye ya computer hang ho jaye — toh aap kya karte hain? Pehle aisa hua hai?",
    "Data entry mein ek hi cheez baar baar carefully type karna hoti hai — galti nahi honi chahiye. Aap apni accuracy aur patience ke baare mein kya sochte hain?",
    "Aap 6 mahine baad khud ko kahan dekhna chahte hain — is company mein grow karna chahte hain ya kuch aur plan hai?",
]

ANSWER_SCORING_SYSTEM = (
    "Score this single interview answer for a BPO data entry job in India. "
    "Return ONLY JSON: score (integer 0-10), signal (string, one of: strong_positive, positive, "
    "neutral, concerning, red_flag), note (string, one short English sentence explaining the score)."
)

FINAL_SCORING_SYSTEM = (
    "You are evaluating a complete BPO data entry job interview. "
    "The candidate is likely 19-25 years old, first or early job. "
    "Score ONLY as JSON: computer_basics (0-10), communication_clarity (0-10), "
    "job_fit_awareness (0-10), commitment_signal (0-10), attitude_positivity (0-10), "
    "recommendation (exactly one of: 'Shortlist', 'Review', 'Reject'), "
    "reason (one English sentence), "
    "summary (two sentences in Hinglish — warm, honest, suitable for HR review)."
)


def _now():
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def _get_questions_for_session(session: dict) -> list:
    """Return custom questions for the opening if set, else defaults."""
    candidate_id = session.get("candidate_id", "")
    if not candidate_id:
        return DEFAULT_QUESTIONS
    try:
        candidate = get_candidate_by_id(candidate_id)
        if not candidate:
            return DEFAULT_QUESTIONS
        opening_id = candidate.get("opening_id", "")
        if not opening_id:
            return DEFAULT_QUESTIONS
        opening = get_opening_by_id(opening_id)
        if not opening:
            return DEFAULT_QUESTIONS
        custom_json = opening.get("interview_questions_json")
        if custom_json:
            questions = json.loads(custom_json)
            if isinstance(questions, list) and len(questions) >= 3:
                return questions
    except Exception:
        pass
    return DEFAULT_QUESTIONS


@router.get("/interview/{session_id}/questions")
def get_questions(session_id: str):
    session = get_interview_session(session_id)
    if not session:
        raise HTTPException(404, "Interview session not found")
    return {"questions": _get_questions_for_session(session)}


@router.get("/interview/{session_id}", response_class=HTMLResponse)
def interview_page(request: Request, session_id: str):
    session = get_interview_session(session_id)
    if not session:
        raise HTTPException(404, "Interview session not found")

    candidate = get_candidate_by_id(session["candidate_id"])
    candidate_name = candidate.get("name", "Candidate") if candidate else "Candidate"
    first_name = candidate_name.split()[0] if candidate_name else "Aap"

    return templates.TemplateResponse("interview.html", {
        "request": request,
        "session_id": session_id,
        "company": COMPANY,
        "candidate_name": candidate_name,
        "first_name": first_name,
        "status": session.get("status", "pending"),
    })


@router.post("/interview/{session_id}/answer")
async def submit_answer(
    session_id: str,
    audio: UploadFile = File(...),
    question_index: int = Form(...),
):
    session = get_interview_session(session_id)
    if not session:
        raise HTTPException(404, "Interview session not found")

    if session.get("status") == "completed":
        return {"next_question": None, "question_index": question_index}

    questions = _get_questions_for_session(session)
    audio_bytes = await audio.read()
    transcript = llm.transcribe(audio_bytes) if audio_bytes else ""

    if not transcript:
        transcript = "[No audio captured]"

    question_text = questions[question_index] if question_index < len(questions) else ""

    score_raw = llm.chat(
        messages=[{"role": "user", "content": f"Question: {question_text}\nAnswer transcript: {transcript}"}],
        system=ANSWER_SCORING_SYSTEM,
        json_mode=True,
    )
    try:
        score_data = json.loads(score_raw)
    except Exception:
        score_data = {"score": 5, "signal": "neutral", "note": "Could not evaluate."}

    answers = []
    try:
        answers = json.loads(session.get("answers_json", "[]"))
    except Exception:
        answers = []

    answers.append({
        "question_index": question_index,
        "question": question_text,
        "transcript": transcript,
        "score": score_data.get("score", 5),
        "signal": score_data.get("signal", "neutral"),
        "note": score_data.get("note", ""),
    })

    update_interview_session(session_id, {"answers_json": json.dumps(answers)})

    next_index = question_index + 1
    next_question = questions[next_index] if next_index < len(questions) else None

    if question_index == len(questions) - 1:
        _run_final_interview_scoring(session_id, answers, session, questions)
        return {"next_question": None, "question_index": question_index}

    return {"next_question": next_question, "question_index": next_index}


def _run_final_interview_scoring(session_id: str, answers: list, session: dict, questions: list):
    """Run final scoring after all questions answered. Stores results for HR review — no auto actions."""
    qa_text = "\n\n".join(
        f"Q{a['question_index']+1}: {a['question']}\nAnswer: {a['transcript']}\nScore: {a['score']}/10 — {a['note']}"
        for a in answers
    )

    result_raw = llm.chat(
        messages=[{"role": "user", "content": f"Complete interview Q&A:\n\n{qa_text}"}],
        system=FINAL_SCORING_SYSTEM,
        json_mode=True,
    )
    try:
        scores = json.loads(result_raw)
    except Exception:
        scores = {
            "computer_basics": 5, "communication_clarity": 5, "job_fit_awareness": 5,
            "commitment_signal": 5, "attitude_positivity": 5,
            "recommendation": "Review",
            "reason": "Could not evaluate fully.",
            "summary": "Candidate completed the interview. HR review recommended.",
        }

    dim_sum = (
        scores.get("computer_basics", 5) +
        scores.get("communication_clarity", 5) +
        scores.get("job_fit_awareness", 5) +
        scores.get("commitment_signal", 5) +
        scores.get("attitude_positivity", 5)
    )
    video_score = (dim_sum / 50) * 100

    candidate = get_candidate_by_id(session["candidate_id"])
    form_score = float(candidate.get("final_score", 0)) if candidate else 0

    from app.database import get_screening_session_by_candidate
    screening_session = get_screening_session_by_candidate(session["candidate_id"])
    screening_score = 0.0
    if screening_session:
        try:
            step_scores = json.loads(screening_session.get("step_scores_json", "{}"))
            screening_score = float(step_scores.get("final", {}).get("screening_score", 0))
        except Exception:
            screening_score = 0.0

    combined = (form_score * 0.40) + (screening_score * 0.20) + (video_score * 0.40)
    final_recommendation = "Shortlist" if combined >= 45 else "Review"
    recommendation = scores.get("recommendation", final_recommendation)

    update_interview_session(session_id, {
        "status": "completed",
        "answers_json": json.dumps(answers),
        "dimension_scores_json": json.dumps({
            "computer_basics": scores.get("computer_basics", 5),
            "communication_clarity": scores.get("communication_clarity", 5),
            "job_fit_awareness": scores.get("job_fit_awareness", 5),
            "commitment_signal": scores.get("commitment_signal", 5),
            "attitude_positivity": scores.get("attitude_positivity", 5),
        }),
        "final_score": round(combined, 1),
        "recommendation": recommendation,
        "summary": scores.get("reason", ""),
        "hindi_summary": scores.get("summary", ""),
        "completed_at": _now(),
    })
    # No automatic status change or candidate email — HR reviews and decides
