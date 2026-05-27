"""
Cogito Tech — Email Notifications
"""

import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv

load_dotenv()

SMTP_HOST     = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT     = int(os.getenv("SMTP_PORT", 587))
SMTP_USER     = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")

HR_EMAILS = {
    "recruiter":      os.getenv("EMAIL_RECRUITER", ""),
    "senior_hr":      os.getenv("EMAIL_SENIOR_HR", ""),
    "hiring_manager": os.getenv("EMAIL_HIRING_MANAGER", ""),
}


def send_hr_alert(subject: str, body: str, escalate_to: str = "recruiter") -> dict:
    recipient = HR_EMAILS.get(escalate_to) or HR_EMAILS.get("recruiter", "")
    if not recipient or not SMTP_USER or not SMTP_PASSWORD:
        msg = f"[NOTIFY SKIPPED] SMTP not configured | {subject}"
        print(msg)
        return {"sent": False, "reason": "SMTP not configured"}

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = SMTP_USER
        msg["To"]      = recipient

        msg.attach(MIMEText(body, "plain"))
        msg.attach(MIMEText(_html_wrap(subject, body), "html"))

        if SMTP_PORT == 465:
            server = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=10)
        else:
            server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10)
            server.ehlo()
            server.starttls()
            server.ehlo()
        with server:
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, recipient, msg.as_string())

        print(f"[NOTIFY SENT] To={recipient} | {subject}")
        return {"sent": True, "to": recipient}

    except smtplib.SMTPAuthenticationError:
        err = "SMTP authentication failed — check SMTP_USER and SMTP_PASSWORD in .env"
        print(f"[NOTIFY ERROR] {err}")
        return {"sent": False, "reason": err}
    except Exception as e:
        print(f"[NOTIFY ERROR] {e}")
        return {"sent": False, "reason": str(e)}


def _html_wrap(subject: str, body: str) -> str:
    lines = body.replace("\n", "<br>")
    return f"""
    <html><body style="font-family:Arial,sans-serif;background:#f5f5f5;padding:24px;">
      <div style="max-width:560px;margin:auto;background:#fff;border-radius:8px;
                  padding:28px;border:1px solid #e0e0e0;">
        <div style="background:#1a1a2e;color:#fff;padding:12px 20px;border-radius:6px;
                    font-size:16px;font-weight:700;margin-bottom:20px;">
          {subject}
        </div>
        <div style="font-size:14px;color:#333;line-height:1.7;">{lines}</div>
        <div style="margin-top:24px;font-size:11px;color:#999;">
          Cogito Tech Hiring Platform &middot; Auto-generated alert
        </div>
      </div>
    </body></html>
    """
