"""
Cogito Tech — Email Retention + Silent Candidate Engine (PIECE 3)
"""

import os
import json
from datetime import datetime, timedelta

from app.email_service import send_email, send_hr_alert_email
from app.database import (
    get_due_messages,
    mark_message_sent,
    mark_message_failed,
    get_silent_candidates,
    log_silent_candidate,
    get_retention_timeline,
    get_all_retention_candidates,
    schedule_retention_sequence,
    get_candidate_by_id,
    _conn,
    _now,
)

COMPANY = os.getenv("COMPANY_NAME", "Cogito Tech")


def _header(color="#1d4ed8"):
    return f'<div style="background:{color};padding:20px 30px"><h1 style="color:white;margin:0;font-family:Arial,sans-serif;font-size:20px;font-weight:600">{COMPANY}</h1></div>'


def _wrap(body_html: str, color="#1d4ed8") -> str:
    return f"""<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;border:1px solid #e5e7eb">
{_header(color)}
<div style="padding:30px;background:#fff;color:#374151;font-size:15px;line-height:1.8">
{body_html}
</div>
<div style="padding:14px 30px;background:#f9fafb;font-size:12px;color:#6b7280;text-align:center;border-top:1px solid #e5e7eb">
{COMPANY} | Yeh ek automated message hai — is email pe seedha reply na karein.
</div>
</div>"""


