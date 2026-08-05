"""End-to-end test for the Internship Email Collection Portal.

Stubs the real SMTP sender so the full student + admin flow can be exercised
without live Gmail credentials.
"""
import io
import os
import re
import sys
from pathlib import Path

# Configure test environment BEFORE importing the app.
os.environ.setdefault("ADMIN_USERNAME", "admin")
os.environ.setdefault("ADMIN_PASSWORD", "admin123")
os.environ.setdefault("EMAIL_ADDRESS", "test@gmail.com")
os.environ.setdefault("EMAIL_PASSWORD", "test-app-password")
os.environ.setdefault("SECRET_KEY", "test-secret-key")

sys.path.insert(0, str(Path(__file__).resolve().parent))

import app as app_module
import excel_manager

PASS = []
FAIL = []


def check(name, condition, detail=""):
    if condition:
        PASS.append(name)
        print(f"  PASS: {name}")
    else:
        FAIL.append(name)
        print(f"  FAIL: {name} -> {detail}")


# --- Stub the email sender so no real network call is made ---
SENT_EMAILS = []


def fake_send_otp_email(to_email, otp):
    SENT_EMAILS.append((to_email, otp))
    return True


app_module.send_otp_email = fake_send_otp_email

client = app_module.app.test_client()

# --- 1. Home page ---
print("\n[1] Student flow")
r = client.get("/")
check("GET / returns 200", r.status_code == 200)
check("form contains required fields",
      all(f in r.get_data(as_text=True) for f in
          ["roll_number", "name", "year", "branch", "email", "sendOtpBtn"]))

# --- 2. Send OTP (validations) ---
r = client.post("/send_otp", json={"email": "not-an-email"})
check("send_otp rejects bad email", r.status_code == 400, r.get_data(as_text=True))

r = client.post("/send_otp", json={"email": "student@example.com"})
data = r.get_json()
check("send_otp succeeds", data.get("success") is True, str(data))
check("OTP email captured", len(SENT_EMAILS) == 1)
otp = SENT_EMAILS[0][1]
check("OTP is 6 digits", re.fullmatch(r"\d{6}", otp) is not None, otp)

# Resend cooldown
r = client.post("/send_otp", json={"email": "student@example.com"})
check("resend blocked by cooldown", r.status_code == 429, r.get_data(as_text=True))

# --- 3. Verify OTP ---
r = client.post("/verify_otp", json={"otp": "000000"})
data = r.get_json()
check("wrong OTP rejected", data.get("success") is False, str(data))
check("attempts message present", "attempt" in data.get("message", "").lower())

r = client.post("/verify_otp", json={"otp": otp})
data = r.get_json()
check("correct OTP accepted", data.get("success") is True, str(data))
check("message is 'Email Verified Successfully'",
      data.get("message") == "Email Verified Successfully", str(data))

# --- 4. Submit registration ---
r = client.post("/submit_registration", json={
    "roll_number": "22A91A0501",
    "name": "Rohit Sharma",
    "year": "2nd Year",
    "branch": "CSE",
    "email": "student@example.com",
})
data = r.get_json()
check("registration succeeds", data.get("success") is True, str(data))
reg_id = data.get("registration_id", "")
check("registration id format INT20260001",
      re.fullmatch(r"INT\d{8}", reg_id) is not None, reg_id)

# --- 5. Duplicate prevention ---
SENT_EMAILS.clear()
client2 = app_module.app.test_client()
r = client2.post("/send_otp", json={"email": "student@example.com"})
data = r.get_json()
check("duplicate email rejected on send_otp",
      data.get("success") is False and "already" in data.get("message", "").lower(), str(data))

client3 = app_module.app.test_client()
r = client3.post("/send_otp", json={"email": "other@example.com"})
otp2 = SENT_EMAILS[0][1]
client3.post("/verify_otp", json={"otp": otp2})
r = client3.post("/submit_registration", json={
    "roll_number": "22A91A0501",
    "name": "Another Student",
    "year": "1st Year",
    "branch": "ECE",
    "email": "other@example.com",
})
data = r.get_json()
check("duplicate roll number rejected",
      data.get("success") is False and "already" in data.get("message", "").lower(), str(data))

