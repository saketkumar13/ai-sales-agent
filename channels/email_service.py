import os
import smtplib
from email.message import EmailMessage


def get_email_config_status() -> dict:
    host = os.getenv("SMTP_HOST", "").strip()
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    port = int(os.getenv("SMTP_PORT", "587") or "587")
    sender = os.getenv("SMTP_FROM", "").strip() or user
    manager_email = os.getenv("MANAGER_EMAIL", "").strip()
    configured = bool(host and user and password)
    return {
        "smtp_configured": configured,
        "smtp_host": host or None,
        "smtp_port": port,
        "smtp_from": sender or None,
        "manager_email_configured": bool(manager_email),
    }


def send_real_email(to_email: str, subject: str, body: str) -> dict:
    host = os.getenv("SMTP_HOST", "").strip()
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    port = int(os.getenv("SMTP_PORT", "587") or "587")
    sender = os.getenv("SMTP_FROM", "").strip() or user

    if not (host and user and password):
        return {
            "sent_real_email": False,
            "recipient": to_email,
            "error": "SMTP credentials not configured.",
        }

    if not to_email or "@" not in to_email:
        return {
            "sent_real_email": False,
            "recipient": to_email,
            "error": "Invalid recipient email address.",
        }

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(user, password)
                server.send_message(msg)
        return {
            "sent_real_email": True,
            "recipient": to_email,
            "error": None,
        }
    except Exception as exc:
        return {
            "sent_real_email": False,
            "recipient": to_email,
            "error": str(exc),
        }
