"""
MNP Centralized Cloud-Based Payroll Subsystem (BTM 495 Working Prototype)
Unified REST API Server with built-in HTTP engine and zero third-party dependency lock.
Exposes JSON endpoints for the MNP Cloud Payroll web frontend and automated testing.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import sys
import urllib.parse
import webbrowser
from http.server import HTTPServer, ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from threading import Timer

# Add project root to Python module path
sys.path.insert(0, str(Path(__file__).parent))

from models.employee import EmployeeProfileUpdate
from repositories.client_repository import ClientRepository
from services.employee_service import EmployeeService
from services.timesheet_service import TimesheetService
from services.compensation_service import CompensationService
from services.remittance_service import RemittanceService
from services.payroll_service import PayrollService

# Chapter 11 & 12 Environment Separation (Development / Testing / Production) & Security Config
VALID_ENVIRONMENTS = {"development", "testing", "production"}
APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
if APP_ENV not in VALID_ENVIRONMENTS:
    APP_ENV = "development"

SESSION_SECRET = os.getenv("MNP_SESSION_SECRET", "mnp-payroll-local-dev-secret-2026")

ROLE_PERMISSIONS = {
    "Senior Accounting Technician": {
        "/api/employees", "/api/employees/update",
        "/api/timesheets/submit", "/api/timesheets/return-for-correction",
        "/api/timesheets/revalidate", "/api/timesheets/archive",
        "/api/timesheets/update", "/api/timesheets/attendance",
        "/api/compensation/update", "/api/remittances/transmit",
        "/api/payroll/calculate", "/api/payroll/recalculate",
        "/api/payroll/resubmit", "/api/payroll/tax-slips/generate",
    },
    "Client Manager": {
        "/api/employees", "/api/employees/update",
        "/api/timesheets/return-for-correction",
        "/api/payroll/approve", "/api/payroll/reject",
        "/api/payroll/tax-slips/generate", "/api/compensation/update",
    },
    "Employee": {
        "/api/timesheets/submit", "/api/timesheets/update",
        "/api/timesheets/attendance", "/api/timesheets/revalidate",
    },
}

EMPLOYEE_FORBIDDEN_GET_PATHS = {
    "/api/compensation/audit",
    "/api/remittances",
    "/api/payroll/runs",
    "/api/payroll/stubs",
    "/api/payroll/tax-slips",
}


def issue_session_token(email: str, role: str) -> str:
    payload_bytes = json.dumps(
        {"email": email.strip().lower(), "role": role},
        separators=(",", ":"),
    ).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    sig = hmac.new(SESSION_SECRET.encode("utf-8"), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_session_token(token: str):
    raw = str(token or "").strip()
    if "." not in raw:
        return None
    b64_payload, sig = raw.split(".", 1)
    expected = hmac.new(SESSION_SECRET.encode("utf-8"), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        padded = b64_payload + "=" * (-len(b64_payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        return None
    email = data.get("email")
    role = data.get("role")
    if isinstance(email, str) and role in ROLE_PERMISSIONS:
        return {"email": email, "role": role}
    return None


class PayrollAPIHandler(BaseHTTPRequestHandler):
    """Handles HTTP requests with restricted CORS, RBAC authorization, and JSON support."""

    def _resolve_cors_origin(self) -> str:
        configured = os.getenv("CORS_ORIGIN", "").strip()
        if configured:
            return configured
        req_origin = self.headers.get("Origin", "").strip()
        if req_origin and re.fullmatch(r"http://(?:localhost|127\.0\.0\.1)(?::\d{1,5})?", req_origin):
            return req_origin
        return "http://localhost:8000"

    def _set_headers(self, status=200, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Access-Control-Allow-Origin", self._resolve_cors_origin())
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Session-Token")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def _extract_verified_role(self):
        token = self.headers.get("X-Session-Token", "").strip()
        auth_hdr = self.headers.get("Authorization", "").strip()
        if auth_hdr.startswith("Bearer "):
            token = auth_hdr[7:].strip()
        role_hdr = self.headers.get("X-User-Role", "").strip()

        if token:
            verified = verify_session_token(token)
            if not verified:
                raise PermissionError("Authentication failed: Invalid or tampered session token.")
            return verified["role"]

        if role_hdr:
            raise PermissionError(
                "Authentication required: Unsigned X-User-Role header is rejected; sign in via /api/auth/login."
            )

        current_env = os.getenv("APP_ENV", APP_ENV).strip().lower()
        if current_env == "production":
            raise PermissionError("Authentication required: Production environment requires a signed X-Session-Token.")
        return None

    def _authorize_get(self, path: str):
        if path in ("/", "/index.html", "/api/health"):
            return None
        active_role = self._extract_verified_role()
        if active_role == "Employee" and path in EMPLOYEE_FORBIDDEN_GET_PATHS:
            raise PermissionError(
                f"Access control denied (Ch. 11 Authorization): Role 'Employee' cannot read '{path}'."
            )
        return active_role

    def _authorize_post(self, path: str):
        """
        Chapter 11 Security NFR (Authentication & Access Control):
        Verifies signed HMAC session token and enforces role-based separation of duties.
        """
        if path == "/api/auth/login":
            return None
        active_role = self._extract_verified_role()
        if active_role is not None and path not in ROLE_PERMISSIONS.get(active_role, set()):
            raise PermissionError(
                f"Access control denied (Ch. 11 Authorization): Role '{active_role}' is not permitted to execute '{path}'."
            )
        return active_role

    def do_OPTIONS(self):
        """Pre-flight CORS handler."""
        self._set_headers(204)

    def do_HEAD(self):
        """Handles HEAD requests by returning headers only without a response body."""
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        try:
            self._authorize_get(path)
            if path in ("/", "/index.html"):
                html_path = Path(__file__).parent / "frontend" / "index.html"
                if html_path.exists():
                    self._set_headers(200, content_type="text/html; charset=utf-8")
                else:
                    self._set_headers(404, content_type="text/plain")
            elif path in {
                "/api/health", "/api/clients", "/api/employees", "/api/timesheets",
                "/api/timesheets/attendance", "/api/compensation/audit",
                "/api/remittances", "/api/payroll/runs", "/api/payroll/stubs",
                "/api/payroll/tax-slips",
            }:
                self._set_headers(200)
            else:
                self._set_headers(404)
        except PermissionError:
            self._set_headers(403)

    def _parse_body(self):
        content_length = int(self.headers.get("Content-Length", 0))
        if content_length > 0:
            body = self.rfile.read(content_length)
            return json.loads(body.decode("utf-8"))
        return {}

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        try:
            self._authorize_get(path)

            # 0. Serve Frontend UI Dashboard
            if path in ("/", "/index.html"):
                html_path = Path(__file__).parent / "frontend" / "index.html"
                if html_path.exists():
                    with open(html_path, "rb") as f:
                        content = f.read()
                    self._set_headers(200, content_type="text/html; charset=utf-8")
                    self.wfile.write(content)
                    return
                else:
                    self._set_headers(404, content_type="text/plain")
                    self.wfile.write(b"Frontend not found")
                    return
            # 1. Healthcheck
            if path == "/api/health":
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "status": "healthy",
                    "service": "MNP Payroll Subsystem",
                    "environment": APP_ENV,
                    "concurrency": "ThreadingHTTPServer",
                }).encode("utf-8"))

            # 2. Multi-Tenant Clients
            elif path == "/api/clients":
                clients = ClientRepository.get_all()
                self._set_headers(200)
                self.wfile.write(json.dumps({"clients": clients}).encode("utf-8"))

            # 3. UC1: Employees by Client
            elif path == "/api/employees":
                client_id = int(query.get("client_id", [101])[0])
                employees = EmployeeService.get_employees_by_client(client_id)
                self._set_headers(200)
                self.wfile.write(json.dumps({"client_id": client_id, "employees": employees}).encode("utf-8"))

            # 4. UC2: Timesheets by Client
            elif path == "/api/timesheets":
                client_id = int(query.get("client_id", [101])[0])
                timesheets = TimesheetService.get_timesheets_for_client(client_id)
                self._set_headers(200)
                self.wfile.write(json.dumps({"client_id": client_id, "timesheets": timesheets}).encode("utf-8"))

            # 4b. UC2: Persisted Daily Attendance Records for a Timesheet
            elif path == "/api/timesheets/attendance":
                ts_id = int(query.get("timesheet_id", [3])[0])
                records = TimesheetService.get_attendance_records(ts_id)
                self._set_headers(200)
                self.wfile.write(json.dumps({"timesheet_id": ts_id, "attendance_records": records}).encode("utf-8"))

            # 5. UC3: SOX Audit Trail Badges
            elif path == "/api/compensation/audit":
                client_id = int(query.get("client_id", [101])[0])
                audit_records = CompensationService.get_audit_trail(client_id=client_id)
                self._set_headers(200)
                self.wfile.write(json.dumps({"audit_trail": audit_records}).encode("utf-8"))

            # 6. UC4: Statutory Remittances (by run_id or latest for tenant client_id)
            elif path == "/api/remittances":
                if "run_id" in query:
                    remittance = RemittanceService.get_remittance_by_run(int(query["run_id"][0]))
                elif "client_id" in query:
                    remittance = RemittanceService.get_remittance_by_client(int(query["client_id"][0]))
                else:
                    remittance = RemittanceService.get_remittance_by_run(1)
                self._set_headers(200)
                self.wfile.write(json.dumps({"remittance": remittance}).encode("utf-8"))

            # 7. UC5: Payroll Runs
            elif path == "/api/payroll/runs":
                client_id = int(query.get("client_id", [101])[0])
                runs = PayrollService.get_runs_by_client(client_id)
                self._set_headers(200)
                self.wfile.write(json.dumps({"client_id": client_id, "payroll_runs": runs}).encode("utf-8"))

            # 8. UC5: Pay Stubs for a Run
            elif path == "/api/payroll/stubs":
                run_id = int(query.get("run_id", [1])[0])
                stubs = PayrollService.get_stubs_by_run(run_id)
                self._set_headers(200)
                self.wfile.write(json.dumps({"run_id": run_id, "pay_stubs": stubs}).encode("utf-8"))

            # 9. UC5: Tax Slips (T4 & Releve 1)
            elif path == "/api/payroll/tax-slips":
                client_id = int(query["client_id"][0]) if "client_id" in query else None
                employee_id = int(query["employee_id"][0]) if "employee_id" in query else None
                tax_year = int(query["tax_year"][0]) if "tax_year" in query else None
                slips = PayrollService.get_tax_slips(client_id=client_id, employee_id=employee_id, tax_year=tax_year)
                self._set_headers(200)
                self.wfile.write(json.dumps({"tax_slips": slips}).encode("utf-8"))

            else:
                self._set_headers(404)
                self.wfile.write(json.dumps({"error": f"Endpoint '{path}' not found."}).encode("utf-8"))

        except PermissionError as pe:
            self._set_headers(403)
            self.wfile.write(json.dumps({"error": "Forbidden", "message": str(pe)}).encode("utf-8"))
        except Exception as e:
            self._set_headers(500)
            self.wfile.write(json.dumps({"error": str(e)}).encode("utf-8"))

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        body = self._parse_body()

        try:
            self._authorize_post(path)

            # 0. Ch. 10 #0.0 Sign-In Gate & Ch. 11 Session Authentication
            if path == "/api/auth/login":
                email = str(body.get("email") or "bolu.olayinka@mnp.ca").strip()
                role = str(body.get("role") or "Senior Accounting Technician").strip()
                if "@" not in email or role not in ROLE_PERMISSIONS:
                    raise ValueError(f"Invalid credentials or unsupported role '{role}'.")
                token = issue_session_token(email, role)
                self._set_headers(200)
                self.wfile.write(json.dumps({
                    "authenticated": True,
                    "email": email,
                    "role": role,
                    "token": token,
                    "environment": APP_ENV,
                }).encode("utf-8"))

            # 1. UC1: Onboard Employee (Chapter 7 E.1: Pass Object / Cohesive Payload)
            elif path == "/api/employees":
                res = EmployeeService.create_employee(**body)
                self._set_headers(201)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 1b. UC1: Edit Employee Record (SubFlow 3S.2 via EmployeeProfileUpdate Parameter Object)
            elif path == "/api/employees/update":
                emp_id = int(body["employee_id"])
                profile = EmployeeProfileUpdate.from_dict(emp_id, body)
                res = EmployeeService.update_employee(profile)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 2. UC2: Submit Timesheet
            elif path == "/api/timesheets/submit":
                ts_id = int(body["timesheet_id"])
                res = TimesheetService.submit_timesheet(ts_id)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 2b. UC2: Return Submitted Timesheet for Correction (M4 Remediation)
            elif path == "/api/timesheets/return-for-correction":
                ts_id = int(body["timesheet_id"])
                reason = body.get("reason", "Hours require correction")
                res = TimesheetService.return_for_correction(ts_id, reason)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 2c. UC2: Revalidate Corrected Timesheet (M4 Remediation)
            elif path == "/api/timesheets/revalidate":
                ts_id = int(body["timesheet_id"])
                res = TimesheetService.revalidate_timesheet(ts_id)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 2d. UC2: Archive Locked Timesheet After Year-End Finalization (M4 Remediation)
            elif path == "/api/timesheets/archive":
                ts_id = int(body["timesheet_id"])
                tax_finalized = bool(body.get("tax_year_finalized", True))
                res = TimesheetService.archive_timesheet(ts_id, tax_year_finalized=tax_finalized)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 3. UC2: Update Hours (with Lockout & Editable State Check)
            elif path == "/api/timesheets/update":
                ts_id = int(body["timesheet_id"])
                reg = float(body["regular_hours"])
                ot = float(body["overtime_hours"])
                res = TimesheetService.update_hours(ts_id, reg, ot)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 3b. UC2: Persist Daily AttendanceRecord Part (Ch. 9 DAM Persistence)
            elif path == "/api/timesheets/attendance":
                ts_id = int(body["timesheet_id"])
                res = TimesheetService.add_attendance_record(
                    timesheet_id=ts_id,
                    work_date=body["work_date"],
                    regular_hours=float(body.get("regular_hours", 0.0)),
                    overtime_hours=float(body.get("overtime_hours", 0.0)),
                    activity_notes=body.get("activity_notes", "")
                )
                self._set_headers(201)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 4. UC3: Modify Wage & Create SOX Audit Log
            elif path == "/api/compensation/update":
                emp_id = int(body["employee_id"])
                new_rate = float(body["new_rate"])
                reason = body.get("reason", "Annual Performance Review")
                authorized_by = body.get("authorized_by", "Accounting Technician")
                res = CompensationService.update_employee_wage(emp_id, new_rate, reason, authorized_by)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 5. UC4: Transmit Statutory Remittance
            elif path == "/api/remittances/transmit":
                rem_id = int(body["remittance_id"])
                timeout = bool(body.get("simulate_timeout", False))
                res = RemittanceService.transmit_remittance(rem_id, simulate_timeout=timeout)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 6. UC5: Calculate New Pay Run
            elif path == "/api/payroll/calculate":
                client_id = int(body.get("client_id", 101))
                p_start = body.get("period_start", "2026-10-01")
                p_end = body.get("period_end", "2026-10-15")
                res = PayrollService.calculate_new_run(client_id, p_start, p_end)
                self._set_headers(201)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 7. UC5: Approve Pay Run (Locks Timesheets - Direct Functional Call, Ch. 8 No Control Coupling)
            elif path == "/api/payroll/approve":
                run_id = int(body["run_id"])
                res = PayrollService.approve_run(run_id)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 8. UC5: Reject Pay Run (Triggers Technician Alert Banner - Direct Functional Call)
            elif path == "/api/payroll/reject":
                run_id = int(body["run_id"])
                reason = body.get("reason", "Discrepancy in reported hours")
                rejected_by = body.get("rejected_by", "Client Manager")
                res = PayrollService.reject_run(run_id, reason=reason, rejected_by=rejected_by)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 8a. UC5: Recalculate Rejected Pay Run (M4 State Machine: Rejected -> Recalculated)
            elif path == "/api/payroll/recalculate":
                run_id = int(body["run_id"])
                res = PayrollService.recalculate_rejected_run(run_id)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 8b. UC5: Resubmit Recalculated Pay Run (M4 State Machine: Recalculated -> Pending_Approval)
            elif path == "/api/payroll/resubmit":
                run_id = int(body["run_id"])
                res = PayrollService.resubmit_for_approval(run_id)
                self._set_headers(200)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            # 9. UC5: Generate Tax Slips (T4 & Releve 1)
            elif path == "/api/payroll/tax-slips/generate":
                client_id = int(body.get("client_id", 101))
                tax_year = int(body.get("tax_year", 2026))
                res = PayrollService.generate_tax_slips(client_id=client_id, tax_year=tax_year)
                self._set_headers(201)
                self.wfile.write(json.dumps(res).encode("utf-8"))

            else:
                self._set_headers(404)
                self.wfile.write(json.dumps({"error": f"POST endpoint '{path}' not found."}).encode("utf-8"))

        except PermissionError as pe:
            self._set_headers(403)
            self.wfile.write(json.dumps({"error": "Forbidden", "message": str(pe)}).encode("utf-8"))
        except ValueError as ve:
            self._set_headers(400)
            self.wfile.write(json.dumps({"error": "Bad Request", "message": str(ve)}).encode("utf-8"))
        except Exception as e:
            self._set_headers(500)
            self.wfile.write(json.dumps({"error": "Internal Error", "message": str(e)}).encode("utf-8"))


def run_server(port=None, host=None):
    if port is None:
        port = int(os.getenv("PORT", 8000))
    if host is None:
        host = os.getenv("HOST", "127.0.0.1")
    server_address = (host, port)
    httpd = ThreadingHTTPServer(server_address, PayrollAPIHandler)
    print(f"============================================================")
    print(f" MNP Payroll Subsystem Prototype REST API Server [{APP_ENV.upper()}]")
    print(f" Web Dashboard: http://{host}:{port}")
    print(f" API Health:    http://{host}:{port}/api/health")
    print(f" Engine:        ThreadingHTTPServer + SQLite / Supabase Cloud")
    print(f"============================================================")

    # Automatically launch web browser on Windows/Mac/Linux
    if os.getenv("NO_BROWSER", "0") != "1":
        def open_browser():
            try:
                webbrowser.open(f"http://localhost:{port}")
            except Exception:
                pass
        Timer(1.2, open_browser).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[Server Info] Shutting down gracefully.")
        httpd.server_close()


if __name__ == "__main__":
    run_server()
