"""
Configuration module for the Internship Email Collection Portal.

Loads configuration values from environment variables via python-dotenv.
All sensitive values (Gmail credentials, secret key) are read from .env
and are never hardcoded in source code.
"""

import os

from dotenv import load_dotenv

# Load environment variables from the .env file if present.
load_dotenv()


class Config:
    """Central configuration class for the application."""

    # Flask session signing key. MUST be overridden in .env for production.
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-insecure-change-me")

    # Excel workbook settings
    EXCEL_FILE = os.environ.get("EXCEL_FILE", "students.xlsx")
    EXCEL_SHEET = os.environ.get("EXCEL_SHEET", "Students")

    # Gmail SMTP settings
    SMTP_SERVER = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
    SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
    EMAIL_ADDRESS = os.environ.get("EMAIL_ADDRESS", "")
    EMAIL_PASSWORD = os.environ.get("EMAIL_PASSWORD", "")

    # OTP settings
    OTP_LENGTH = 6                      # Number of digits in the OTP
    OTP_EXPIRY_SECONDS = 300            # 5 minutes validity
    OTP_MAX_ATTEMPTS = 5                # Maximum failed verification attempts
    OTP_RESEND_COOLDOWN = 60            # 60 second resend timer (UI enforcement)

    # Admin credentials (change these in .env)
    ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "")

    # Registration ID generator settings
    REG_PREFIX = os.environ.get("REG_PREFIX", "INT")
    REG_YEAR = os.environ.get("REG_YEAR", "2026")

    @staticmethod
    def email_configured() -> bool:
        """Return True when Gmail SMTP credentials are present."""
        return bool(Config.EMAIL_ADDRESS and Config.EMAIL_PASSWORD)

    @staticmethod
    def admin_configured() -> bool:
        """Return True when an admin password has been set."""
        return bool(Config.ADMIN_PASSWORD)
