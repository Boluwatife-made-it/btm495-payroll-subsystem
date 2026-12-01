"""
Access Control & Multi-Tenant Isolation Service (Chapter 11 Security Architecture)
Enforces authenticated session scoping, role-based access control (RBAC), and strict
per-tenant (client_id) and per-employee isolation without expanding the 13-class domain schema.
"""

from dataclasses import dataclass
from typing import Optional

from repositories.employee_repository import EmployeeRepository
from repositories.timesheet_repository import TimesheetRepository
from repositories.payroll_repository import PayrollRepository
from repositories.remittance_repository import RemittanceRepository


class AuthenticationError(Exception):
    """Raised when login credentials are unknown or rejected (HTTP 401)."""


@dataclass(frozen=True)
class SessionScope:
    email: str
    role: str
    client_id: Optional[int] = None
    employee_id: Optional[int] = None

    @property
    def actor_label(self) -> str:
        return f"{self.email} ({self.role})"


# Seeded identity directory aligned with the 2 demo tenants and 4 demo employees.
# Keeps prototype authentication realistic without introducing a 14th domain table.
SEEDED_ACCOUNTS = {
    "bolu.olayinka@mnp.ca": {
        "role": "Senior Accounting Technician",
        "client_id": None,
        "employee_id": None,
    },
    "payroll@apexlogistics.ca": {
        "role": "Client Manager",
        "client_id": 101,
        "employee_id": None,
    },
    "admin@boulangeriesl.ca": {
        "role": "Client Manager",
        "client_id": 102,
        "employee_id": None,
    },
    "m.tremblay@apexlogistics.ca": {
        "role": "Employee",
        "client_id": 101,
        "employee_id": 1,
    },
    "s.jenkins@apexlogistics.ca": {
        "role": "Employee",
        "client_id": 101,
        "employee_id": 2,
    },
    "j.beliveau@apexlogistics.ca": {
        "role": "Employee",
        "client_id": 101,
        "employee_id": 3,
    },
    "a.poulin@boulangeriesl.ca": {
        "role": "Employee",
        "client_id": 102,
        "employee_id": 4,
    },
}


class AccessService:
    """Centralizes authentication and tenant/record authorization checks."""

    @staticmethod
    def authenticate(email: str, password: str, requested_role: Optional[str] = None) -> SessionScope:
        norm_email = str(email or "").strip().lower()
        raw_pass = str(password or "").strip()
        if not norm_email or "@" not in norm_email:
            raise ValueError("A valid account email is required to sign in.")
        if not raw_pass:
            raise ValueError("A non-empty password is required to sign in.")

        acct = SEEDED_ACCOUNTS.get(norm_email)
        if not acct:
            raise AuthenticationError(f"Authentication failed: Unrecognized account '{norm_email}'.")

        bound_role = acct["role"]
        if requested_role and str(requested_role).strip() != bound_role:
            raise PermissionError(
                f"Role mismatch: Account '{norm_email}' is bound to '{bound_role}', not '{requested_role}'."
            )

        return SessionScope(
            email=norm_email,
            role=bound_role,
            client_id=acct["client_id"],
            employee_id=acct["employee_id"],
        )

    @staticmethod
    def require_client(session: SessionScope, client_id: int) -> None:
        if session.role == "Senior Accounting Technician":
            return
        if session.client_id != int(client_id):
            raise PermissionError(
                f"Tenant Isolation Violation: Role '{session.role}' for Client #{session.client_id} "
                f"cannot access Client #{client_id}."
            )

    @staticmethod
    def require_employee(session: SessionScope, employee_id: int) -> dict:
        row = EmployeeRepository.get_by_id(int(employee_id))
        if not row:
            raise ValueError(f"Employee #{employee_id} not found.")
        AccessService.require_client(session, row["client_id"])
        if session.role == "Employee" and int(employee_id) != session.employee_id:
            raise PermissionError(
                f"Access control denied: Employee #{session.employee_id} cannot access Employee #{employee_id}."
            )
        return row

    @staticmethod
    def require_timesheet(session: SessionScope, timesheet_id: int) -> dict:
        ts = TimesheetRepository.get_by_id(int(timesheet_id))
        if not ts:
            raise ValueError(f"Timesheet #{timesheet_id} not found.")
        AccessService.require_employee(session, ts["employee_id"])
        return ts

    @staticmethod
    def require_run(session: SessionScope, run_id: int) -> dict:
        run = PayrollRepository.get_run_by_id(int(run_id))
        if not run:
            raise ValueError(f"Payroll Run #{run_id} not found.")
        AccessService.require_client(session, run["client_id"])
        return run

    @staticmethod
    def require_remittance(session: SessionScope, remittance_id: int) -> dict:
        rem = RemittanceRepository.get_by_id(int(remittance_id))
        if not rem:
            raise ValueError(f"Statutory Remittance #{remittance_id} not found.")
        AccessService.require_run(session, rem["run_id"])
        return rem

    @staticmethod
    def visible_clients(session: SessionScope, clients: list) -> list:
        if session.role == "Senior Accounting Technician":
            return clients
        return [c for c in clients if c.get("client_id") == session.client_id]

    @staticmethod
    def own_records(session: SessionScope, records: list) -> list:
        if session.role != "Employee":
            return records
        return [r for r in records if r.get("employee_id") == session.employee_id]
