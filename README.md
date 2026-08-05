# Internship Email Collection Portal

A production-ready web application for collecting student internship registration
details. Students fill their details, verify their email address with a **Gmail OTP**,
and their verified records are stored in an **Excel sheet** (`students.xlsx`).

Built with **Flask**, **Bootstrap 5**, **openpyxl** and **Gmail SMTP**.

---

## Features

- Student registration form (Roll Number, Name, Year, Branch, Email)
- Email verification with a 6-digit OTP sent via Gmail SMTP
- OTP security rules:
  - Expires after **5 minutes**
  - Maximum **5 failed attempts**
  - **60 second** resend cooldown
  - New OTP invalidates the old one
- Automatic Excel storage with unique **Registration IDs** (`INT20260001`, ...)
- Duplicate roll number / email prevention
- Admin panel with:
  - Secure login
  - Dashboard statistics (total students, verified emails, branch & year stats)
  - Search, branch filter, edit, delete
  - One-click Excel download
- Responsive, modern UI with gradient background, dark/light mode, animations,
  loading spinner, and toast notifications
- Backend + frontend validation

---

## Project Structure

```
Internship_Email_Portal/
├── app.py                  # Flask application (routes, OTP logic, admin)
├── config.py               # Configuration loaded from .env
├── mail.py                 # Gmail SMTP OTP email sending
├── excel_manager.py        # Excel read/write operations (openpyxl)
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template
├── .env                    # Your real secrets (never commit this)
├── students.xlsx           # Auto-created Excel workbook
├── README.md
├── templates/
│   ├── base.html
│   ├── index.html          # Registration form + OTP flow
│   ├── verify_otp.html     # Standalone OTP verification page
│   ├── success.html        # Registration success page
│   ├── admin_login.html    # Admin login
│   ├── dashboard.html      # Admin dashboard + student table
│   └── edit_student.html   # Edit student record
└── static/
    ├── css/style.css       # All styling (incl. dark mode)
    └── js/script.js        # All client-side logic
```

---

## Installation

### 1. Create a virtual environment

```bash
cd Internship_Email_Portal
python -m venv venv

# Activate
# On Linux / macOS:
source venv/bin/activate
# On Windows:
venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure the environment

```bash
cp .env.example .env
```

Edit `.env` and fill in:

| Variable          | Description                                                        |
|-------------------|--------------------------------------------------------------------|
| `SECRET_KEY`      | Long random string used to sign Flask sessions                    |
| `EMAIL_ADDRESS`   | Your Gmail address (sender)                                       |
| `EMAIL_PASSWORD`  | Gmail **App Password** (not your normal password)                 |
| `ADMIN_USERNAME`  | Admin panel username (default `admin`)                            |
| `ADMIN_PASSWORD`  | Admin panel password                                               |

### 4. Create a Gmail App Password

1. Go to [https://myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)
2. Make sure **2-Step Verification** is enabled on your Google account.
3. Create an app-specific password for "Mail".
4. Copy the generated 16-character password into `EMAIL_PASSWORD`.

> **Demo mode:** If `EMAIL_ADDRESS` / `EMAIL_PASSWORD` are left empty, the app
> runs in **demo mode** — the OTP is generated, stored in the session, and shown
> directly on screen so the whole verification flow can be tested without a real
> mailbox. The moment you add real Gmail credentials to `.env`, real OTP emails
> are sent instead and the on-screen OTP box disappears.

### 5. Run the application

```bash
python app.py
```

Open <http://localhost:5000> in your browser.

---

## Usage

### Student flow

1. Open the home page and fill in **Roll Number**, **Name**, **Year** and **Branch**.
2. Enter your **Email** and click **Send OTP**.
3. Check your inbox (and spam folder) for the OTP email.
4. Enter the 6-digit OTP and click **Verify OTP**.
5. Once **Email Verified Successfully** appears, click **Submit Registration**.
6. Note your **Registration ID** shown on the success page.

### Admin flow

1. Visit <http://localhost:5000/admin_login>.
2. Log in with the username/password from `.env`.
3. View dashboard statistics, search, filter, edit, delete records, and
   **Download Excel** to export `students.xlsx`.

---

## Excel Storage

`students.xlsx` is created automatically on first use with a **Students** sheet:

| Registration ID | Roll Number | Name | Year | Branch | Email | Email Verified | Date | Time |
|-----------------|-------------|------|------|--------|-------|----------------|------|------|

- New records are **appended**; existing data is never overwritten.
- Registration IDs are generated sequentially: `INT20260001`, `INT20260002`, ...
- Duplicate roll numbers and duplicate emails are rejected.

---

## Security Notes

- No passwords are hardcoded; everything is read from `.env`.
- OTPs are stored in the server-side signed session (client-side hashed cookie)
  and compared using constant-time comparison.
- Admin passwords are compared with `hmac.compare_digest`.
- Do **not** commit `.env` (it is already git-ignored).

---

## Troubleshooting

- **OTP email not received** – check the Spam folder; confirm you used an
  **App Password**, not your login password.
- **SMTP Authentication failed** – regenerate the App Password and re-enter it.
- **Port already in use** – set `PORT=5001` before running:
  ```bash
  export PORT=5001
  python app.py
  ```

---

## License

For educational use by the Training and Placement Cell.
