"""Plain SMTP email sending (stdlib only, no extra dependency) -- used for the
signup verification link."""
import smtplib
from email.mime.text import MIMEText

from app.config import settings


def send_email(to_address: str, subject: str, body: str) -> None:
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from_address
    msg["To"] = to_address

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password)
        server.sendmail(settings.smtp_from_address, [to_address], msg.as_string())


def send_verification_email(to_address: str, name: str, verification_link: str) -> None:
    subject = "Verify your email - Group Account Dashboard"
    body = (
        f"Hi {name},\n\n"
        "Click the link below to verify your email and activate your account:\n\n"
        f"{verification_link}\n\n"
        "This link expires in 24 hours.\n"
    )
    send_email(to_address, subject, body)
