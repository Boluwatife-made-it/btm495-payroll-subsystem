"""
Employee Domain Model (Use Case 1: Manage Employee Information)
Master record for individual client personnel.
Aligns with Dennis, Wixom & Tegarden (Chapter 5: Structural Modeling):
- Multiplicity: Employee (1) <-> (0..1) BankAccount (Optional Direct Deposit).
- New or incomplete employee records can be created before banking details are assigned.
"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class EmployeeProfileUpdate:
    """
    Parameter Object encapsulating employee profile updates (Chapter 7 Factoring & Ch. 8 Coupling).
    Eliminates fragile 13-scalar parameter chains across controller, service, and repository layers.
    """
    employee_id: int
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    status: Optional[str] = None
    job_title: Optional[str] = None
    department: Optional[str] = None
    employment_type: Optional[str] = None
    institution_number: Optional[str] = None
    transit_number: Optional[str] = None
    account_number: Optional[str] = None
    account_type: Optional[str] = None

    def __post_init__(self):
        self.employee_id = int(self.employee_id)
        for field_name in (
            "first_name", "last_name", "email", "phone", "status",
            "job_title", "department", "employment_type",
            "institution_number", "transit_number", "account_number", "account_type"
        ):
            val = getattr(self, field_name)
            if val is not None:
                setattr(self, field_name, str(val).strip())

    def has_employee_fields(self) -> bool:
        return any(
            getattr(self, field_name) is not None
            for field_name in ("first_name", "last_name", "email", "phone", "status")
        )

    def has_bank_fields(self) -> bool:
        """Returns True if any direct deposit coordinate was supplied in this update."""
        return any(
            val is not None and val != ""
            for val in (self.institution_number, self.transit_number, self.account_number, self.account_type)
        )

    def has_job_fields(self) -> bool:
        return any(
            getattr(self, field_name) is not None
            for field_name in ("job_title", "department", "employment_type")
        )

    @classmethod
    def from_dict(cls, employee_id: int, data: dict) -> "EmployeeProfileUpdate":
        return cls(
            employee_id=int(employee_id),
            first_name=data.get("first_name"),
            last_name=data.get("last_name"),
            email=data.get("email"),
            phone=data.get("phone"),
            status=data.get("status"),
            job_title=data.get("job_title"),
            department=data.get("department"),
            employment_type=data.get("employment_type"),
            institution_number=data.get("institution_number"),
            transit_number=data.get("transit_number"),
            account_number=data.get("account_number"),
            account_type=data.get("account_type"),
        )


class Employee:
    VALID_STATUSES = {"Active", "On Leave", "Terminated"}

    def __init__(self, employee_id: int, client_id: int, first_name: str, 
                 last_name: str, email: str, phone: str, hire_date: str, 
                 status: str = "Active", bank_account = None, sin: Optional[str] = None):
        self.employee_id = int(employee_id)
        self.client_id = int(client_id)
        self.first_name = str(first_name).strip()
        self.last_name = str(last_name).strip()
        if not self.first_name or not self.last_name:
            raise ValueError("Employee first_name and last_name cannot be blank.")

        self.email = str(email).strip()
        if not self.email or "@" not in self.email or "." not in self.email.split("@")[-1]:
            raise ValueError(f"Invalid employee email '{email}'. Must be a valid email address.")

        self.phone = str(phone)
        self.hire_date = str(hire_date)
        self.bank_account = bank_account

        if sin is not None and str(sin).strip() != "":
            digits = "".join(ch for ch in str(sin) if ch.isdigit())
            if not self.is_valid_sin_luhn(digits):
                raise ValueError(
                    f"Check digit validation failed (Ch. 10 SIN Mod-10 Luhn): '{sin}' is not a valid 9-digit Canadian SIN."
                )
            self._sin = digits
        else:
            self._sin = None
        
        if status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Must be one of {self.VALID_STATUSES}")
        self.status = status

    @staticmethod
    def is_valid_sin_luhn(sin: str) -> bool:
        """
        Validates a 9-digit Canadian Social Insurance Number using the Mod-10 (Luhn) check digit algorithm
        (Chapter 10 Input Validation: Check Digit).
        """
        digits = "".join(ch for ch in str(sin or "") if ch.isdigit())
        if len(digits) != 9 or digits == "000000000":
            return False
        total = 0
        for idx, ch in enumerate(digits):
            d = int(ch)
            if idx % 2 == 1:
                d *= 2
                if d > 9:
                    d -= 9
            total += d
        return total % 10 == 0

    def get_masked_sin(self) -> Optional[str]:
        """Returns masked SIN (***-***-NNN) preserving Ch. 8 Information Hiding & Law 25 privacy."""
        if not self._sin:
            return None
        return f"***-***-{self._sin[-3:]}"

    @staticmethod
    def format_full_name(first_name: str, last_name: str) -> str:
        """Utility to format full name consistently across all tiers (Chapter 5: Class Cohesion)."""
        return f"{first_name} {last_name}".strip()

    def get_full_name(self) -> str:
        """Returns the formatted full name of the employee."""
        return self.format_full_name(self.first_name, self.last_name)

    def assign_bank_account(self, bank_account) -> None:
        """Assigns direct deposit banking coordinates (navigating 0..1 multiplicity)."""
        self.bank_account = bank_account

    def has_direct_deposit(self) -> bool:
        """Evaluates whether employee has direct deposit active (0..1 BankAccount relationship)."""
        return self.bank_account is not None

    @classmethod
    def from_row(cls, row: dict) -> "Employee":
        """Factory method to construct an Employee domain object from a database row (Chapter 7: Factoring)."""
        return cls(
            employee_id=row["employee_id"],
            client_id=row["client_id"],
            first_name=row["first_name"],
            last_name=row["last_name"],
            email=row["email"],
            phone=row["phone"],
            hire_date=row["hire_date"],
            status=row.get("status", "Active")
        )

    def update_status(self, new_status: str) -> bool:
        """Updates employment status with validation."""
        if new_status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid status '{new_status}'. Must be one of {self.VALID_STATUSES}")
        self.status = new_status
        return True

    def to_dict(self) -> dict:
        return {
            "employee_id": self.employee_id,
            "client_id": self.client_id,
            "first_name": self.first_name,
            "last_name": self.last_name,
            "full_name": self.get_full_name(),
            "email": self.email,
            "phone": self.phone,
            "hire_date": self.hire_date,
            "status": self.status,
            "masked_sin": self.get_masked_sin(),
            "has_direct_deposit": self.has_direct_deposit(),
            "disbursement_method": "Direct_Deposit" if self.has_direct_deposit() else "Cheque"
        }

    def __repr__(self) -> str:
        return f"<Employee #{self.employee_id}: {self.get_full_name()} ({self.status})>"
