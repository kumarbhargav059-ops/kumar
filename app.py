"""
Internship Email Collection Portal - Flask application entry point.

Routes:
    Student flow:
        GET  /                     -> registration form
        POST /send_otp             -> generate + email OTP (JSON)
        POST /verify_otp           -> verify OTP (JSON)
        POST /submit_registration  -> persist verified record to Excel
        GET  /success              -> success page

    Admin flow:
        GET  /admin_login          -> admin login form
        POST /admin_login          -> authenticate admin
        GET  /dashboard            -> dashboard with statistics + student table
        GET  /edit_student/<id>    -> edit form
        POST /edit_student/<id>    -> update record
        POST /delete_student/<id>  -> delete record
        GET  /download             -> download students.xlsx
        GET  /logout               -> end admin session
"""

import hmac
import os
import random
import re
import time
from datetime import timedelta

from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   send_file, session, url_for)

from config import Config
from excel_manager import (VALID_BRANCHES, VALID_YEARS, delete_student,
                           get_all_students, get_statistics,
                           get_student_by_registration_id, is_duplicate,
                           save_student, update_student)
from mail import send_otp_email

app = Flask(__name__)
app.config["SECRET_KEY"] = Config.SECRET_KEY
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

# ---------------------------------------------------------------
# Validation helpers
# ---------------------------------------------------------------

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z\s.'-]*$")
ROLL_RE = re.compile(r"^[A-Za-z0-9/-]{3,25}$")


def _normalise_email(email: str) -> str:
    return (email or "").strip().lower()


def _validate_registration_data(data: dict):
    """
    Validate registration form fields.

    Returns (is_valid, error_message, cleaned_data).
    """
    roll = (data.get("roll_number") or "").strip()
    name = (data.get("name") or "").strip()
    year = (data.get("year") or "").strip()
    branch = (data.get("branch") or "").strip().upper()
    email = _normalise_email(data.get("email"))

    if not roll:
        return False, "Roll number is required.", None
    if not ROLL_RE.match(roll):
        return False, "Roll number can only contain letters, numbers, hyphens and slashes.", None

    if not name:
        return False, "Name is required.", None
    if len(name) < 2:
        return False, "Name must be at least 2 characters.", None
    if not NAME_RE.match(name):
        return False, "Name can only contain alphabets and spaces.", None

    if year not in VALID_YEARS:
        return False, "Please select a valid year.", None

    if branch not in VALID_BRANCHES:
        return False, "Please select a valid branch.", None

    if not email:
        return False, "Email address is required.", None
    if not EMAIL_RE.match(email):
        return False, "Please enter a valid email address.", None

    return True, "", {
        "roll_number": roll,
        "name": name,
        "year": year,
        "branch": branch,
        "email": email,
    }


def _generate_otp() -> str:
    """Generate a random 6-digit OTP."""
    return f"{random.randint(0, 10 ** Config.OTP_LENGTH - 1):0{Config.OTP_LENGTH}d}"


def _otp_is_valid(candidate: str) -> bool:
    """Constant-time OTP comparison against the session value."""
    stored = session.get("otp")
    if not stored or not candidate:
        return False
    return hmac.compare_digest(str(candidate), str(stored))


# ---------------------------------------------------------------
# Student-facing routes
# ---------------------------------------------------------------

@app.route("/")
def index():
    """Render the registration form."""
    return render_template(
        "index.html",
        years=VALID_YEARS,
        branches=VALID_BRANCHES,
        email_configured=Config.email_configured(),
    )


@app.route("/send_otp", methods=["POST"])
def send_otp():
    """
    Generate an OTP, store it in the session and email it to the student.

    JSON contract: {"success": bool, "message": str, "cooldown": int}
    """
    data = request.get_json(silent=True) or request.form

    # Respect the 60 second resend cooldown.
    last_sent = session.get("otp_sent_at", 0)
    elapsed = time.time() - last_sent
    remaining = Config.OTP_RESEND_COOLDOWN - int(elapsed)
    if last_sent and remaining > 0:
        return jsonify({
            "success": False,
            "message": f"Please wait {remaining} seconds before requesting a new OTP.",
            "cooldown": remaining,
        }), 429

    # Validate only the email field (the full form is re-validated on submit).
    email = _normalise_email(data.get("email"))
    if not EMAIL_RE.match(email):
        return jsonify({"success": False, "message": "Please enter a valid email address."}), 400

    # Prevent re-registration of an existing email.
    duplicate = is_duplicate("", email)
    if duplicate:
        return jsonify({"success": False, "message": "This email address is already registered."}), 400

    otp = _generate_otp()
    session["otp"] = otp
    session["otp_email"] = email
    session["otp_expires_at"] = time.time() + Config.OTP_EXPIRY_SECONDS
    session["otp_attempts"] = 0
    session["otp_verified"] = False
    session["otp_sent_at"] = time.time()
    session.permanent = True

    if not Config.email_configured():
        # DEMO MODE: no Gmail credentials configured. Return the OTP so the
        # verification flow can be exercised in the preview. When real
        # credentials are set in .env, this branch is never reached.
        return jsonify({
            "success": True,
            "message": "DEMO MODE - OTP displayed on screen (Gmail not configured).",
            "cooldown": Config.OTP_RESEND_COOLDOWN,
            "email": email,
            "demo_otp": otp,
        })

    try:
        send_otp_email(email, otp)
    except Exception as exc:  # Surface SMTP failures gracefully
        app.logger.error("OTP email failed: %s", exc)
        session.pop("otp", None)
        return jsonify({
            "success": False,
            "message": f"Failed to send OTP. {str(exc)}",
        }), 500

    return jsonify({
        "success": True,
        "message": "OTP sent successfully to your email.",
        "cooldown": Config.OTP_RESEND_COOLDOWN,
        "email": email,
    })


