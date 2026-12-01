"""
AttendanceRecord Domain Model (Use Case 2: Track Time & Attendance)
Represents a daily work shift entry that composes a bi-weekly Timesheet.
Directly resolves Milestone 3 Professor Feedback: Whole-Part Composition for Timesheet-AttendanceRecord.
Aligns with Dennis, Wixom & Tegarden (Chapter 5: Composition & Chapter 8: Whole-Part Pattern).
"""

from datetime import date
import math

class AttendanceRecord:
    @staticmethod
    def parse_work_date(work_date: str) -> date:
        raw = str(work_date or "").strip()
        if len(raw) != 10:
            raise ValueError(f"Invalid work_date '{work_date}'. Expected YYYY-MM-DD.")
        try:
            return date.fromisoformat(raw)
        except ValueError:
            raise ValueError(f"Invalid work_date '{work_date}'. Expected a valid YYYY-MM-DD calendar date.")

    def __init__(self, record_id: int, timesheet_id: int, work_date: str,
                 regular_hours: float = 0.0, overtime_hours: float = 0.0,
                 activity_notes: str = ""):
        """
        Class Invariants:
        - work_date is a valid YYYY-MM-DD calendar date
        - regular_hours >= 0.0 and overtime_hours >= 0.0 (finite)
        - regular_hours + overtime_hours <= 24.0 (single shift cannot exceed 24 hours)
        - timesheet_id must be valid (Part cannot exist without owning Whole)
        """
        self.record_id = int(record_id)
        self.timesheet_id = int(timesheet_id)
        parsed_date = self.parse_work_date(work_date)
        self.work_date = parsed_date.isoformat()

        reg = float(regular_hours)
        ot = float(overtime_hours)
        if not (math.isfinite(reg) and math.isfinite(ot)):
            raise ValueError("Class invariant violation: Attendance hours must be finite numbers.")
        self.regular_hours = round(reg, 2)
        self.overtime_hours = round(ot, 2)
        self.activity_notes = str(activity_notes or "")

        if self.regular_hours < 0.0 or self.overtime_hours < 0.0:
            raise ValueError("Class invariant violation: Attendance hours cannot be negative.")
        if round(self.regular_hours + self.overtime_hours, 2) > 24.0:
            raise ValueError(
                f"Class invariant violation: Daily shift total ({self.calculate_duration()}h) cannot exceed 24 hours."
            )

    @classmethod
    def from_row(cls, row: dict) -> "AttendanceRecord":
        """Factory method to construct an AttendanceRecord from a database row."""
        return cls(
            record_id=int(row.get("record_id", 0) or 0),
            timesheet_id=int(row["timesheet_id"]),
            work_date=str(row["work_date"]),
            regular_hours=float(row.get("regular_hours", 0.0) or 0.0),
            overtime_hours=float(row.get("overtime_hours", 0.0) or 0.0),
            activity_notes=str(row.get("activity_notes", ""))
        )

    def calculate_duration(self) -> float:
        """Returns total duration logged for this attendance record."""
        return round(self.regular_hours + self.overtime_hours, 2)

    def to_dict(self) -> dict:
        return {
            "record_id": self.record_id,
            "timesheet_id": self.timesheet_id,
            "work_date": self.work_date,
            "regular_hours": self.regular_hours,
            "overtime_hours": self.overtime_hours,
            "total_hours": self.calculate_duration(),
            "activity_notes": self.activity_notes
        }

    def __repr__(self) -> str:
        return f"<AttendanceRecord #{self.record_id} for Timesheet #{self.timesheet_id} on {self.work_date}: {self.calculate_duration()}h>"
