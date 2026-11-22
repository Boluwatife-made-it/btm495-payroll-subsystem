"""
MNP Payroll Subsystem - Domain Models Package
Exports the 9 Core UML Classes matching Milestone 3 Class Diagram
and the 5 approved use cases.
"""

from .client import Client
from .employee import Employee, EmployeeProfileUpdate
from .bank_account import BankAccount
from .job_information import JobInformation
from .timesheet import Timesheet
from .compensation_structure import CompensationStructure
from .pay_change_history import PayChangeHistory
from .statutory_remittance import StatutoryRemittance
from .payroll_run import PayrollRun, PayStub, TaxSlip
from .government_agency import GovernmentAgency
from .attendance_record import AttendanceRecord

__all__ = [
    "Client",
    "Employee",
    "EmployeeProfileUpdate",
    "BankAccount",
    "JobInformation",
    "Timesheet",
    "AttendanceRecord",
    "CompensationStructure",
    "PayChangeHistory",
    "StatutoryRemittance",
    "PayrollRun",
    "PayStub",
    "TaxSlip",
    "GovernmentAgency"
]
