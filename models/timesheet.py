"""
Timesheet Domain Model (Use Case 2: Track Time & Attendance)
Enforces work duration logging, attendance record composition, and post-approval timesheet lockout.
Aligns with Dennis, Wixom & Tegarden:
- Chapter 5 & 8: Whole-Part Composition (Timesheet ◆-> AttendanceRecord).
- Chapter 8: Preconditions, Postconditions, Class Invariants, and Derived Attributes.
"""

from datetime import date
import math

try:
    from .attendance_record import AttendanceRecord
except ImportError:
    from attendance_record import AttendanceRecord

class Timesheet:
    # Status constants to minimize convention connascence (Chapter 8, Slide 17)
    STATUS_DRAFT = "Draft"
    STATUS_SUBMITTED = "Submitted"
    STATUS_CORRECTION = "Correction_Required"
    STATUS_APPROVED = "Approved"
    STATUS_LOCKED = "Locked"
    STATUS_ARCHIVED = "Archived"

    EDITABLE_STATUSES = {STATUS_DRAFT, STATUS_CORRECTION}
    VALID_STATUSES = {
        STATUS_DRAFT,
        STATUS_SUBMITTED,
        STATUS_CORRECTION,
        STATUS_APPROVED,
        STATUS_LOCKED,
        STATUS_ARCHIVED
    }
    VALID_TRANSITIONS = {
        STATUS_DRAFT: {STATUS_SUBMITTED},
        STATUS_SUBMITTED: {STATUS_APPROVED, STATUS_CORRECTION, STATUS_LOCKED},
        STATUS_CORRECTION: {STATUS_SUBMITTED},
        STATUS_APPROVED: {STATUS_LOCKED},
        STATUS_LOCKED: {STATUS_ARCHIVED},
        STATUS_ARCHIVED: set()
    }

    def __init__(self, timesheet_id: int, employee_id: int, period_start: str,
                 period_end: str, regular_hours: float = 0.0, overtime_hours: float = 0.0,
                 vacation_days: int = 0, sick_days: int = 0, status: str = "Draft",
                 attendance_records: list = None, correction_reason: str = None):
        """
        Class Invariants (Chapter 8, Part F):
        - regular_hours >= 0.0
        - overtime_hours >= 0.0
        - vacation_days >= 0 and sick_days >= 0
        - status must be member of VALID_STATUSES
        - attendance_records: collection of AttendanceRecord parts composing this Whole
        """
        self.timesheet_id = int(timesheet_id)
        self.employee_id = int(employee_id)
        self.period_start = str(period_start)
        self.period_end = str(period_end)
        self.regular_hours = float(regular_hours)
        self.overtime_hours = float(overtime_hours)
        self.vacation_days = int(vacation_days)
        self.sick_days = int(sick_days)
        self.attendance_records = list(attendance_records or [])
        self.correction_reason = correction_reason

        if self.regular_hours < 0.0 or self.overtime_hours < 0.0:
            raise ValueError(f"Class invariant violation: Hours cannot be negative (regular={self.regular_hours}, overtime={self.overtime_hours}).")
        if self.vacation_days < 0 or self.sick_days < 0:
            raise ValueError("Class invariant violation: Vacation and sick days cannot be negative.")

        if status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Must be one of {self.VALID_STATUSES}")
        self.status = status

    @classmethod
    def from_row(cls, row: dict) -> "Timesheet":
        """Factory method to construct a Timesheet domain object from a database row (Chapter 7: Factoring)."""
        return cls(
            timesheet_id=row["timesheet_id"],
            employee_id=row["employee_id"],
            period_start=row["period_start"],
            period_end=row["period_end"],
            regular_hours=float(row.get("regular_hours", 0.0) or 0.0),
            overtime_hours=float(row.get("overtime_hours", 0.0) or 0.0),
            vacation_days=int(row.get("vacation_days", 0) or 0),
            sick_days=int(row.get("sick_days", 0) or 0),
            status=row.get("status", "Draft"),
            correction_reason=row.get("correction_reason")
        )

    def calculate_total_hours(self) -> float:
        """
        Derived Attribute Optimization (Chapter 8, Slide 23, Move 5):
        Avoids redundant storage by computing total hours on demand.
        Postcondition: Returns round(regular_hours + overtime_hours, 2).
        """
        return round(self.regular_hours + self.overtime_hours, 2)

    def max_period_hours(self) -> float:
        """Computes maximum physically possible hours in this pay period (24h * inclusive days)."""
        try:
            start = date.fromisoformat(str(self.period_start)[:10])
            end = date.fromisoformat(str(self.period_end)[:10])
            days = (end - start).days + 1
            if days < 1:
                return 360.0
            return float(days * 24)
        except Exception:
            return 360.0

    def submit(self) -> bool:
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: Timesheet.submit
        - Class: Timesheet
        - Clients: TimesheetService (UC2)
        - Associated Use Case: UC2 (Track Time & Attendance)
        - Preconditions:
            1. self.status != "Locked"
            2. self.status == "Draft"
        - Postconditions:
            1. self.status == "Submitted"
            2. Returns True
        """
        if self.status == self.STATUS_LOCKED:
            raise PermissionError("Cannot modify or submit a locked timesheet.")
        if self.STATUS_SUBMITTED not in self.VALID_TRANSITIONS.get(self.status, set()):
            raise ValueError(f"Invalid transition: Cannot submit timesheet in '{self.status}' status. Only 'Draft' timesheets can be submitted.")
        self.status = self.STATUS_SUBMITTED
        return True

    def approve(self) -> bool:
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: Timesheet.approve
        - Class: Timesheet
        - Clients: TimesheetService / PayrollService (UC2 / UC5)
        - Associated Use Case: UC2 / UC5
        - Preconditions:
            1. self.status != "Locked"
            2. self.status == "Submitted"
        - Postconditions:
            1. self.status == "Approved"
            2. Returns True
        """
        if self.status == self.STATUS_LOCKED:
            raise PermissionError("Timesheet is already locked.")
        if self.STATUS_APPROVED not in self.VALID_TRANSITIONS.get(self.status, set()):
            raise ValueError(f"Invalid transition: Cannot approve timesheet in '{self.status}' status. Only 'Submitted' timesheets can be approved.")
        self.status = self.STATUS_APPROVED
        return True

    def _require_editable(self, locked_msg: str, target_desc: str = "hours") -> None:
        """
        Shared guard enforcing Timesheet mutability rules across all write operations.
        Fixes inconsistent guard bug where add_attendance_record bypassed Editable checks.
        """
        if self.status == self.STATUS_LOCKED:
            raise PermissionError(locked_msg)
        if self.status == self.STATUS_ARCHIVED:
            raise PermissionError(f"Tampering prevented: Cannot modify {target_desc} on an archived timesheet.")
        if self.status not in self.EDITABLE_STATUSES:
            raise ValueError(
                f"Invalid state: Cannot modify {target_desc} when timesheet is in '{self.status}' status. "
                f"Only 'Draft' timesheets can be edited directly (return to 'Correction_Required' first)."
            )

    def return_for_correction(self, reason: str) -> bool:
        """
        Contract Specification (M4 State Machine Remediation - Explicit Correction Path):
        - Preconditions:
            1. self.status == "Submitted"
            2. reason is a non-empty string
        - Postconditions:
            1. self.status == "Correction_Required"
            2. self.correction_reason == str(reason).strip()
            3. Returns True
        """
        if self.STATUS_CORRECTION not in self.VALID_TRANSITIONS.get(self.status, set()):
            raise ValueError(f"Invalid transition: Cannot return timesheet in '{self.status}' status for correction. Must be 'Submitted'.")
        if not reason or not str(reason).strip():
            raise ValueError("A clear correction reason must be provided when returning a timesheet.")
        self.status = self.STATUS_CORRECTION
        self.correction_reason = str(reason).strip()
        return True

    def revalidate(self) -> bool:
        """
        Contract Specification (M4 State Machine Remediation - Explicit Revalidation Path):
        - Preconditions:
            1. self.status == "Correction_Required"
        - Postconditions:
            1. self.status == "Submitted"
            2. self.correction_reason is None
            3. Returns True
        """
        if self.status != self.STATUS_CORRECTION:
            raise ValueError(f"Invalid transition: Cannot revalidate timesheet in '{self.status}' status. Must be 'Correction_Required'.")
        self.status = self.STATUS_SUBMITTED
        self.correction_reason = None
        return True

    def lock(self) -> bool:
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: Timesheet.lock
        - Class: Timesheet
        - Clients: PayrollRun.approve (UC5)
        - Associated Use Case: UC5 (Approve Payroll)
        - Preconditions:
            1. self.status in {"Submitted", "Approved"}
        - Postconditions:
            1. self.status == "Locked"
            2. Returns True
        """
        if self.STATUS_LOCKED not in self.VALID_TRANSITIONS.get(self.status, set()):
            raise ValueError(f"Invalid transition: Cannot lock timesheet in '{self.status}' status. Only 'Submitted' or 'Approved' timesheets can be locked.")
        self.status = self.STATUS_LOCKED
        return True

    def archive(self, tax_year_finalized: bool = True) -> bool:
        """
        Contract Specification (M4 State Machine Remediation - Clarified Post-Lock Terminal State):
        - Preconditions:
            1. self.status == "Locked"
            2. tax_year_finalized is True (payroll run & year-end tax archival finalized)
        - Postconditions:
            1. self.status == "Archived"
            2. Returns True
        """
        if self.STATUS_ARCHIVED not in self.VALID_TRANSITIONS.get(self.status, set()):
            raise ValueError(f"Invalid transition: Cannot archive timesheet in '{self.status}' status. Only 'Locked' timesheets can be archived.")
        if not tax_year_finalized:
            raise ValueError("Cannot archive timesheet before year-end payroll and tax slip finalization.")
        self.status = self.STATUS_ARCHIVED
        return True

    def update_hours(self, regular_hours: float, overtime_hours: float) -> bool:
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: Timesheet.update_hours
        - Class: Timesheet
        - Clients: TimesheetService (UC2)
        - Associated Use Case: UC2 (Track Time & Attendance)
        - Preconditions:
            1. self.status in {"Draft", "Correction_Required"} (raises PermissionError if Locked/Archived, ValueError otherwise)
            2. regular_hours >= 0.0 and overtime_hours >= 0.0
        - Postconditions:
            1. self.regular_hours == round(float(regular_hours), 2)
            2. self.overtime_hours == round(float(overtime_hours), 2)
            3. Returns True
        """
        self._require_editable("Tampering prevented: Cannot modify hours on a locked timesheet.", target_desc="hours")
        
        reg = float(regular_hours)
        ot = float(overtime_hours)
        if not (math.isfinite(reg) and math.isfinite(ot)):
            raise ValueError("Precondition violation: Hours must be finite numbers.")
        if reg < 0.0 or ot < 0.0:
            raise ValueError(f"Precondition violation: Hours cannot be negative (regular={regular_hours}, overtime={overtime_hours}).")
        max_hrs = self.max_period_hours()
        if round(reg + ot, 2) > max_hrs:
            raise ValueError(
                f"Precondition violation: Total hours ({round(reg + ot, 2)}) exceeds the {int(max_hrs)} hours available in pay period {self.period_start} to {self.period_end}."
            )

        self.regular_hours = round(reg, 2)
        self.overtime_hours = round(ot, 2)
        return True

    def add_attendance_record(self, record: AttendanceRecord) -> bool:
        """
        Whole-Part Composition Operation (Chapter 5 & Chapter 8, Slide 21):
        - Timesheet is the composite Whole; AttendanceRecord is the component Part.
        - Part cannot exist without its owning Whole (assigns record.timesheet_id = self.timesheet_id).
        - Preconditions:
            1. self.status in {"Draft", "Correction_Required"} (uniform editability guard).
            2. record must be an AttendanceRecord instance.
            3. record.work_date must fall within [period_start, period_end] and not duplicate an existing date.
        - Postconditions:
            1. record added to self.attendance_records.
            2. self.regular_hours and self.overtime_hours incremented by record values (derived caching).
        """
        self._require_editable("Tampering prevented: Cannot add attendance records to a locked timesheet.", target_desc="attendance records")
        if not isinstance(record, AttendanceRecord):
            raise TypeError("record must be an AttendanceRecord instance.")

        work_dt = AttendanceRecord.parse_work_date(record.work_date)
        start_dt = date.fromisoformat(str(self.period_start)[:10])
        end_dt = date.fromisoformat(str(self.period_end)[:10])
        if not (start_dt <= work_dt <= end_dt):
            raise ValueError(
                f"Invalid work_date '{record.work_date}': must fall within pay period {self.period_start} to {self.period_end}."
            )
        if any(r.work_date == record.work_date for r in self.attendance_records):
            raise ValueError(
                f"Duplicate attendance record: A shift on '{record.work_date}' is already recorded on Timesheet #{self.timesheet_id}."
            )

        new_total = round(self.regular_hours + self.overtime_hours + record.regular_hours + record.overtime_hours, 2)
        max_hrs = self.max_period_hours()
        if new_total > max_hrs:
            raise ValueError(
                f"Total timesheet hours ({new_total}) would exceed the {int(max_hrs)} hours available in pay period {self.period_start} to {self.period_end}."
            )

        record.timesheet_id = self.timesheet_id
        self.attendance_records.append(record)
        self.regular_hours = round(self.regular_hours + record.regular_hours, 2)
        self.overtime_hours = round(self.overtime_hours + record.overtime_hours, 2)
        return True

    def to_dict(self) -> dict:
        return {
            "timesheet_id": self.timesheet_id,
            "employee_id": self.employee_id,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "regular_hours": self.regular_hours,
            "overtime_hours": self.overtime_hours,
            "total_hours": self.calculate_total_hours(),
            "vacation_days": self.vacation_days,
            "sick_days": self.sick_days,
            "status": self.status,
            "correction_reason": self.correction_reason,
            "is_locked": self.status == self.STATUS_LOCKED,
            "is_archived": self.status == self.STATUS_ARCHIVED,
            "is_editable": self.status in self.EDITABLE_STATUSES,
            "attendance_records": [r.to_dict() for r in self.attendance_records]
        }

    def __repr__(self) -> str:
        return f"<Timesheet #{self.timesheet_id} for Emp #{self.employee_id}: {self.calculate_total_hours()}h ({self.status})>"
