"""
Email module.

Sends OTP emails through Gmail SMTP with TLS. Credentials are read from
the Config object (populated from environment variables).
"""

import smtplib
import ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from config import Config

OTP_SUBJECT = "Internship Registration OTP"


def build_otp_message(otp: str) -> tuple:
    """Return a (subject, html_body) pair for the OTP email."""
    subject = OTP_SUBJECT
    minutes = Config.OTP_EXPIRY_SECONDS // 60
    body = f"""
    <html>
      <body style="font-family: Arial, sans-serif; color: #333;">
        <h2 style="color: #2563eb;">Internship Registration</h2>
        <p>Hello Student,</p>
        <p>Your OTP for Internship Registration is:</p>
        <p style="font-size: 28px; font-weight: bold; letter-spacing: 6px;
                  color: #111827;">{otp}</p>
        <p>OTP is valid for {minutes} minutes.</p>
        <p style="color: #dc2626;">Do not share this OTP.</p>
        <p>Regards,<br>Training and Placement Cell</p>
      </body>
    </html>
    """
    return subject, body


def send_otp_email(to_email: str, otp: str) -> bool:
    """
    Send the OTP email to the student's address.

    Raises SMTPAuthenticationError / SMTPException on failure so the caller
    can surface a useful error message.
    """
    sender = Config.EMAIL_ADDRESS
    password = Config.EMAIL_PASSWORD

    if not sender or not password:
        raise RuntimeError(
            "Gmail SMTP is not configured. "
            "Set EMAIL_ADDRESS and EMAIL_PASSWORD in the .env file."
        )

    subject, html_body = build_otp_message(otp)

    message = MIMEMultipart("alternative")
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = to_email
    message.attach(MIMEText(html_body, "html"))

    context = ssl.create_default_context()

    # 30 second network timeout to avoid hanging the request.
    with smtplib.SMTP(Config.SMTP_SERVER, Config.SMTP_PORT, timeout=30) as server:
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()
        server.login(sender, password)
        server.sendmail(sender, to_email, message.as_string())

    return True