@app.route("/verify_otp", methods=["GET", "POST"])
def verify_otp():
    """Render the OTP entry page when a GET request is made."""
    if request.method == "GET":
        pending_email = session.get("otp_email")
        if not pending_email:
            return redirect(url_for("index"))
        return render_template("verify_otp.html", email=pending_email)
    return _verify_otp_json()


def _verify_otp_json():
    """
    Verify the OTP entered by the student.

    Rules:
        - OTP expires after 5 minutes.
        - Maximum 5 failed attempts, after which the OTP is invalidated.
        - A new OTP invalidates the old one (handled automatically by session
          overwrite on send).
    """
    data = request.get_json(silent=True) or request.form
    candidate = (data.get("otp") or "").strip()

    otp_email = session.get("otp_email")
    if not otp_email:
        return jsonify({"success": False, "message": "No OTP has been requested. Please send OTP first."}), 400

    if session.get("otp_verified"):
        return jsonify({"success": True, "message": "Email already verified."})

    if session.get("otp_attempts", 0) >= Config.OTP_MAX_ATTEMPTS:
        session.pop("otp", None)
        return jsonify({"success": False, "message": "Maximum attempts exceeded. Please request a new OTP."}), 400

    expires_at = session.get("otp_expires_at", 0)
    if time.time() > expires_at:
        session.pop("otp", None)
        return jsonify({"success": False, "message": "OTP has expired. Please request a new OTP."}), 400

    if not _otp_is_valid(candidate):
        session["otp_attempts"] = session.get("otp_attempts", 0) + 1
        remaining = Config.OTP_MAX_ATTEMPTS - session["otp_attempts"]
        message = f"Invalid OTP. {remaining} attempt(s) remaining."
        if remaining <= 0:
            session.pop("otp", None)
            message = "Invalid OTP. Maximum attempts exceeded. Please request a new OTP."
        return jsonify({"success": False, "message": message}), 400

    session["otp_verified"] = True
    return jsonify({"success": True, "message": "Email Verified Successfully"})


@app.route("/submit_registration", methods=["POST"])
def submit_registration():
    """
    Persist a verified student record to Excel.

    Only allowed when the email was verified with OTP in this session.
    """
    data = request.get_json(silent=True) or request.form

    # All four fields must be valid before we even consider the OTP.
    is_valid, error, cleaned = _validate_registration_data(data)
    if not is_valid:
        return jsonify({"success": False, "message": error}), 400

    # Email submitted must match the email that was OTP verified.
    if not session.get("otp_verified"):
        return jsonify({"success": False, "message": "Email not verified. Please verify your email with OTP first."}), 403
    if session.get("otp_email") != cleaned["email"]:
        return jsonify({"success": False, "message": "Email mismatch. Please verify the updated email address."}), 400

    duplicate = is_duplicate(cleaned["roll_number"], cleaned["email"])
    if duplicate:
        return jsonify({"success": False, "message": duplicate}), 400

    try:
        registration_id = save_student(
            cleaned["roll_number"],
            cleaned["name"],
            cleaned["year"],
            cleaned["branch"],
            cleaned["email"],
        )
    except Exception as exc:
        app.logger.error("Failed to save student: %s", exc)
        return jsonify({"success": False, "message": "Failed to save record. Please try again."}), 500

    # Clear OTP session state after a successful submission.
    session.pop("otp", None)
    session.pop("otp_verified", None)
    session.pop("otp_email", None)
    session.pop("otp_attempts", None)
    session.pop("otp_expires_at", None)
    session.pop("otp_sent_at", None)

    return jsonify({
        "success": True,
        "message": "Registration successful!",
        "registration_id": registration_id,
    })


@app.route("/success")
def success():
    """Show the success page after registration."""
    registration_id = request.args.get("reg_id", "")
    return render_template("success.html", registration_id=registration_id)


# ---------------------------------------------------------------
# Admin routes
# ---------------------------------------------------------------

