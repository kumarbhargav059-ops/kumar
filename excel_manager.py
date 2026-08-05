"""
Excel manager module.

Responsible for creating/reading/writing the students.xlsx workbook using
openpyxl. The module is fully self-contained: it creates the workbook and
header row on first use and appends new records without overwriting the
existing data.

Columns:
    Registration ID | Roll Number | Name | Year | Branch | Email |
    Email Verified | Date | Time
"""

import os
import re
from datetime import datetime

from openpyxl import Workbook, load_workbook

from config import Config

# Columns stored in the Excel sheet (must match the header row).
HEADERS = [
    "Registration ID",
    "Roll Number",
    "Name",
    "Year",
    "Branch",
    "Email",
    "Email Verified",
    "Date",
    "Time",
]

# Year/Branch options accepted for validation.
VALID_YEARS = ["1st Year", "2nd Year", "3rd Year", "4th Year"]
VALID_BRANCHES = ["ECE", "EEE", "CSE", "CSIT", "AIML", "CSM", "MECH"]


def _get_workbook():
    """Load the workbook or create it with the header row if missing.

    Returns a (workbook, worksheet) tuple.
    """
    if not os.path.exists(Config.EXCEL_FILE):
        wb = Workbook()
        ws = wb.active
        ws.title = Config.EXCEL_SHEET
        ws.append(HEADERS)
        _style_header(ws)
        wb.save(Config.EXCEL_FILE)
        return wb, ws

    try:
        wb = load_workbook(Config.EXCEL_FILE)
        ws = wb[Config.EXCEL_SHEET]
        return wb, ws
    except Exception:
        # Corrupted workbook - start fresh rather than crashing.
        wb = Workbook()
        ws = wb.active
        ws.title = Config.EXCEL_SHEET
        ws.append(HEADERS)
        _style_header(ws)
        wb.save(Config.EXCEL_FILE)
        return wb, ws


def _style_header(ws):
    """Apply a bold header style to the first row."""
    from openpyxl.styles import Font

    for cell in ws[1]:
        cell.font = Font(bold=True)


def _normalise_email(email: str) -> str:
    """Lowercase and strip whitespace from an email address."""
    return (email or "").strip().lower()


def _normalise_roll(roll: str) -> str:
    """Normalise a roll number for consistent duplicate detection."""
    return str(roll or "").strip()


def get_worksheet():
    """Return a worksheet handle ready for reading."""
    wb = _get_workbook()
    ws = wb[Config.EXCEL_SHEET]
    return wb, ws


def get_last_registration_id() -> int:
    """Return the highest numeric suffix currently in the sheet (0 if empty)."""
    wb, ws = _get_workbook()
    highest = 0
    for row in ws.iter_rows(min_row=2, values_only=True):
        reg_id = row[0]
        if not reg_id:
            continue
        match = re.search(r"(\d+)\s*$", str(reg_id))
        if match:
            highest = max(highest, int(match.group(1)))
    return highest


def generate_registration_id() -> str:
    """
    Generate the next unique registration ID.

    Format: {PREFIX}{YEAR}{SEQUENCE:04d}
    Example: INT20260001, INT20260002 ...
    """
    sequence = get_last_registration_id() + 1
    return f"{Config.REG_PREFIX}{Config.REG_YEAR}{sequence:04d}"


def is_duplicate(roll_number: str, email: str) -> str:
    """
    Check whether the roll number or email already exists.

    Returns a message describing the duplicate, or an empty string when the
    record is unique.
    """
    roll = _normalise_roll(roll_number)
    email = _normalise_email(email)

    wb, ws = _get_workbook()
    for row in ws.iter_rows(min_row=2, values_only=True):
        existing_roll = _normalise_roll(str(row[1]) if row[1] is not None else "")
        existing_email = _normalise_email(str(row[5]) if row[5] is not None else "")

        if existing_roll and existing_roll == roll:
            return "Roll number already registered."
        if existing_email and existing_email == email:
            return "Email address already registered."
    return ""


def save_student(roll_number: str, name: str, year: str, branch: str,
                 email: str) -> str:
    """
    Append a verified student record to the Excel sheet.

    Returns the generated registration ID.
    """
    registration_id = generate_registration_id()
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    time_str = now.strftime("%H:%M:%S")

    wb, ws = _get_workbook()
    ws.append([
        registration_id,
        roll_number,
        name,
        year,
        branch,
        email,
        "Yes",
        date_str,
        time_str,
    ])
    wb.save(Config.EXCEL_FILE)
    return registration_id


def get_all_students() -> list:
    """Return all student records as a list of dicts."""
    wb, ws = _get_workbook()
    students = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row[0] is None:
            continue
        students.append({
            "registration_id": str(row[0]),
            "roll_number": str(row[1]) if row[1] is not None else "",
            "name": str(row[2]) if row[2] is not None else "",
            "year": str(row[3]) if row[3] is not None else "",
            "branch": str(row[4]) if row[4] is not None else "",
            "email": str(row[5]) if row[5] is not None else "",
            "email_verified": str(row[6]) if row[6] is not None else "",
            "date": str(row[7]) if row[7] is not None else "",
            "time": str(row[8]) if row[8] is not None else "",
        })
    return students


def get_student_by_registration_id(registration_id: str):
    """Return a single student record by registration ID, or None."""
    for student in get_all_students():
        if student["registration_id"] == registration_id:
            return student
    return None


def update_student(registration_id: str, roll_number: str, name: str,
                   year: str, branch: str, email: str) -> bool:
    """Update an existing student record. Returns True on success."""
    wb, ws = _get_workbook()
    for row in ws.iter_rows(min_row=2):
        if str(row[0].value) == registration_id:
            row[1].value = roll_number
            row[2].value = name
            row[3].value = year
            row[4].value = branch
            row[5].value = email
            wb.save(Config.EXCEL_FILE)
            return True
    return False


def delete_student(registration_id: str) -> bool:
    """Delete a student record by registration ID. Returns True on success."""
    wb, ws = _get_workbook()
    for row in ws.iter_rows(min_row=2):
        if str(row[0].value) == registration_id:
            ws.delete_rows(row[0].row)
            wb.save(Config.EXCEL_FILE)
            return True
    return False


def get_statistics() -> dict:
    """Return dashboard statistics derived from the student records."""
    students = get_all_students()

    total = len(students)
    verified = sum(1 for s in students if s["email_verified"].strip().lower() == "yes")

    branch_stats = {}
    year_stats = {}
    for student in students:
        branch_stats[student["branch"]] = branch_stats.get(student["branch"], 0) + 1
        year_stats[student["year"]] = year_stats.get(student["year"], 0) + 1

    return {
        "total": total,
        "verified": verified,
        "unverified": total - verified,
        "branch_stats": dict(sorted(branch_stats.items())),
        "year_stats": dict(sorted(year_stats.items())),
    }
