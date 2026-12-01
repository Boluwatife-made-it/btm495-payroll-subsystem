"""
MNP Centralized Cloud-Based Payroll Subsystem (BTM 495 Working Prototype)
Unified REST API Server with built-in HTTP engine and zero third-party dependency lock.
Exposes JSON endpoints for the MNP Cloud Payroll web frontend and automated testing.
"""

import base64
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import sys
import time
import urllib.parse
import webbrowser
from http.server import HTTPServer, ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from threading import Timer

# Add project root to Python module path
sys.path.insert(0, str(Path(__file__).parent))

from models.employee import EmployeeProfileUpdate
from repositories.client_repository import ClientRepository
from services.access_service import AccessService, AuthenticationError, SessionScope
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

# Ephemeral 256-bit secret if MNP_SESSION_SECRET is not provided (no hardcoded fallback)
SESSION_SECRET = os.getenv("MNP_SESSION_SECRET", "").strip() or secrets.token_hex(32)
TOKEN_TTL_SECONDS = int(os.getenv("MNP_TOKEN_TTL_SECONDS", 28800))  # 8 hours default

PUBLIC_GET_PATHS = {"/", "/index.html", "/api/health"}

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


def issue_session_token(
    email: str,
    role: str,
    client_id=None,
    employee_id=None,
    ttl_seconds: int = TOKEN_TTL_SECONDS,
) -> str:
    payload = {
        "email": email.strip().lower(),
        "role": role,
        "client_id": client_id,
        "employee_id": employee_id,
        "exp": int(time.time()) + int(ttl_seconds),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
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

    exp = data.get("exp")
    if not isinstance(exp, (int, float)) or time.time() > exp:
        return None

    email = data.get("email")
    role = data.get("role")
    if isinstance(email, str) and role in ROLE_PERMISSIONS:
        return SessionScope(
            email=email,
            role=role,
            client_id=data.get("client_id"),
            employee_id=data.get("employee_id"),
        )
    return None


def _field(body: dict, key: str, default=None):
    return body.get(key, default)


def _int_field(body: dict, key: str, default=None) -> int:
    val = body.get(key, default)
    if val is None or isinstance(val, bool):
        raise ValueError(f"Field '{key}' must be an integer.")
    try:
        return int(val)
    except (TypeError, ValueError):
        raise ValueError(f"Field '{key}' must be an integer, got '{val}'.")


def _number_field(body: dict, key: str, default=None) -> float:
    val = body.get(key, default)
    if val is None or isinstance(val, bool):
        raise ValueError(f"Field '{key}' must be a finite number.")
    try:
        num = float(val)
    except (TypeError, ValueError):
        raise ValueError(f"Field '{key}' must be a finite number, got '{val}'.")
    if not math.isfinite(num):
        raise ValueError(f"Field '{key}' must be a finite number, got '{val}'.")
    return num


def _bool_field(body: dict, key: str, default: bool = False) -> bool:
    if key not in body or body[key] is None:
        return default
    val = body[key]
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        low = val.strip().lower()
        if low in ("true", "1", "yes"):
            return True
        if low in ("false", "0", "no"):
            return False
    if isinstance(val, (int, float)) and val in (0, 1):
        return bool(val)
    raise ValueError(f"Field '{key}' must be a boolean, got '{val}'.")


def _query_int(query: dict, key: str, default=None):
    if key not in query:
        return default
    raw = query[key][0]
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ValueError(f"Query parameter '{key}' must be an integer, got '{raw}'.")


class PayrollAPIHandler(BaseHTTPRequestHandler):
    """Handles HTTP requests with restricted CORS, RBAC authorization, tenant isolation, and JSON support."""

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

    def _send_json(self, status: int, payload: dict):
        body = json.dumps(payload, allow_nan=False).encode("utf-8")
        self._set_headers(status)
        self.wfile.write(body)

    def _extract_session(self) -> SessionScope:
        token = self.headers.get("X-Session-Token", "").strip()
        auth_hdr = self.headers.get("Authorization", "").strip()
        if auth_hdr.startswith("Bearer "):
            token = auth_hdr[7:].strip()
        role_hdr = self.headers.get("X-User-Role", "").strip()

        if token:
            session = verify_session_token(token)
            if not session:
                raise PermissionError("Authentication failed: Invalid, expired, or tampered session token.")
            return session

        if role_hdr:
            raise PermissionError(
                "Authentication required: Unsigned X-User-Role header is rejected; sign in via /api/auth/login."
            )

        raise PermissionError("Authentication required: Sign in via /api/auth/login and provide X-Session-Token.")

    def _authorize_get(self, path: str):
        if path in PUBLIC_GET_PATHS:
            return None
        session = self._extract_session()
        if session.role == "Employee" and path in EMPLOYEE_FORBIDDEN_GET_PATHS:
            raise PermissionError(
                f"Access control denied (Ch. 11 Authorization): Role 'Employee' cannot read '{path}'."
            )
        return session

    def _authorize_post(self, path: str):
        """
        Chapter 11 Security NFR (Authentication & Access Control):
        Always verifies signed HMAC session token and enforces role-based separation of duties.
        """
        if path == "/api/auth/login":
            return None
        session = self._extract_session()
        if path not in ROLE_PERMISSIONS.get(session.role, set()):
            raise PermissionError(
                f"Access control denied (Ch. 11 Authorization): Role '{session.role}' is not permitted to execute '{path}'."
            )
        return session

    def _client_id_for(self, session: SessionScope, requested_client_id=None) -> int:
        if requested_client_id is None:
            cid = session.client_id if session.client_id is not None else 101
        else:
            cid = int(requested_client_id)
        AccessService.require_client(session, cid)
        return cid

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

    def _parse_body(self) -> dict:
        raw_len = self.headers.get("Content-Length", "0").strip()
        try:
            content_length = int(raw_len)
        except ValueError:
            raise ValueError(f"Invalid Content-Length header '{raw_len}'.")
        if content_length < 0:
            raise ValueError("Invalid negative Content-Length header.")
        if content_length == 0:
            return {}
        raw_bytes = self.rfile.read(content_length)
        try:
            parsed = json.loads(raw_bytes.decode("utf-8"))
        except Exception:
            raise ValueError("Malformed JSON request body.")
        if not isinstance(parsed, dict):
            raise ValueError("Request body must be a JSON object.")
        return parsed

    def do_GET(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path
        query = urllib.parse.parse_qs(parsed_url.query)

        try:
            session = self._authorize_get(path)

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
                self._send_json(200, {
                    "status": "healthy",
                    "service": "MNP Payroll Subsystem",
                    "environment": APP_ENV,
                    "concurrency": "ThreadingHTTPServer",
                })

            # 2. Multi-Tenant Clients
            elif path == "/api/clients":
                clients = AccessService.visible_clients(session, ClientRepository.get_all())
                self._send_json(200, {"clients": clients})

            # 3. UC1: Employees by Client
            elif path == "/api/employees":
                req_cid = _query_int(query, "client_id", None)
                client_id = self._client_id_for(session, req_cid)
                employees = AccessService.own_records(session, EmployeeService.get_employees_by_client(client_id))
                self._send_json(200, {"client_id": client_id, "employees": employees})

            # 4. UC2: Timesheets by Client
            elif path == "/api/timesheets":
                req_cid = _query_int(query, "client_id", None)
                client_id = self._client_id_for(session, req_cid)
                timesheets = AccessService.own_records(session, TimesheetService.get_timesheets_for_client(client_id))
                self._send_json(200, {"client_id": client_id, "timesheets": timesheets})

            # 4b. UC2: Persisted Daily Attendance Records for a Timesheet
            elif path == "/api/timesheets/attendance":
                ts_id = _query_int(query, "timesheet_id", 3)
                AccessService.require_timesheet(session, ts_id)
                records = TimesheetService.get_attendance_records(ts_id)
                self._send_json(200, {"timesheet_id": ts_id, "attendance_records": records})

            # 5. UC3: SOX Audit Trail Badges
            elif path == "/api/compensation/audit":
                req_cid = _query_int(query, "client_id", None)
                client_id = self._client_id_for(session, req_cid)
                audit_records = CompensationService.get_audit_trail(client_id=client_id)
                self._send_json(200, {"audit_trail": audit_records})

            # 6. UC4: Statutory Remittances (by run_id or latest for tenant client_id)
            elif path == "/api/remittances":
                if "run_id" in query:
                    run_id = _query_int(query, "run_id")
                    AccessService.require_run(session, run_id)
                    remittance = RemittanceService.get_remittance_by_run(run_id)
                elif "client_id" in query:
                    client_id = self._client_id_for(session, _query_int(query, "client_id"))
                    remittance = RemittanceService.get_remittance_by_client(client_id)
                else:
                    client_id = self._client_id_for(session, None)
                    remittance = RemittanceService.get_remittance_by_client(client_id)
                self._send_json(200, {"remittance": remittance})

            # 7. UC5: Payroll Runs
            elif path == "/api/payroll/runs":
                req_cid = _query_int(query, "client_id", None)
                client_id = self._client_id_for(session, req_cid)
                runs = PayrollService.get_runs_by_client(client_id)
                self._send_json(200, {"client_id": client_id, "payroll_runs": runs})

            # 8. UC5: Pay Stubs for a Run
            elif path == "/api/payroll/stubs":
                run_id = _query_int(query, "run_id", 1)
                AccessService.require_run(session, run_id)
                stubs = PayrollService.get_stubs_by_run(run_id)
                self._send_json(200, {"run_id": run_id, "pay_stubs": stubs})

            # 9. UC5: Tax Slips (T4 & Releve 1)
            elif path == "/api/payroll/tax-slips":
                req_cid = _query_int(query, "client_id", None)
                employee_id = _query_int(query, "employee_id", None)
                tax_year = _query_int(query, "tax_year", None)
                if employee_id is not None:
                    emp = AccessService.require_employee(session, employee_id)
                    client_id = emp["client_id"]
                elif req_cid is not None or session.client_id is not None:
                    client_id = self._client_id_for(session, req_cid)
                else:
                    client_id = None
                slips = PayrollService.get_tax_slips(client_id=client_id, employee_id=employee_id, tax_year=tax_year)
                self._send_json(200, {"tax_slips": slips})

            else:
                self._send_json(404, {"error": f"Endpoint '{path}' not found."})

        except PermissionError as pe:
            self._send_json(403, {"error": "Forbidden", "message": str(pe)})
        except ValueError as ve:
            self._send_json(400, {"error": "Bad Request", "message": str(ve)})
        except Exception as e:
            self._send_json(500, {"error": str(e)})

    def do_POST(self):
        parsed_url = urllib.parse.urlparse(self.path)
        path = parsed_url.path

        try:
            body = self._parse_body()
            session = self._authorize_post(path)

            # 0. Ch. 10 #0.0 Sign-In Gate & Ch. 11 Session Authentication
            if path == "/api/auth/login":
                email = _field(body, "email", "")
                password = _field(body, "password", "")
                requested_role = _field(body, "role", None)
                acct_scope = AccessService.authenticate(email=email, password=password, requested_role=requested_role)
                token = issue_session_token(
                    email=acct_scope.email,
                    role=acct_scope.role,
                    client_id=acct_scope.client_id,
                    employee_id=acct_scope.employee_id,
                )
                self._send_json(200, {
                    "authenticated": True,
                    "email": acct_scope.email,
                    "role": acct_scope.role,
                    "client_id": acct_scope.client_id,
                    "employee_id": acct_scope.employee_id,
                    "token": token,
                    "environment": APP_ENV,
                })

            # 1. UC1: Onboard Employee (Chapter 7 E.1: Pass Object / Cohesive Payload)
            elif path == "/api/employees":
                client_id = self._client_id_for(session, _int_field(body, "client_id", session.client_id))
                if not ClientRepository.get_by_id(client_id):
                    raise ValueError(f"Client #{client_id} not found.")
                payload = dict(body)
                payload["client_id"] = client_id
                if "hourly_rate" in payload:
                    payload["hourly_rate"] = _number_field(payload, "hourly_rate")
                if "base_salary" in payload:
                    payload["base_salary"] = _number_field(payload, "base_salary")
                res = EmployeeService.create_employee(**payload)
                self._send_json(201, res)

            # 1b. UC1: Edit Employee Record (SubFlow 3S.2 via EmployeeProfileUpdate Parameter Object)
            elif path == "/api/employees/update":
                emp_id = _int_field(body, "employee_id")
                AccessService.require_employee(session, emp_id)
                profile = EmployeeProfileUpdate.from_dict(emp_id, body)
                res = EmployeeService.update_employee(profile)
                self._send_json(200, res)

            # 2. UC2: Submit Timesheet
            elif path == "/api/timesheets/submit":
                ts_id = _int_field(body, "timesheet_id")
                AccessService.require_timesheet(session, ts_id)
                res = TimesheetService.submit_timesheet(ts_id)
                self._send_json(200, res)

            # 2b. UC2: Return Submitted Timesheet for Correction (M4 Remediation)
            elif path == "/api/timesheets/return-for-correction":
                ts_id = _int_field(body, "timesheet_id")
                AccessService.require_timesheet(session, ts_id)
                reason = _field(body, "reason", None)
                res = TimesheetService.return_for_correction(ts_id, reason)
                self._send_json(200, res)

            # 2c. UC2: Revalidate Corrected Timesheet (M4 Remediation)
            elif path == "/api/timesheets/revalidate":
                ts_id = _int_field(body, "timesheet_id")
                AccessService.require_timesheet(session, ts_id)
                res = TimesheetService.revalidate_timesheet(ts_id)
                self._send_json(200, res)

            # 2d. UC2: Archive Locked Timesheet After Year-End Finalization (M4 Remediation)
            elif path == "/api/timesheets/archive":
                ts_id = _int_field(body, "timesheet_id")
                AccessService.require_timesheet(session, ts_id)
                tax_finalized = _bool_field(body, "tax_year_finalized", True)
                res = TimesheetService.archive_timesheet(ts_id, tax_year_finalized=tax_finalized)
                self._send_json(200, res)

            # 3. UC2: Update Hours (with Lockout & Editable State Check)
            elif path == "/api/timesheets/update":
                ts_id = _int_field(body, "timesheet_id")
                AccessService.require_timesheet(session, ts_id)
                reg = _number_field(body, "regular_hours")
                ot = _number_field(body, "overtime_hours")
                res = TimesheetService.update_hours(ts_id, reg, ot)
                self._send_json(200, res)

            # 3b. UC2: Persist Daily AttendanceRecord Part (Ch. 9 DAM Persistence)
            elif path == "/api/timesheets/attendance":
                ts_id = _int_field(body, "timesheet_id")
                AccessService.require_timesheet(session, ts_id)
                work_date = _field(body, "work_date", None)
                reg = _number_field(body, "regular_hours", 0.0)
                ot = _number_field(body, "overtime_hours", 0.0)
                notes = str(_field(body, "activity_notes", "") or "")
                res = TimesheetService.add_attendance_record(
                    timesheet_id=ts_id,
                    work_date=work_date,
                    regular_hours=reg,
                    overtime_hours=ot,
                    activity_notes=notes,
                )
                self._send_json(201, res)

            # 4. UC3: Modify Wage & Create SOX Audit Log (SOX authorizer bound to authenticated session)
            elif path == "/api/compensation/update":
                emp_id = _int_field(body, "employee_id")
                AccessService.require_employee(session, emp_id)
                new_rate = _number_field(body, "new_rate")
                reason = _field(body, "reason", None)
                res = CompensationService.update_employee_wage(emp_id, new_rate, reason, session.actor_label)
                self._send_json(200, res)

            # 5. UC4: Transmit Statutory Remittance
            elif path == "/api/remittances/transmit":
                rem_id = _int_field(body, "remittance_id")
                AccessService.require_remittance(session, rem_id)
                timeout = _bool_field(body, "simulate_timeout", False)
                res = RemittanceService.transmit_remittance(rem_id, simulate_timeout=timeout)
                self._send_json(200, res)

            # 6. UC5: Calculate New Pay Run
            elif path == "/api/payroll/calculate":
                client_id = self._client_id_for(session, _int_field(body, "client_id", 101))
                p_start = str(_field(body, "period_start", "2026-10-01"))
                p_end = str(_field(body, "period_end", "2026-10-15"))
                res = PayrollService.calculate_new_run(client_id, p_start, p_end)
                self._send_json(201, res)

            # 7. UC5: Approve Pay Run (Locks Paid Employees' Timesheets - Ch. 8 No Control Coupling)
            elif path == "/api/payroll/approve":
                run_id = _int_field(body, "run_id")
                AccessService.require_run(session, run_id)
                res = PayrollService.approve_run(run_id)
                self._send_json(200, res)

            # 8. UC5: Reject Pay Run (Triggers Technician Alert Banner - actor bound to session)
            elif path == "/api/payroll/reject":
                run_id = _int_field(body, "run_id")
                AccessService.require_run(session, run_id)
                reason = _field(body, "reason", None)
                res = PayrollService.reject_run(run_id, reason=reason, rejected_by=session.actor_label)
                self._send_json(200, res)

            # 8a. UC5: Recalculate Rejected Pay Run (M4 State Machine: Rejected -> Recalculated)
            elif path == "/api/payroll/recalculate":
                run_id = _int_field(body, "run_id")
                AccessService.require_run(session, run_id)
                res = PayrollService.recalculate_rejected_run(run_id)
                self._send_json(200, res)

            # 8b. UC5: Resubmit Recalculated Pay Run (M4 State Machine: Recalculated -> Pending_Approval)
            elif path == "/api/payroll/resubmit":
                run_id = _int_field(body, "run_id")
                AccessService.require_run(session, run_id)
                res = PayrollService.resubmit_for_approval(run_id)
                self._send_json(200, res)

            # 9. UC5: Generate Tax Slips (T4 & Releve 1)
            elif path == "/api/payroll/tax-slips/generate":
                client_id = self._client_id_for(session, _int_field(body, "client_id", 101))
                tax_year = _int_field(body, "tax_year", 2026)
                res = PayrollService.generate_tax_slips(client_id=client_id, tax_year=tax_year)
                self._send_json(201, res)

            else:
                self._send_json(404, {"error": f"POST endpoint '{path}' not found."})

        except AuthenticationError as ae:
            self._send_json(401, {"error": "Unauthorized", "message": str(ae)})
        except PermissionError as pe:
            self._send_json(403, {"error": "Forbidden", "message": str(pe)})
        except (ValueError, TypeError, KeyError) as ve:
            self._send_json(400, {"error": "Bad Request", "message": str(ve)})
        except Exception as e:
            self._send_json(500, {"error": "Internal Error", "message": str(e)})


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
    print(f" Engine:        ThreadingHTTPServer + SQLite3 (PostgreSQL-ready DDL)")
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