def _admin_required():
    """Redirect to the login page unless an admin session exists."""
    if not session.get("admin_logged_in"):
        flash("Please log in to access the dashboard.", "warning")
        return redirect(url_for("admin_login"))
    return None


@app.route("/admin_login", methods=["GET", "POST"])
def admin_login():
    """Render the login form and process admin authentication."""
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""

        if not Config.admin_configured():
            flash("Admin password is not configured. Set ADMIN_PASSWORD in .env.", "danger")
            return render_template("admin_login.html")

        username_ok = hmac.compare_digest(
            username.encode(), Config.ADMIN_USERNAME.encode()
        )
        password_ok = hmac.compare_digest(
            password.encode(), Config.ADMIN_PASSWORD.encode()
        )

        if username_ok and password_ok:
            session["admin_logged_in"] = True
            session.permanent = True
            return redirect(url_for("dashboard"))

        flash("Invalid username or password.", "danger")

    return render_template("admin_login.html")


@app.route("/dashboard")
def dashboard():
    """Admin dashboard with statistics and the full student table."""
    redirect_response = _admin_required()
    if redirect_response:
        return redirect_response

    students = get_all_students()
    stats = get_statistics()
    return render_template(
        "dashboard.html",
        students=students,
        stats=stats,
        branches=VALID_BRANCHES,
        years=VALID_YEARS,
    )


@app.route("/edit_student/<registration_id>", methods=["GET", "POST"])
def edit_student(registration_id):
    """View and process the student edit form."""
    redirect_response = _admin_required()
    if redirect_response:
        return redirect_response

    student = get_student_by_registration_id(registration_id)
    if not student:
        flash("Student record not found.", "danger")
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        data = {
            "roll_number": request.form.get("roll_number"),
            "name": request.form.get("name"),
            "year": request.form.get("year"),
            "branch": request.form.get("branch"),
            "email": request.form.get("email"),
        }
        is_valid, error, cleaned = _validate_registration_data(data)
        if not is_valid:
            flash(error, "danger")
        else:
            duplicate = is_duplicate(cleaned["roll_number"], cleaned["email"])
            if duplicate:
                # Ignore duplicates that refer to this same record.
                other = get_student_by_registration_id(registration_id)
                same_roll = (other and other["roll_number"] == cleaned["roll_number"])
                same_email = (other and other["email"] == cleaned["email"])
                if not (same_roll or same_email):
                    flash(duplicate, "danger")
                else:
                    if update_student(
                        registration_id,
                        cleaned["roll_number"],
                        cleaned["name"],
                        cleaned["year"],
                        cleaned["branch"],
                        cleaned["email"],
                    ):
                        flash("Student record updated successfully.", "success")
                    else:
                        flash("Failed to update the record.", "danger")
                    return redirect(url_for("dashboard"))
            else:
                if update_student(
                    registration_id,
                    cleaned["roll_number"],
                    cleaned["name"],
                    cleaned["year"],
                    cleaned["branch"],
                    cleaned["email"],
                ):
                    flash("Student record updated successfully.", "success")
                else:
                    flash("Failed to update the record.", "danger")
                return redirect(url_for("dashboard"))

    return render_template("edit_student.html", student=student,
                           years=VALID_YEARS, branches=VALID_BRANCHES)


@app.route("/delete_student/<registration_id>", methods=["POST"])
def delete_student_route(registration_id):
    """Delete a student record after admin confirmation."""
    redirect_response = _admin_required()
    if redirect_response:
        return redirect_response

    if delete_student(registration_id):
        flash("Student record deleted successfully.", "success")
    else:
        flash("Student record not found.", "danger")
    return redirect(url_for("dashboard"))


@app.route("/download")
def download_excel():
    """Serve the Excel file as a download."""
    redirect_response = _admin_required()
    if redirect_response:
        return redirect_response

    if not os.path.exists(Config.EXCEL_FILE):
        flash("No data to download yet.", "warning")
        return redirect(url_for("dashboard"))

    return send_file(
        os.path.abspath(Config.EXCEL_FILE),
        as_attachment=True,
        download_name="students.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@app.route("/logout")
def logout():
    """Clear the admin session."""
    session.pop("admin_logged_in", None)
    flash("You have been logged out.", "info")
    return redirect(url_for("admin_login"))


# ---------------------------------------------------------------
# Error handlers
# ---------------------------------------------------------------

@app.after_request
def add_no_cache_headers(response):
    """Prevent browsers and proxies from serving stale HTML/JS/CSS."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@app.errorhandler(404)
def not_found(_error):
    return render_template("index.html", years=VALID_YEARS,
                           branches=VALID_BRANCHES,
                           email_configured=Config.email_configured()), 404


@app.errorhandler(500)
def internal_error(_error):
    return "An internal error occurred. Please try again.", 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    # host=0.0.0.0 allows access from the preview environment.
    app.run(host="0.0.0.0", port=port, debug=True)
