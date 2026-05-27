import os, httpx

def send_email(to: str, subject: str, body_html: str, body_text: str = "") -> bool:
    api_key = os.getenv("RESEND_API_KEY")
    from_addr = os.getenv("FROM_EMAIL", "onboarding@resend.dev")
    if not api_key or not to:
        print(f"[EMAIL] Missing config — skipping to {to}")
        return False
    payload = {"from": from_addr, "to": [to], "subject": subject,
               "html": body_html, "text": body_text}
    for attempt in range(2):
        try:
            r = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
                timeout=25,
            )
            r.raise_for_status()
            print(f"[EMAIL] Sent '{subject}' to {to}")
            return True
        except httpx.TimeoutException as e:
            print(f"[EMAIL] Timeout on attempt {attempt+1}: {e}")
        except httpx.HTTPStatusError as e:
            print(f"[EMAIL ERROR] HTTP {e.response.status_code}: {e.response.text[:200]}")
            return False  # don't retry on 4xx/5xx HTTP errors
        except Exception as e:
            print(f"[EMAIL ERROR] attempt {attempt+1}: {e}")
        if attempt == 0:
            import time; time.sleep(2)
    print(f"[EMAIL] Failed after 2 attempts — '{subject}' to {to}")
    return False


def _base_html(company: str, header_color: str, body_content: str) -> str:
    return f"""<div style="font-family:Arial,sans-serif;max-width:600px;margin:0 auto;border:1px solid #e5e7eb">
  <div style="background:{header_color};padding:20px 30px">
    <h1 style="color:white;margin:0;font-size:20px;font-weight:600">{company}</h1>
  </div>
  <div style="padding:30px;background:#ffffff;color:#374151;font-size:15px;line-height:1.8">
    {body_content}
  </div>
  <div style="padding:14px 30px;background:#f9fafb;font-size:12px;color:#6b7280;text-align:center;border-top:1px solid #e5e7eb">
    {company} | Yeh ek automated message hai — is email pe seedha reply na karein.
  </div>
</div>"""


def send_screening_pass_email(to: str, name: str, interview_link: str) -> bool:
    company = os.getenv("COMPANY_NAME", "Cogito Tech")
    first = name.split()[0] if name else name
    body = f"""
<p>Namaste {first} ji,</p>
<p>Bahut shukriya aapne initial screening complete ki. Hum aapko inform karna chahte hain ki aap next step ke liye shortlist ho gaye hain.</p>
<p>Ab aapko ek short voice interview dena hai — sirf <strong>10 minute</strong> ka hai aur aapke phone pe hi hoga. Kisi headphones ki zarurat nahi.</p>
<div style="text-align:center;margin:28px 0">
  <a href="{interview_link}" style="background:#1d4ed8;color:white;padding:14px 28px;
     text-decoration:none;border-radius:6px;font-size:16px;font-weight:600;display:inline-block">
    Interview Shuru Karein</a>
</div>
<p style="color:#6b7280;font-size:13px">Shuru karne se pehle ek quiet jagah dhundh lein.</p>
<p>Koi sawaal ho toh reply karein.</p>
<p>Dhanyawad,<br><strong>{company} HR Team</strong></p>"""
    html = _base_html(company, "#1d4ed8", body)
    return send_email(to, f"{company} — Aapka Interview Link", html)


def send_screening_fail_email(to: str, name: str) -> bool:
    company = os.getenv("COMPANY_NAME", "Cogito Tech")
    first = name.split()[0] if name else name
    body = f"""
<p>Namaste {first} ji,</p>
<p>{company} mein apply karne ke liye bahut shukriya. Aapka time aur effort hum appreciate karte hain.</p>
<p>Detailed review ke baad, is baar hum aapki application ke saath aage nahi badh pa rahe — yeh current role requirements ke basis pe hai, aur aapki kabiliyat ke baare mein kuch nahi kehta.</p>
<p>Aage future openings mein aapko zaroor consider karenge. Hum encourage karte hain ki aap apply karte rahein.</p>
<p>Aapko aage ke liye best wishes.</p>
<p>Dhanyawad,<br><strong>{company} HR Team</strong></p>"""
    html = _base_html(company, "#374151", body)
    return send_email(to, f"{company} — Application Update", html)


def send_interview_result_email(to: str, name: str, recommendation: str, summary: str) -> bool:
    """HR-triggered only — never called automatically."""
    company = os.getenv("COMPANY_NAME", "Cogito Tech")
    first = name.split()[0] if name else name
    if recommendation == "Shortlist":
        headline = "Badhai Ho — Aap Shortlist Ho Gaye Hain"
        header_color = "#15803d"
        outcome = "Aapke interview ke results review karne ke baad, hum khushi se inform karte hain ki aap shortlist ho gaye hain. Hamare HR team aapko next steps ke baare mein jald hi contact karenge."
    elif recommendation == "Review":
        headline = "Aapka Interview Review Mein Hai"
        header_color = "#b45309"
        outcome = "Aapka interview hamari HR team ke paas detailed review mein hai. Hum 2-3 working days mein aapko update denge."
    else:
        headline = "Application Update"
        header_color = "#374151"
        outcome = "Aapke interview mein time dene ke liye bahut shukriya. Careful consideration ke baad, is baar hum aapki application ke saath aage nahi badh pa rahe."

    body = f"""
<p>Namaste {first} ji,</p>
<p>{outcome}</p>"""
    if summary:
        body += f"<p style='color:#6b7280;font-size:13px'>{summary}</p>"
    body += f"""
<p>Koi bhi sawaal ho toh reply karein — hum personally jawab denge.</p>
<p>Dhanyawad,<br><strong>{company} HR Team</strong></p>"""

    html = _base_html(company, header_color, f"<h2 style='margin-top:0'>{headline}</h2>{body}")
    return send_email(to, f"{company} — Interview Result", html)


def send_hr_alert_email(subject: str, body: str) -> bool:
    to = os.getenv("EMAIL_RECRUITER", "")
    if not to:
        return False
    html = f"<pre style='font-family:monospace;font-size:13px;color:#374151'>{body}</pre>"
    return send_email(to, subject, html, body)