RETENTION_TEMPLATES = {
    # ── Pre-Joining (Day 0 to Day 7) ────────────────────────────────────────────
    "day_0_offer": {
        "subject": "Aapka Offer Confirm Ho Gaya — Badhai Ho",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Badhai Ho, {name} ji!</h2>
<p>{COMPANY} mein aapka offer officially confirm ho gaya hai. Hum bahut khush hain ki aap hamare team ka hissa ban rahe hain — yeh ek naye safar ki shuruaat hai.</p>
<p><strong>Joining ke din yeh documents saath laaein:</strong></p>
<ul style="margin:10px 0 10px 0;padding-left:20px">
  <li>Aadhar Card — original aur 1 photocopy</li>
  <li>10th/12th Marksheet — original aur 1 photocopy</li>
  <li>2 Passport Size Photos</li>
  <li>Bank account details — passbook ya cancelled cheque (salary ke liye)</li>
</ul>
<p>Office pahunchne ke baad <strong>reception pe HR team ka naam lo</strong> — hum wahan ready rahenge aur aapko guide karenge.</p>
<p>Koi bhi sawaal ho — chahe documents ke baare mein ho, office location ke baare mein ho, ya kuch bhi — is email pe reply karein. Main personally padhta hoon aur jawab doonga.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_3_preview": {
        "subject": "Joining Se Pehle — Ek Zaroori Baat",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Joining se pehle hum aapke saath ek honest conversation karna chahte hain — taaki koi unexpected surprise na ho aur aap fully prepared feel karein.</p>
<p><strong>Is role ki real picture:</strong></p>
<ul style="margin:10px 0 10px 0;padding-left:20px">
  <li>Rozana 8 ghante ek hi type ka focused kaam — images label karna, text tag karna, data verify karna</li>
  <li>Shuruat mein repetitive feel hoga — yeh normal hai aur almost sabko hota hai</li>
  <li>2-3 hafte ke baad speed aur confidence dono significantly improve hote hain</li>
  <li>Jo log 3 mahine consistently kaam karte hain unhe performance appraisal aur growth ka clear path milta hai</li>
</ul>
<p>Agar aap ready hain, toh please reply karein aur batayein ki joining confirm hai. Hum aapka intezaar kar rahe hain.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_5_documents": {
        "subject": "Kal Joining Hai — Documents Checklist",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Kal aapka joining day hai — excitement ke saath ek chhoti si checklist taaki kuch miss na ho.</p>
<p><strong>Saath laaein — zaroori documents:</strong></p>
<ul style="margin:10px 0 10px 0;padding-left:20px">
  <li>Aadhar Card — original aur 1 photocopy</li>
  <li>10th Marksheet — original aur 1 photocopy</li>
  <li>12th Marksheet (agar available ho) — original aur 1 photocopy</li>
  <li>2 Passport Size Photos</li>
  <li>Bank Passbook ya Cancelled Cheque — salary processing ke liye</li>
</ul>
<p>Agar koi document missing hai ya aapko koi concern hai — abhi is email pe reply karein, hum help karenge.</p>
<p>Kal milenge!</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_7_checkin": {
        "subject": "Kal Milenge — Pehle Din Ki Taiyari",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Kal aapka pehla din hai — hum genuinely excited hain aapke liye.</p>
<p><strong>Zaroori details:</strong></p>
<ul style="margin:10px 0 10px 0;padding-left:20px">
  <li>Office timing: <strong>9:00 AM sharp</strong></li>
  <li>Dress: Smart casual theek hai — jeans-shirt ya kurthi, kuch bhi comfortable</li>
  <li>Location: {COMPANY}, Sector 59, Noida — commute plan kar lein aaj hi</li>
  <li>Koi dikkat ho raste mein — call karein, hum available hain</li>
</ul>
<p>Pehle din thoda nervous feel karna completely normal hai — sabka hota hai. Bas aa jao, baaki sab hum handle kar lenge.</p>
<p>Kal milenge!</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "j_minus_3": {
        "subject": "3 Din Mein Joining — Office Details",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Sirf <strong>3 din</strong> baad aapki joining hai — countdown shuru ho gaya!</p>
<p><strong>Office ka address:</strong><br>
{COMPANY}, Sector 59, Noida</p>
<p>Google Maps pe "<strong>{COMPANY} Sector 59 Noida</strong>" search karo — easily mil jaayega. Metro se bhi aa sakte ho — Blue Line, Sector 59 station, phir wahan se 5-10 minute ka walk ya auto.</p>
<p>Koi bhi sawaal ho — route ke baare mein, documents ke baare mein, ya kuch bhi — reply karein. Hum yahan hain.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "j_minus_2": {
        "subject": "Parso Joining Hai — Koi Sawaal?",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Parso aapki joining hai. Yeh sahi waqt hai agar koi bhi sawaal poochna ho.</p>
<p>Kabhi kabhi log last minute mein sochte hain — "kya salary pakki hai?", "koi fee toh nahi hai?", "timing adjust ho sakti hai?" — yeh sab bilkul pooch sakte ho, koi awkward baat nahi hai.</p>
<p>Agar aap pehli baar Noida office aa rahe ho toh kal ek test commute karna helpful rahega taaki kal timing pe confusion na ho.</p>
<p>Reply karein — hum personally jawab denge.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },

    # ── Post-Joining (Day 1 onwards) ─────────────────────────────────────────────
    "j_plus_1": {
        "subject": "Pehla Din Kaisa Raha?",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Aaj aapka {COMPANY} mein pehla din tha — kaisa laga?</p>
<p>Pehle din aksar bahut kuch process karna hota hai — thakaan feel hona ya slightly overwhelmed rehna completely normal hai. Almost sabka pehla din aisa hi hota hai. Ek hafte mein sab familiar ho jaata hai.</p>
<p>Agar kuch ajeeb laga, kuch samajh nahi aaya, ya koi concern hai — is email pe reply karein. Main seedha padhta hoon aur personally jawab doonga.</p>
<p>Kal fir milenge!</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_3_retention": {
        "subject": "3 Din Ho Gaye — Pehla Hafte Kaisa Ja Raha Hai?",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>3 din ho gaye {COMPANY} mein — pehla hafte kaisa ja raha hai?</p>
<p>Yeh time aksar mixed feelings wala hota hai. Kuch cheezein exciting lagti hain, kuch mushkil. Dono completely normal hain.</p>
<p>Ek common feeling jo bahut log is stage pe share karte hain: "kaam thoda repetitive lag raha hai." Haan, yeh aisa hi hota hai. Lekin speed aur confidence typically 3 hafte mein aa jaate hain — aur phir waqt bhi tezi se guzarta hai.</p>
<p>Koi specific sawaal ya problem ho toh seedha batao — hum milke solve karenge.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_7_retention": {
        "subject": "Ek Poora Hafte Complete — Well Done",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Ek poora hafte complete ho gaya — seriously yeh ek achievement hai. Pehla hafte sabse mushkil hota hai aur aapne successfully complete kar liya.</p>
<p><strong>Is hafte ke liye ek tip:</strong> Aisa ek task dhundho jisme aap already sabse fast ho — us pe aur focus karo aur speed badhaao. Yahan speed hi ultimately performance aur growth ka main driver hai.</p>
<p>Pehle hafte mein kuch unexpected tha? Ya koi cheez hai jo aur clearly samajhni hai? Share karo — hum genuinely sunna chahte hain.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_12_retention": {
        "subject": "12 Din Ho Gaye — Kuch Share Karna Chahte Ho?",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>12 din ho gaye {COMPANY} mein — aur hum jaante hain ki yeh time kabhi kabhi challenging feel hota hai.</p>
<p>Is point pe bahut log sochte hain: <em>"Kya yeh sahi decision tha?"</em> — Yeh feeling almost sabko aati hai. Iska matlab yeh nahi ki aapne galti ki ya yeh role aapke liye sahi nahi hai.</p>
<p>Pehle teen hafte mein brain ek naya kaam seekh raha hota hai — isliye thaka hua lagta hai. <strong>Ek aur hafte do</strong> — fark clearly dikhai dega.</p>
<p>Koi specific problem hai — kisi ke saath koi issue, koi task jo samajh nahi aa raha, ya kuch bhi — seedha batao. Hum milke solve karenge.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_18_retention": {
        "subject": "18 Din — Aap Consistently Perform Kar Rahe Hain",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>18 din ho gaye — aur hum genuinely impress hain. Bahut saare log pehle 2 hafte mein chhod dete hain. Aap nahi chhodate — yeh matter karta hai.</p>
<p>Is point pe tikne ka matlab hai ki aap upcoming appraisal ke liye aur future opportunities ke liye ek strong position mein hain.</p>
<p>Koi bhi cheez hai jo aapko aur better perform karne mein help karti — equipment, training, schedule clarity, ya kuch aur — batao. Hum seriously consider karte hain.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_25_retention": {
        "subject": "Pehli Salary Aa Rahi Hai — Koi Account Issue Ho Toh Batao",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Aapki pehli salary process ho rahi hai — yeh ek important milestone hai.</p>
<p>Agar bank account details mein koi confusion hai ya salary date ke baare mein koi sawaal hai — <strong>abhi HR ko batao</strong> taaki on-time processing ho sake. Baad mein batane se delay ho sakta hai.</p>
<p>Pehla mahina almost complete hone wala hai. Koi bhi baat share karni ho — feedback, concern, ya suggestions — is email pe reply karein.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_30_retention": {
        "subject": "Ek Poora Mahina Complete — Badhai Ho",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Ek poora mahina {COMPANY} mein — yeh seriously ek milestone hai. Jo log ek mahina consistently dedicate karte hain unke liye next 2 mahine significantly smoother hote hain.</p>
<p>Aapka formal <strong>3-month appraisal</strong> jaldi aane wala hai — jisme performance ke basis pe increment aur promotion tracks discuss kiye jaate hain.</p>
<div style="background:#f0fdf4;border:1px solid #86efac;border-radius:6px;padding:14px;margin:16px 0">
  <strong>Anonymous Feedback:</strong> Koi bhi baat jo aap directly nahi bol paate — is email pe reply mein likh do. Sirf HR team padh sakti hai, koi aur nahi.
</div>
<p>Team ka hissa banne ke liye shukriya — genuinely.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_40_retention": {
        "subject": "3-Month Appraisal Ke Baare Mein — Puri Jankari",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>40 din ho gaye — ab appraisal ke baare mein honest baat karte hain taaki aap prepared rahein.</p>
<p><strong>3-Month Appraisal Criteria:</strong></p>
<ul style="margin:10px 0 10px 0;padding-left:20px">
  <li>Accuracy rate 95% ya usse zyada — Performance Bonus eligible</li>
  <li>Speed benchmark achieve karo — Senior Annotator track ke liye eligible</li>
  <li>Team coordination — Team Lead track (6 months pe)</li>
  <li>Har 3 mahine mein performance review + increment option</li>
</ul>
<p>Yeh sirf ek data entry job nahi hai — agar seriously lo toh yeh ek clear career track hai. Koi sawaal ho toh zaroor batao.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_50_retention": {
        "subject": "Almost 2 Mahine — Aap Team Ka Real Hissa Hain",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Almost 2 mahine ho gaye — aap ab {COMPANY} team ka ek genuine hissa hain. Jo log yahan tak consistently aate hain unka confidence aur productivity dono significantly higher hoti hai.</p>
<p>Ek interesting data point: hamare top performers mein se 80% ne pehle 2 mahine exactly wahi feel kiya tha jo shayad aap abhi feel kar rahe ho. Is stage ke baad growth clearly visible hoti hai.</p>
<p>Appraisal nazar aa rahi hai — keep going.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "day_60_retention": {
        "subject": "2 Poore Mahine — Congratulations",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>2 poore mahine {COMPANY} mein — yeh ek <strong>bahut badi achievement</strong> hai. Aapne consistently kaam kiya, challenges face kiye, aur team ka strong hissa bane.</p>
<p><strong>Aage kya hoga:</strong></p>
<ul style="margin:10px 0 10px 0;padding-left:20px">
  <li>3-month formal appraisal — agale mahine</li>
  <li>Consistent performers ke liye senior roles opening ho rahi hain</li>
  <li>6-month mark pe long-service recognition</li>
</ul>
<p>Is journey ka hissa banne ke liye genuinely shukriya. Hum aapke saath aage bhi yahi commitment rakhenge.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },

    # ── Silent Protocol ──────────────────────────────────────────────────────────
    "silent_1": {
        "subject": "Kya Sab Theek Hai? — Hum Yahan Hain",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Humne notice kiya ki kuch time se aapka koi response nahi aaya — koi tension nahi, bas check karna chahte the.</p>
<p>Agar koi baat hai jo aapko rok rahi hai — work related, commute, ghar se related, ya kuch bhi — hum sunne ke liye yahan hain. Judge nahi karenge, aur jo ho sakta hai help karenge.</p>
<p>Ek chhota sa reply bhi kaafi hai — hum seriously care karte hain.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "silent_2": {
        "subject": "Ek Reply Chahiye — Haan Ya Nahi, Bas Itna",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Hum dobara reach out kar rahe hain kyunki abhi tak koi response nahi mila.</p>
<p>Agar aapne koi doosra kaam le liya hai ya plan badal gaya hai — <strong>bilkul theek hai</strong>. Seedha bata do, hum samjhenge aur records update kar lenge. Koi judgment nahi.</p>
<p>Agar koi aur wajah hai — joining date change ho sakti hai, ya hum koi concern address kar sakte hain — please batao.</p>
<p>Bas ek reply chahiye — haan ya nahi. Itna hi.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
    "silent_4": {
        "subject": "Aapko Best Wishes — Aage Kabhi Zarurat Ho Toh Zaroor Aana",
        "body": lambda name, **kw: _wrap(f"""
<h2 style="margin-top:0">Namaste {name} ji,</h2>
<p>Hum samajhte hain ki circumstances change hoti hain aur kabhi kabhi cheezein plan ke mutabiq nahi hoti. Koi baat nahi.</p>
<p>Aapki seat hum kisi aur candidate ko de denge — <em>koi bura nahi maana</em>. Aapka time aur interest hum genuinely appreciate karte hain.</p>
<p>Agar future mein kabhi {COMPANY} mein kaam karne ki ichha ho ya koi opening ke baare mein jaanna ho — aapka number aur details safe hain hamare paas. Kabhi bhi reach out karo.</p>
<p>Aapko future ke liye genuinely best wishes.</p>
<p>Dhanyawad,<br><strong>{COMPANY} HR Team</strong></p>
"""),
    },
}


def _get_template_html(key: str, name: str) -> str:
    tmpl = RETENTION_TEMPLATES.get(key)
    if not tmpl:
        return f"<p>Message: {key}</p>"
    return tmpl["body"](name=name)


def _get_template_subject(key: str) -> str:
    tmpl = RETENTION_TEMPLATES.get(key)
    return tmpl["subject"] if tmpl else key


def send_retention_message(msg: dict) -> bool:
    """Send a single retention message by DB record."""
    key = msg.get("message_key", "")
    name = msg.get("candidate_name", "")
    to = msg.get("candidate_email", "")
    subject = msg.get("subject", _get_template_subject(key))
    body_html = _get_template_html(key, name)
    return send_email(to, f"{COMPANY} — {subject}", body_html)


def send_all_templates_to(to_email: str, candidate_name: str) -> list:
    """Send every single template directly — for testing. Returns list of results."""
    results = []
    for key, tmpl in RETENTION_TEMPLATES.items():
        subject = tmpl["subject"]
        html = tmpl["body"](name=candidate_name)
        ok = send_email(to_email, f"[TEST] {COMPANY} — {subject}", html)
        results.append({"key": key, "subject": subject, "sent": ok})
    return results


def check_silent_candidates() -> int:
    """
    Detect candidates who haven't replied to last 2 retention emails in 48+ hours.
    Returns count of newly detected silent candidates.
    """
    threshold = datetime.utcnow() - timedelta(hours=48)
    threshold_str = threshold.strftime("%Y-%m-%d %H:%M:%S")

    con = _conn()
    rows = con.execute("""
        SELECT candidate_id, candidate_email, candidate_name,
               MAX(sent_at) as last_sent,
               COUNT(CASE WHEN status='sent' THEN 1 END) as sent_count
        FROM retention_messages
        WHERE is_silent_protocol = 0
        GROUP BY candidate_id
        HAVING sent_count >= 2 AND last_sent < ? AND last_sent IS NOT NULL
    """, (threshold_str,)).fetchall()

    existing_silent = set(
        r["candidate_id"] for r in
        con.execute("SELECT candidate_id FROM silent_candidate_log WHERE resolved = 0").fetchall()
    )
    con.close()

    new_silent = 0
    for row in rows:
        cid = row["candidate_id"]
        if cid in existing_silent:
            continue
        log_silent_candidate(cid)
        _schedule_silent_protocol(cid, row["candidate_email"], row["candidate_name"])
        new_silent += 1

    return new_silent


def _schedule_silent_protocol(candidate_id: str, email: str, name: str):
    """Schedule the silent protocol messages."""
    now = datetime.utcnow()
    schedule = [
        ("silent_1", now),
        ("silent_2", now + timedelta(hours=48)),
        ("silent_4", now + timedelta(hours=96)),
    ]

    subject_map = {k: RETENTION_TEMPLATES[k]["subject"] for k in ("silent_1", "silent_2", "silent_4")}

    con = _conn()
    with con:
        for key, scheduled_at in schedule:
            con.execute("""
                INSERT INTO retention_messages
                (candidate_id, candidate_email, candidate_name, message_key, subject,
                 scheduled_at, status, is_silent_protocol)
                VALUES (?,?,?,?,?,?,?,1)
            """, [
                candidate_id, email, name, key,
                subject_map.get(key, key),
                scheduled_at.strftime("%Y-%m-%d %H:%M:%S"),
                "pending",
            ])
    con.close()