# --- 6. Submit without verification blocked ---
client4 = app_module.app.test_client()
r = client4.post("/submit_registration", json={
    "roll_number": "22A91A0502",
    "name": "No Verify",
    "year": "1st Year",
    "branch": "ECE",
    "email": "noverify@example.com",
})
check("submit without OTP blocked", r.status_code == 403, r.get_data(as_text=True))

# --- 7. Backend validation ---
client5 = app_module.app.test_client()
r = client5.post("/send_otp", json={"email": "ok@example.com"})
otp3 = SENT_EMAILS[0][1]
client5.post("/verify_otp", json={"otp": otp3})
bad_cases = [
    ({"roll_number": "", "name": "X", "year": "1st Year", "branch": "ECE", "email": "ok@example.com"},
     "roll"),
    ({"roll_number": "A1", "name": "123 Invalid", "year": "1st Year", "branch": "ECE", "email": "ok@example.com"},
     "name"),
    ({"roll_number": "A1", "name": "Good Name", "year": "5th Year", "branch": "ECE", "email": "ok@example.com"},
     "year"),
    ({"roll_number": "A1", "name": "Good Name", "year": "1st Year", "branch": "XYZ", "email": "ok@example.com"},
     "branch"),
]
for payload, label in bad_cases:
    r = client5.post("/submit_registration", json=payload)
    check(f"validation rejects bad {label}", r.status_code == 400, r.get_data(as_text=True))

# --- 8. Excel contents ---
students = excel_manager.get_all_students()
check("excel has 1 record", len(students) == 1, str(len(students)))
check("excel record fields correct",
      students[0]["name"] == "Rohit Sharma" and students[0]["email_verified"] == "Yes"
      and students[0]["roll_number"] == "22A91A0501", str(students[0]))

stats = excel_manager.get_statistics()
check("statistics total is 1", stats["total"] == 1, str(stats))
check("statistics verified is 1", stats["verified"] == 1, str(stats))

# --- 9. Admin flow ---
print("\n[2] Admin flow")
r = client.get("/dashboard")
check("dashboard requires login", r.status_code == 302, str(r.status_code))

r = client.post("/admin_login", data={"username": "admin", "password": "wrong"})
check("admin login rejects wrong password",
      "Invalid username or password" in r.get_data(as_text=True))

r = client.post("/admin_login", data={"username": "admin", "password": "admin123"})
check("admin login redirects to dashboard", r.status_code == 302, str(r.status_code))
check("admin login redirects to /dashboard", "/dashboard" in r.headers.get("Location", ""))

r = client.get("/dashboard")
body = r.get_data(as_text=True)
check("dashboard renders", r.status_code == 200)
check("dashboard shows student", "Rohit Sharma" in body and "22A91A0501" in body)

r = client.get("/download")
check("download returns xlsx", r.status_code == 200
      and r.mimetype == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# --- 10. Edit ---
r = client.post(f"/edit_student/{reg_id}", data={
    "roll_number": "22A91A0501",
    "name": "Rohit S. Sharma",
    "year": "3rd Year",
    "branch": "AIML",
    "email": "student@example.com",
})
check("edit redirects to dashboard", r.status_code == 302, str(r.status_code))
edited = excel_manager.get_student_by_registration_id(reg_id)
check("edit applied", edited["name"] == "Rohit S. Sharma" and edited["branch"] == "AIML", str(edited))

# --- 11. Delete ---
r = client.post(f"/delete_student/{reg_id}")
check("delete redirects", r.status_code == 302, str(r.status_code))
check("record removed", excel_manager.get_student_by_registration_id(reg_id) is None)
check("excel now empty", len(excel_manager.get_all_students()) == 0)

# --- 12. Logout ---
r = client.get("/logout")
check("logout works", r.status_code == 302)

# --- Summary ---
print("\n" + "=" * 50)
print(f"Passed: {len(PASS)}  Failed: {len(FAIL)}")
if FAIL:
    print("FAILED TESTS:")
    for f in FAIL:
        print("  -", f)
    sys.exit(1)
print("ALL TESTS PASSED")
