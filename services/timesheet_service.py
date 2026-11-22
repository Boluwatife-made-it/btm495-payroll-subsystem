"""
Timesheet Service (Use Case 2: Track Time & Attendance)
Manages hours logging, submission, and post-approval lockout enforcement.
Coordinates with TimesheetRepository for Data Access Management (Chapter 7 C.5).
"""

from database.db import db
from models.timesheet import Timesheet
from models.attendance_record import AttendanceRecord
from models.employee import Employee
from repositories.timesheet_repository import TimesheetRepository

class TimesheetService:
    @staticmethod
    def _load_timesheet(timesheet_id: int) -> Timesheet:
        row = TimesheetRepository.get_by_id(timesheet_id)
        if not row:
            raise ValueError(f"Timesheet #{timesheet_id} not found.")
        record_rows = TimesheetRepository.get_attendance_records(timesheet_id)
        ts = Timesheet.from_row(row)
        ts.attendance_records = [AttendanceRecord.from_row(rec) for rec in record_rows]
        return ts

    @staticmethod
    def get_timesheets_for_client(client_id: int, period_start: str = None, period_end: str = None):
        """Fetches all timesheets for a client's employees for a pay period."""
        rows = TimesheetRepository.get_timesheets_for_client(client_id, period_start, period_end)
        results = []
        for r in rows:
            ts = Timesheet.from_row(r)
            ts.attendance_records = [
                AttendanceRecord.from_row(rec)
                for rec in TimesheetRepository.get_attendance_records(ts.timesheet_id)
            ]
            d = ts.to_dict()
            d["employee_name"] = Employee.format_full_name(r["first_name"], r["last_name"])
            results.append(d)
        return results

    @staticmethod
    def submit_timesheet(timesheet_id: int):
        """Submits a draft timesheet for manager review."""
        ts = TimesheetService._load_timesheet(timesheet_id)
        ts.submit()

        TimesheetRepository.update_status(timesheet_id, ts.status, correction_reason=ts.correction_reason)
        return {"timesheet_id": timesheet_id, "status": ts.status, "message": "Timesheet submitted for approval."}

    @staticmethod
    def return_for_correction(timesheet_id: int, reason: str):
        """Returns a submitted timesheet for employee/technician correction (M4 State Machine Fix)."""
        ts = TimesheetService._load_timesheet(timesheet_id)
        ts.return_for_correction(reason)

        TimesheetRepository.update_status(timesheet_id, ts.status, correction_reason=ts.correction_reason)
        return {
            "timesheet_id": timesheet_id,
            "status": ts.status,
            "correction_reason": ts.correction_reason,
            "message": f"Timesheet #{timesheet_id} returned for correction."
        }

    @staticmethod
    def revalidate_timesheet(timesheet_id: int):
        """Revalidates and resubmits a corrected timesheet back to Submitted (M4 State Machine Fix)."""
        ts = TimesheetService._load_timesheet(timesheet_id)
        ts.revalidate()

        TimesheetRepository.update_status(timesheet_id, ts.status, correction_reason=None)
        return {
            "timesheet_id": timesheet_id,
            "status": ts.status,
            "message": f"Timesheet #{timesheet_id} revalidated and resubmitted for approval."
        }

    @staticmethod
    def archive_timesheet(timesheet_id: int, tax_year_finalized: bool = True):
        """Archives a locked timesheet after year-end payroll/tax finalization (M4 Post-Lock Fix)."""
        ts = TimesheetService._load_timesheet(timesheet_id)
        ts.archive(tax_year_finalized=tax_year_finalized)

        TimesheetRepository.update_status(timesheet_id, ts.status, correction_reason=ts.correction_reason)
        return {
            "timesheet_id": timesheet_id,
            "status": ts.status,
            "message": f"Timesheet #{timesheet_id} archived after year-end finalization."
        }

    @staticmethod
    def get_attendance_records(timesheet_id: int):
        """Fetches persisted AttendanceRecord component parts for a timesheet."""
        TimesheetService._load_timesheet(timesheet_id)
        rows = TimesheetRepository.get_attendance_records(timesheet_id)
        return [AttendanceRecord.from_row(r).to_dict() for r in rows]

    @staticmethod
    def add_attendance_record(timesheet_id: int, work_date: str, regular_hours: float,
                              overtime_hours: float = 0.0, activity_notes: str = ""):
        """Adds and persists a daily shift part atomically with its owning Timesheet."""
        ts = TimesheetService._load_timesheet(timesheet_id)
        record = AttendanceRecord(
            record_id=0,
            timesheet_id=timesheet_id,
            work_date=work_date,
            regular_hours=regular_hours,
            overtime_hours=overtime_hours,
            activity_notes=activity_notes
        )
        ts.add_attendance_record(record)

        with db.transaction():
            rec_id = TimesheetRepository.add_attendance_record(record)
            record.record_id = rec_id
            TimesheetRepository.update_hours(timesheet_id, ts.regular_hours, ts.overtime_hours)

        return {
            "record_id": rec_id,
            "timesheet_id": timesheet_id,
            "status": ts.status,
            "regular_hours": ts.regular_hours,
            "overtime_hours": ts.overtime_hours,
            "record": record.to_dict()
        }

    @staticmethod
    def update_hours(timesheet_id: int, regular_hours: float, overtime_hours: float):
        """Updates work hours; strictly prevents modification outside editable states."""
        ts = TimesheetService._load_timesheet(timesheet_id)

        # Enforce domain model editability & lockout checks
        ts.update_hours(regular_hours, overtime_hours)

        TimesheetRepository.update_hours(timesheet_id, ts.regular_hours, ts.overtime_hours)
        return {
            "timesheet_id": timesheet_id,
            "status": ts.status,
            "regular_hours": ts.regular_hours,
            "overtime_hours": ts.overtime_hours
        }
