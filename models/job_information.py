"""
JobInformation Domain Model (Use Case 1: Employment Profiles & Pay Rates)
Maintains departmental placement, employment type, and wage rates.
Aligns with Chapter 8: Preconditions, Postconditions, Class Invariants, and Derived Attributes.
"""

import math

try:
    from .pay_change_history import PayChangeHistory
except ImportError:
    from pay_change_history import PayChangeHistory

class JobInformation:
    VALID_TYPES = {"Full-Time", "Part-Time", "Contract"}

    def __init__(self, job_id: int, employee_id: int, job_title: str,
                 department: str, employment_type: str, base_salary: float,
                 hourly_rate: float):
        """
        Class Invariants (Chapter 8, Part F):
        - employment_type must be in VALID_TYPES
        - base_salary >= 0.0
        - hourly_rate >= 0.0
        """
        self.job_id = int(job_id)
        self.employee_id = int(employee_id)
        self.job_title = str(job_title)
        self.department = str(department)

        if employment_type not in self.VALID_TYPES:
            raise ValueError(f"Class invariant violation: Invalid employment type '{employment_type}'. Must be one of {self.VALID_TYPES}")
        self.employment_type = employment_type

        self.base_salary = float(base_salary)
        self.hourly_rate = float(hourly_rate)

        if not (math.isfinite(self.base_salary) and math.isfinite(self.hourly_rate)):
            raise ValueError("Class invariant violation: base_salary and hourly_rate must be finite numbers.")
        if self.base_salary < 0.0 or self.hourly_rate < 0.0:
            raise ValueError("Class invariant violation: base_salary and hourly_rate cannot be negative.")

    @classmethod
    def from_row(cls, row: dict) -> "JobInformation":
        """Factory method to construct a JobInformation domain object from a database row (Chapter 7: Factoring)."""
        return cls(
            job_id=int(row.get("job_id", 0) or 0),
            employee_id=int(row["employee_id"]),
            job_title=row.get("job_title") or "Staff",
            department=row.get("department") or "General",
            employment_type=row.get("employment_type") or "Full-Time",
            base_salary=float(row.get("base_salary", 0.0) or 0.0),
            hourly_rate=float(row.get("hourly_rate", 0.0) or 0.0)
        )

    def get_effective_hourly_rate(self) -> float:
        """
        Derived Attribute Optimization (Chapter 8, Slide 23, Move 5):
        Avoids redundant storage by computing effective rate on demand:
        returns hourly rate directly, or derives from standard 2,080 annual salary hours.
        """
        if self.hourly_rate > 0:
            return round(self.hourly_rate, 2)
        if self.base_salary > 0:
            return round(self.base_salary / 2080.0, 2)
        return 0.0

    def update_hourly_rate(self, new_rate: float, reason: str, authorized_by: str, 
                           history_id: int = None) -> PayChangeHistory:
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: JobInformation.update_hourly_rate
        - Class: JobInformation
        - Clients: CompensationService (UC3)
        - Associated Use Case: UC3 (Manage Compensation & Earnings)
        - Responsibilities: Updates wage rate and produces an immutable audit record for SOX compliance.
        - Preconditions:
            1. new_rate must be strictly positive (float > 0.0).
            2. reason must be a non-empty string documenting business justification.
            3. authorized_by must be a non-empty string identifying the authorizing officer.
        - Postconditions:
            1. self.hourly_rate == round(float(new_rate), 2)
            2. If salaried (base_salary > 0), base_salary is updated proportionally.
            3. Returns a newly created PayChangeHistory audit entity (Law of Demeter Rule 4).
        - Class Invariants:
            1. self.hourly_rate > 0.0
            2. self.base_salary >= 0.0
        """
        # Precondition Enforcement (Chapter 8, Part F)
        rate_val = float(new_rate)
        if not math.isfinite(rate_val) or rate_val <= 0.0:
            raise ValueError(f"Precondition violation: New wage rate must be a finite number strictly greater than 0, got {new_rate}.")
        if not reason or not str(reason).strip():
            raise ValueError("Precondition violation: A valid business justification reason is required for wage adjustments.")
        if not authorized_by or not str(authorized_by).strip():
            raise ValueError("Precondition violation: Authorized officer identity is required.")

        previous = self.hourly_rate
        self.hourly_rate = round(rate_val, 2)
        
        # If salaried, update annualized base salary proportionally
        if self.base_salary > 0:
            self.base_salary = round(self.hourly_rate * 2080.0, 2)

        audit_entry = PayChangeHistory(
            history_id=history_id or 0,
            employee_id=self.employee_id,
            previous_rate=previous,
            new_rate=self.hourly_rate,
            change_reason=str(reason).strip(),
            authorized_by=str(authorized_by).strip()
        )
        return audit_entry

    def to_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "employee_id": self.employee_id,
            "job_title": self.job_title,
            "department": self.department,
            "employment_type": self.employment_type,
            "base_salary": self.base_salary,
            "hourly_rate": self.hourly_rate,
            "effective_hourly_rate": self.get_effective_hourly_rate()
        }

    def __repr__(self) -> str:
        return f"<JobInfo #{self.job_id} for Emp #{self.employee_id}: {self.job_title} ({self.hourly_rate} CAD/hr)>"
