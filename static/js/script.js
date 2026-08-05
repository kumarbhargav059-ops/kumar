/* ==========================================================================
   Internship Email Collection Portal - Application Scripts
   ========================================================================== */

(() => {
    "use strict";

    // ------------------------------------------------------------------
    // Utilities
    // ------------------------------------------------------------------

    /** Minimal fetch JSON helper with error handling. */
    async function postJSON(url, payload) {
        const response = await fetch(url, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload || {}),
        });
        let data = {};
        try {
            data = await response.json();
        } catch (_e) {
            data = { message: `Server error (HTTP ${response.status}) at ${url}. Please try again.` };
        }
        if (!response.ok && !data.success) {
            throw Object.assign(new Error(data.message || "Request failed"), { status: response.status });
        }
        return data;
    }

    /** Show a toast notification popup. */
    function showToast(message, type = "info", title = "") {
        const container = document.getElementById("toastContainer");
        if (!container) return;

        const icons = {
            success: "fa-circle-check",
            error: "fa-circle-xmark",
            warning: "fa-triangle-exclamation",
            info: "fa-circle-info",
        };
        const titles = {
            success: title || "Success",
            error: title || "Error",
            warning: title || "Warning",
            info: title || "Info",
        };

        const el = document.createElement("div");
        el.className = `toast app-toast toast-${type} align-items-center`;
        el.setAttribute("role", "alert");
        el.setAttribute("aria-live", "assertive");
        el.setAttribute("aria-atomic", "true");
        el.innerHTML = `
            <div class="d-flex">
                <div class="toast-body d-flex align-items-center gap-2">
                    <i class="fa-solid ${icons[type] || icons.info}"></i>
                    <div>
                        <strong class="d-block">${titles[type]}</strong>
                        <span>${message}</span>
                    </div>
                </div>
                <button type="button" class="btn-close me-2 m-auto" data-bs-dismiss="toast"
                        aria-label="Close"></button>
            </div>`;
        container.appendChild(el);

        const toast = new bootstrap.Toast(el, { delay: type === "error" ? 6000 : 4000 });
        toast.show();
        el.addEventListener("hidden.bs.toast", () => el.remove());
    }

    /** Show / hide the global loading overlay. */
    function setLoading(show, text = "") {
        const overlay = document.getElementById("loadingOverlay");
        if (!overlay) return;
        const label = document.getElementById("loadingText");
        if (label && text) label.textContent = text;
        overlay.classList.toggle("d-none", !show);
    }

    // ------------------------------------------------------------------
    // Dark / light mode toggle
    // ------------------------------------------------------------------

    /** Resolve API endpoints from the form's data-attributes with fallbacks. */
    function resolveConfig() {
        const form = document.getElementById("registrationForm");
        const portal = window.PORTAL_CONFIG || {};

        const defaults = {
            otpLength: 6,
            resendCooldown: 60,
            sendOtpUrl: "/send_otp",
            verifyOtpUrl: "/verify_otp",
            submitUrl: "/submit_registration",
            successUrl: "/success",
            otpPage: false,
            pendingEmail: "",
        };

        const data = {
            sendOtpUrl: form && form.dataset.sendOtpUrl,
            verifyOtpUrl: form && form.dataset.verifyOtpUrl,
            submitUrl: form && form.dataset.submitUrl,
            successUrl: form && form.dataset.successUrl,
        };

        return Object.assign(defaults, portal,
            Object.fromEntries(Object.entries(data).filter(([, v]) => v)));
    }

    function initThemeToggle() {
        const toggle = document.getElementById("themeToggle");
        if (!toggle) return;

        const applyTheme = (theme) => {
            document.documentElement.setAttribute("data-bs-theme", theme);
            toggle.innerHTML = theme === "dark"
                ? '<i class="fa-solid fa-sun"></i>'
                : '<i class="fa-solid fa-moon"></i>';
            try { localStorage.setItem("portal-theme", theme); } catch (_e) { /* ignore */ }
        };

        let saved = "light";
        try { saved = localStorage.getItem("portal-theme") || "light"; } catch (_e) { /* ignore */ }
        applyTheme(saved);

        toggle.addEventListener("click", () => {
            const current = document.documentElement.getAttribute("data-bs-theme");
            applyTheme(current === "dark" ? "light" : "dark");
        });
    }

    // ------------------------------------------------------------------
    // Registration flow (index page)
    // ------------------------------------------------------------------

    function initRegistrationFlow(cfg) {
        const form = document.getElementById("registrationForm");
        if (!form) return;

        const emailInput = document.getElementById("email");
        const sendOtpBtn = document.getElementById("sendOtpBtn");
        const otpSection = document.getElementById("otpSection");
        const otpInput = document.getElementById("otp");
        const verifyOtpBtn = document.getElementById("verifyOtpBtn");
        const resendOtpBtn = document.getElementById("resendOtpBtn");
        const resendText = document.getElementById("resendText");
        const resendTimer = document.getElementById("resendTimer");
        const otpEmailText = document.getElementById("otpEmailText");
        const verifySuccess = document.getElementById("verifySuccess");
        const submitBtn = document.getElementById("submitBtn");
        const step1 = document.getElementById("step1Dot");
        const step2 = document.getElementById("step2Dot");
        const step3 = document.getElementById("step3Dot");

        let resendCountdown = 0;
        let timerId = null;

        // ---- Validation helpers ----
        const setInvalid = (input, feedback) => {
            input.classList.add("is-invalid");
            if (feedback) feedback.classList.add("d-block");
        };
        const clearInvalid = (input, feedback) => {
            input.classList.remove("is-invalid");
            if (feedback) feedback.classList.remove("d-block");
        };

        const validateEmailField = () => {
            const value = emailInput.value.trim();
            const valid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
            if (!valid) setInvalid(emailInput, emailInput.parentElement.nextElementSibling);
            else clearInvalid(emailInput, emailInput.parentElement.nextElementSibling);
            return valid;
        };

        // ---- OTP resend countdown (60s) ----
        function startResendTimer(initialSeconds) {
            resendCountdown = initialSeconds || cfg.resendCooldown || 60;
            resendOtpBtn.disabled = true;
            resendText.classList.add("d-none");
            resendTimer.classList.remove("d-none");
            updateTimerLabel();
            if (timerId) clearInterval(timerId);
            timerId = setInterval(() => {
                resendCountdown -= 1;
                if (resendCountdown <= 0) {
                    clearInterval(timerId);
                    resendOtpBtn.disabled = false;
                    resendText.classList.remove("d-none");
                    resendTimer.classList.add("d-none");
                } else {
                    updateTimerLabel();
                }
            }, 1000);
        }

        function updateTimerLabel() {
            resendTimer.textContent = `(${resendCountdown}s)`;
        }

        // ---- Send OTP ----
        sendOtpBtn.addEventListener("click", async () => {
            if (!validateEmailField()) {
                showToast("Please enter a valid email address first.", "error", "Invalid Email");
                return;
            }

            const btnLabel = sendOtpBtn.querySelector(".btn-label");
            const spinner = sendOtpBtn.querySelector(".spinner-border");
            sendOtpBtn.disabled = true;
            btnLabel.classList.add("d-none");
            spinner.classList.remove("d-none");
            setLoading(true, "Sending OTP...");

            try {
                const data = await postJSON(cfg.sendOtpUrl, { email: emailInput.value.trim() });
                showToast(data.message, "success", "OTP Sent");
                otpEmailText.textContent = data.email || emailInput.value.trim();
                otpSection.classList.remove("d-none");
                otpInput.focus();
                verifyOtpBtn.disabled = false;
                step1.classList.remove("active");
                step2.classList.add("active");
                startResendTimer(data.cooldown);

                // Demo mode: display the OTP on screen (Gmail not configured).
                const demoBox = document.getElementById("demoOtpBox");
                const demoTxt = document.getElementById("demoOtpText");
                if (data.demo_otp && demoBox) {
                    demoTxt.textContent = data.demo_otp;
                    demoBox.classList.remove("d-none");
                    otpInput.value = data.demo_otp;
                } else if (demoBox) {
                    demoBox.classList.add("d-none");
                }
            } catch (err) {
                showToast(err.message || "Failed to send OTP.", "error", "Failed");
            } finally {
                setLoading(false);
                btnLabel.classList.remove("d-none");
                spinner.classList.add("d-none");
                sendOtpBtn.disabled = false;
            }
        });

        // ---- Verify OTP ----
        const verifyOtp = async () => {
            const otp = otpInput.value.trim();
            if (otp.length !== cfg.otpLength) {
                showToast(`Enter the ${cfg.otpLength}-digit OTP sent to your email.`, "error", "Invalid OTP");
                return;
            }

            verifyOtpBtn.disabled = true;
            setLoading(true, "Verifying OTP...");
            try {
                const data = await postJSON(cfg.verifyOtpUrl, { otp });
                showToast(data.message, "success", "Verified");
                otpInput.classList.add("is-valid");
                verifySuccess.classList.remove("d-none");
                submitBtn.disabled = false;
                verifyOtpBtn.disabled = true;
                otpInput.disabled = true;
                step2.classList.remove("active");
                step2.classList.add("done");
                step3.classList.add("active");
            } catch (err) {
                showToast(err.message || "Verification failed.", "error", "Invalid OTP");
                otpInput.value = "";
                otpInput.focus();
            } finally {
                setLoading(false);
                verifyOtpBtn.disabled = false;
            }
        };

        verifyOtpBtn.addEventListener("click", verifyOtp);
        otpInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter") {
                e.preventDefault();
                verifyOtp();
            }
        });
        otpInput.addEventListener("input", () => {
            const digits = otpInput.value.replace(/\D/g, "").slice(0, cfg.otpLength);
            otpInput.value = digits;
        });

        // ---- Resend OTP ----
        resendOtpBtn.addEventListener("click", () => {
            if (resendOtpBtn.disabled) return;
            emailInput.value = otpEmailText.textContent;
            // Reuse the send flow but skip validation toast.
            sendOtpBtn.click();
        });

        // ---- Submit registration ----
        form.addEventListener("submit", async (e) => {
            e.preventDefault();

            // Client-side validation for all fields.
            const roll = document.getElementById("roll_number").value.trim();
            const name = document.getElementById("name").value.trim();
            const year = document.getElementById("year").value;
            const branch = document.getElementById("branch").value;

            if (!roll) {
                setInvalid(document.getElementById("roll_number"), null);
                showToast("Roll number is required.", "error", "Missing Field");
                return;
            }
            if (!name || !/^[A-Za-z][A-Za-z\s.'-]*$/.test(name)) {
                setInvalid(document.getElementById("name"), null);
                showToast("Name can only contain alphabets and spaces.", "error", "Invalid Name");
                return;
            }
            if (!year) {
                setInvalid(document.getElementById("year"), null);
                showToast("Please select a year.", "error", "Missing Field");
                return;
            }
            if (!branch) {
                setInvalid(document.getElementById("branch"), null);
                showToast("Please select a branch.", "error", "Missing Field");
                return;
            }
            if (!validateEmailField()) return;

            if (submitBtn.disabled) {
                showToast("Please verify your email with OTP before submitting.", "warning", "Verify Email");
                return;
            }

            setLoading(true, "Saving your registration...");
            try {
                const data = await postJSON(cfg.submitUrl, {
                    roll_number: roll,
                    name,
                    year,
                    branch,
                    email: emailInput.value.trim(),
                });
                showToast(data.message, "success", "Registered");
                setTimeout(() => {
                    window.location.href = `${cfg.successUrl}?reg_id=${encodeURIComponent(data.registration_id || "")}`;
                }, 600);
            } catch (err) {
                setLoading(false);
                showToast(err.message || "Registration failed.", "error", "Error");
            }
        });

        // Clear invalid styling while typing.
        ["roll_number", "name", "year", "branch", "email"].forEach((id) => {
            const el = document.getElementById(id);
            if (el) el.addEventListener("input", () => el.classList.remove("is-invalid"));
        });
    }

    // ------------------------------------------------------------------
    // Standalone OTP page (verify_otp.html)
    // ------------------------------------------------------------------

    function initOtpPage(cfg) {
        const form = document.getElementById("otpPageForm");
        if (!form) return;

        const boxes = Array.from(document.querySelectorAll(".otp-digit"));
        const verifyBtn = document.getElementById("verifyBtn");
        const resendBtn = document.getElementById("resendBtn");
        const resendText = document.getElementById("resendText");
        const resendTimer = document.getElementById("resendTimer");
        const feedback = document.getElementById("otpFeedback");
        const verifySuccess = document.getElementById("verifySuccess");

        let countdown = 0;
        let timerId = null;

        // Auto-advance between OTP digit boxes.
        boxes.forEach((box, idx) => {
            box.addEventListener("input", () => {
                box.value = box.value.replace(/\D/g, "").slice(0, 1);
                if (box.value && idx < boxes.length - 1) boxes[idx + 1].focus();
            });
            box.addEventListener("keydown", (e) => {
                if (e.key === "Backspace" && !box.value && idx > 0) boxes[idx - 1].focus();
            });
            box.addEventListener("paste", (e) => {
                e.preventDefault();
                const text = (e.clipboardData.getData("text") || "").replace(/\D/g, "").slice(0, boxes.length);
                boxes.forEach((b, i) => { b.value = text[i] || ""; });
                const nextIdx = Math.min(text.length, boxes.length - 1);
                boxes[nextIdx].focus();
            });
        });

        function startTimer(seconds) {
            countdown = seconds;
            resendBtn.disabled = true;
            resendText.classList.add("d-none");
            resendTimer.classList.remove("d-none");
            resendTimer.textContent = `(${countdown}s)`;
            if (timerId) clearInterval(timerId);
            timerId = setInterval(() => {
                countdown -= 1;
                if (countdown <= 0) {
                    clearInterval(timerId);
                    resendBtn.disabled = false;
                    resendText.classList.remove("d-none");
                    resendTimer.classList.add("d-none");
                } else {
                    resendTimer.textContent = `(${countdown}s)`;
                }
            }, 1000);
        }

        const getOtp = () => boxes.map((b) => b.value).join("");

        form.addEventListener("submit", async (e) => {
            e.preventDefault();
            const otp = getOtp();
            if (otp.length !== cfg.otpLength) {
                feedback.textContent = `Enter the ${cfg.otpLength}-digit OTP.`;
                feedback.classList.add("d-block");
                return;
            }
            verifyBtn.disabled = true;
            try {
                const data = await postJSON(cfg.verifyOtpUrl, { otp });
                feedback.classList.remove("d-block");
                verifySuccess.classList.remove("d-none");
                boxes.forEach((b) => (b.disabled = true));
                showToast(data.message, "success", "Verified");
            } catch (err) {
                feedback.textContent = err.message || "Verification failed.";
                feedback.classList.add("d-block");
                boxes.forEach((b) => (b.value = ""));
                boxes[0].focus();
            } finally {
                verifyBtn.disabled = false;
            }
        });

        resendBtn.addEventListener("click", async () => {
            if (resendBtn.disabled) return;
            resendBtn.disabled = true;
            try {
                const data = await postJSON(cfg.sendOtpUrl, { email: cfg.pendingEmail });
                showToast(data.message, "success", "OTP Sent");
                startTimer(data.cooldown || 60);
                boxes.forEach((b) => (b.value = ""));
                if (data.demo_otp) {
                    // Demo mode: prefill the OTP digits for easy verification.
                    const digits = data.demo_otp.split("");
                    boxes.forEach((b, i) => { b.value = digits[i] || ""; });
                    showToast(`Demo mode OTP: ${data.demo_otp}`, "warning", "Demo Mode");
                }
                boxes[0].focus();
            } catch (err) {
                showToast(err.message || "Failed to resend OTP.", "error", "Failed");
                resendBtn.disabled = false;
            }
        });
    }

    // ------------------------------------------------------------------
    // Dashboard (search / filter / delete)
    // ------------------------------------------------------------------

    function initDashboard() {
        const searchInput = document.getElementById("searchInput");
        const branchFilter = document.getElementById("branchFilter");
        const table = document.getElementById("studentTable");
        if (!searchInput || !table) return;

        const tbody = table.querySelector("tbody");
        const rows = Array.from(tbody.querySelectorAll("tr"));

        const applyFilters = () => {
            const query = searchInput.value.trim().toLowerCase();
            const branch = branchFilter.value;
            let visible = 0;

            rows.forEach((row) => {
                const haystack = (row.dataset.search || "").toLowerCase();
                const rowBranch = row.querySelector(".branch-badge")?.textContent || "";
                const matchesQuery = !query || haystack.includes(query);
                const matchesBranch = !branch || rowBranch === branch;
                const show = matchesQuery && matchesBranch;
                row.style.display = show ? "" : "none";
                if (show) visible += 1;
            });

            // Show / hide the empty state.
            let empty = tbody.querySelector(".filter-empty");
            if (visible === 0) {
                if (!empty) {
                    empty = document.createElement("tr");
                    empty.className = "filter-empty";
                    empty.innerHTML = `<td colspan="7" class="text-center text-muted py-4">
                        <i class="fa-solid fa-magnifying-glass fs-3 d-block mb-2"></i>
                        No records match your search.</td>`;
                    tbody.appendChild(empty);
                }
                empty.style.display = "";
            } else if (empty) {
                empty.remove();
            }
        };

        searchInput.addEventListener("input", applyFilters);
        branchFilter.addEventListener("change", applyFilters);
    }

    /** Delete confirmation for dashboard rows (reads URL from the button). */
    window.confirmDelete = function (button) {
        const registrationId = button.dataset.registrationId;
        const name = button.dataset.studentName;
        const url = button.dataset.deleteUrl;
        if (!url || !registrationId) {
            showToast("Delete URL is missing. Please refresh the page.", "error", "Error");
            return;
        }
        if (!confirm(`Delete the record for ${name} (${registrationId})?\nThis action cannot be undone.`)) {
            return;
        }
        const form = document.getElementById("deleteForm");
        form.action = url;
        form.submit();
    };

    // ------------------------------------------------------------------
    // Admin login (show password toggle)
    // ------------------------------------------------------------------

    function initPasswordToggle() {
        const toggle = document.getElementById("togglePassword");
        if (!toggle) return;
        toggle.addEventListener("click", () => {
            const input = document.getElementById("password");
            const isHidden = input.type === "password";
            input.type = isHidden ? "text" : "password";
            toggle.innerHTML = isHidden
                ? '<i class="fa-regular fa-eye-slash"></i>'
                : '<i class="fa-regular fa-eye"></i>';
        });
    }

    // ------------------------------------------------------------------
    // Bootstrap + initialise
    // ------------------------------------------------------------------

    document.addEventListener("DOMContentLoaded", () => {
        const cfg = resolveConfig();
        initThemeToggle();
        initRegistrationFlow(cfg);
        initOtpPage(cfg);
        initDashboard();
        initPasswordToggle();
    });
})();
