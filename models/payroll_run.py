"""
PayrollRun Domain Model (Use Case 5: Approve Payroll & Generate Tax Slips)
Includes PayStub and TaxSlip supporting artifact entities.
Implements Alternative Flow 3a (Client Manager Rejection & Technician Alert Banner).
Aligns with Chapter 8: Preconditions, Postconditions, Class Invariants, and Derived Attributes.
"""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

try:
    from .government_agency import GovernmentAgency
    from .compensation_structure import CompensationStructure
except ImportError:
    from government_agency import GovernmentAgency
    from compensation_structure import CompensationStructure

class PayStub:
    """Itemized earnings and deductions slip for an individual employee."""
    # Named statutory deduction rates to eliminate Convention Connascence (Chapter 8)
    FED_TAX_RATE = 0.15
    EI_RATE = 0.0166
    QC_TAX_RATE = 0.15
    QPP_RATE = 0.0545
    QPIP_RATE = 0.0049

    @staticmethod
    def _round_cad(amount: float, rate: float) -> float:
        """Exact half-up Canadian dollar cent rounding matching accounting standards."""
        result = Decimal(str(amount)) * Decimal(str(rate))
        return float(result.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    def __init__(self, stub_id: int, run_id: int, employee_id: int,
                 pay_period_start: str, pay_period_end: str, regular_earnings: float,
                 overtime_earnings: float, gross_pay: float, fed_tax_deduction: float,
                 ei_deduction: float, qc_tax_deduction: float, qpp_deduction: float,
                 qpip_deduction: float, total_deductions: float, net_pay: float,
                 generated_at: str = None):
        """
        Class Invariants (Chapter 8, Part F):
        - gross_pay >= 0.0
        - total_deductions >= 0.0
        - net_pay == round(gross_pay - total_deductions, 2)
        """
        self.stub_id = int(stub_id)
        self.run_id = int(run_id)
        self.employee_id = int(employee_id)
        self.pay_period_start = str(pay_period_start)
        self.pay_period_end = str(pay_period_end)
        self.regular_earnings = round(float(regular_earnings), 2)
        self.overtime_earnings = round(float(overtime_earnings), 2)
        self.gross_pay = round(float(gross_pay), 2)
        self.fed_tax_deduction = round(float(fed_tax_deduction), 2)
        self.ei_deduction = round(float(ei_deduction), 2)
        self.qc_tax_deduction = round(float(qc_tax_deduction), 2)
        self.qpp_deduction = round(float(qpp_deduction), 2)
        self.qpip_deduction = round(float(qpip_deduction), 2)
        self.total_deductions = round(float(total_deductions), 2)
        self.net_pay = round(float(net_pay), 2)

        if self.gross_pay < 0.0:
            raise ValueError(f"Class invariant violation: gross_pay cannot be negative ({self.gross_pay}).")
        if self.total_deductions < 0.0:
            raise ValueError(f"Class invariant violation: total_deductions cannot be negative ({self.total_deductions}).")
        expected_net = round(self.gross_pay - self.total_deductions, 2)
        if abs(self.net_pay - expected_net) > 0.01:
            raise ValueError(
                f"Class invariant violation: net_pay ({self.net_pay}) must equal "
                f"gross_pay - total_deductions ({expected_net})."
            )

        self.generated_at = generated_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @classmethod
    def calculate(cls, employee_id: int, regular_hours: float, overtime_hours: float,
                  hourly_rate: float, base_salary: float, overtime_multiplier: float,
                  period_start: str, period_end: str, stub_id: int = 0, run_id: int = 0) -> "PayStub":
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: PayStub.calculate
        - Class: PayStub
        - Clients: PayrollService (UC5)
        - Associated Use Case: UC5 (Approve Payroll)
        - Responsibilities: Calculates earnings and statutory deductions (Knowing and Doing Together).
        - Preconditions:
            1. regular_hours >= 0.0 and overtime_hours >= 0.0
            2. hourly_rate >= 0.0 and base_salary >= 0.0
            3. overtime_multiplier >= 1.0
        - Postconditions:
            1. gross_pay == round(regular_earnings + overtime_earnings, 2)
            2. total_deductions == round(fed_tax + ei + qc_tax + qpp + qpip, 2)
            3. net_pay == round(gross_pay - total_deductions, 2)
            4. Returns newly constructed PayStub domain object.
        """
        reg_hrs = float(regular_hours)
        ot_hrs = float(overtime_hours)
        rate = float(hourly_rate)
        base_sal = float(base_salary or 0.0)
        ot_mult = float(overtime_multiplier or 1.5)

        if reg_hrs < 0.0 or ot_hrs < 0.0:
            raise ValueError(f"Precondition violation: Hours cannot be negative (reg={reg_hrs}, ot={ot_hrs}).")
        if rate < 0.0 or base_sal < 0.0:
            raise ValueError("Precondition violation: Rate and salary cannot be negative.")
        if ot_mult < 1.0:
            raise ValueError(f"Precondition violation: overtime_multiplier must be >= 1.0 (got {ot_mult}).")

        earnings = CompensationStructure.calculate_hours_earnings(
            regular_hours=reg_hrs,
            overtime_hours=ot_hrs,
            hourly_rate=rate,
            base_salary=base_sal,
            overtime_multiplier=ot_mult
        )
        reg_earn = earnings["regular_earnings"]
        ot_earn = earnings["overtime_earnings"]
        gross = earnings["hours_gross"]

        # Standard Canadian & Quebec Statutory Deductions using explicit class rate constants
        fed_tax = cls._round_cad(gross, cls.FED_TAX_RATE)
        ei = cls._round_cad(gross, cls.EI_RATE)
        qc_tax = cls._round_cad(gross, cls.QC_TAX_RATE)
        qpp = cls._round_cad(gross, cls.QPP_RATE)
        qpip = cls._round_cad(gross, cls.QPIP_RATE)

        tot_ded = round(fed_tax + ei + qc_tax + qpp + qpip, 2)
        net = round(gross - tot_ded, 2)

        return cls(
            stub_id=stub_id,
            run_id=run_id,
            employee_id=employee_id,
            pay_period_start=period_start,
            pay_period_end=period_end,
            regular_earnings=reg_earn,
            overtime_earnings=ot_earn,
            gross_pay=gross,
            fed_tax_deduction=fed_tax,
            ei_deduction=ei,
            qc_tax_deduction=qc_tax,
            qpp_deduction=qpp,
            qpip_deduction=qpip,
            total_deductions=tot_ded,
            net_pay=net
        )

    @classmethod
    def from_row(cls, row: dict) -> "PayStub":
        """Factory method to construct a PayStub domain object from a database row (Chapter 7: Factoring)."""
        return cls(
            stub_id=row["stub_id"],
            run_id=row["run_id"],
            employee_id=row["employee_id"],
            pay_period_start=row["pay_period_start"],
            pay_period_end=row["pay_period_end"],
            regular_earnings=float(row.get("regular_earnings", 0.0) or 0.0),
            overtime_earnings=float(row.get("overtime_earnings", 0.0) or 0.0),
            gross_pay=float(row.get("gross_pay", 0.0) or 0.0),
            fed_tax_deduction=float(row.get("fed_tax_deduction", 0.0) or 0.0),
            ei_deduction=float(row.get("ei_deduction", 0.0) or 0.0),
            qc_tax_deduction=float(row.get("qc_tax_deduction", 0.0) or 0.0),
            qpp_deduction=float(row.get("qpp_deduction", 0.0) or 0.0),
            qpip_deduction=float(row.get("qpip_deduction", 0.0) or 0.0),
            total_deductions=float(row.get("total_deductions", 0.0) or 0.0),
            net_pay=float(row.get("net_pay", 0.0) or 0.0),
            generated_at=row.get("generated_at")
        )

    def to_dict(self) -> dict:
        return {
            "stub_id": self.stub_id,
            "run_id": self.run_id,
            "employee_id": self.employee_id,
            "pay_period": f"{self.pay_period_start} to {self.pay_period_end}",
            "earnings": {
                "regular": self.regular_earnings,
                "overtime": self.overtime_earnings,
                "gross": self.gross_pay
            },
            "deductions": {
                "federal_tax": self.fed_tax_deduction,
                "ei": self.ei_deduction,
                "quebec_tax": self.qc_tax_deduction,
                "qpp": self.qpp_deduction,
                "qpip": self.qpip_deduction,
                "total": self.total_deductions
            },
            "net_pay": self.net_pay,
            "generated_at": self.generated_at
        }


class TaxSlip:
    """
    Year-end tax slip compilation (T4 Federal / Releve 1 Quebec).
    Directly associates with statutory GovernmentAgency (CRA or Revenu Quebec)
    per Milestone 3 Professor Feedback.
    """
    VALID_SLIP_TYPES = {"T4", "Releve_1", "RL-1"}

    def __init__(self, slip_id: int, employee_id: int, tax_year: int,
                 slip_type: str, box_employment_income: float,
                 box_income_tax_deducted: float, box_cpp_qpp_contributions: float,
                 box_ei_premiums: float, box_qpip_premiums: float = 0.0,
                 generated_at: str = None, government_agency: str = None):
        self.slip_id = int(slip_id)
        self.employee_id = int(employee_id)
        self.tax_year = int(tax_year)

        if slip_type not in self.VALID_SLIP_TYPES:
            raise ValueError(f"Invalid slip type '{slip_type}'. Must be one of {self.VALID_SLIP_TYPES}")
        self.slip_type = slip_type

        # TaxSlip (*) <-> (1) GovernmentAgency Association
        self.government_agency = str(government_agency) if government_agency else ("CRA" if slip_type == "T4" else "Revenu_Quebec")

        self.box_employment_income = round(float(box_employment_income), 2)
        self.box_income_tax_deducted = round(float(box_income_tax_deducted), 2)
        self.box_cpp_qpp_contributions = round(float(box_cpp_qpp_contributions), 2)
        self.box_ei_premiums = round(float(box_ei_premiums), 2)
        self.box_qpip_premiums = round(float(box_qpip_premiums), 2)
        self.generated_at = generated_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @classmethod
    def from_row(cls, row: dict) -> "TaxSlip":
        """Factory method to construct a TaxSlip domain object from a database row (Chapter 7: Factoring)."""
        slip_t = row["slip_type"]
        agency = row.get("government_agency") or ("CRA" if slip_t == "T4" else "Revenu_Quebec")
        return cls(
            slip_id=row["slip_id"],
            employee_id=row["employee_id"],
            tax_year=row["tax_year"],
            slip_type=slip_t,
            box_employment_income=float(row.get("box_employment_income", 0.0) or 0.0),
            box_income_tax_deducted=float(row.get("box_income_tax_deducted", 0.0) or 0.0),
            box_cpp_qpp_contributions=float(row.get("box_cpp_qpp_contributions", 0.0) or 0.0),
            box_ei_premiums=float(row.get("box_ei_premiums", 0.0) or 0.0),
            box_qpip_premiums=float(row.get("box_qpip_premiums", 0.0) or 0.0),
            generated_at=row.get("generated_at"),
            government_agency=agency
        )

    def get_governing_agency(self) -> GovernmentAgency:
        """Navigates the TaxSlip (*) -> (1) GovernmentAgency association."""
        return GovernmentAgency.get_agency_for_slip(self.slip_type)

    def to_dict(self) -> dict:
        return {
            "slip_id": self.slip_id,
            "employee_id": self.employee_id,
            "tax_year": self.tax_year,
            "slip_type": self.slip_type,
            "government_agency": self.government_agency,
            "agency_name": GovernmentAgency.AGENCY_NAMES.get(self.government_agency, self.government_agency),
            "box_employment_income": self.box_employment_income,
            "box_income_tax_deducted": self.box_income_tax_deducted,
            "box_cpp_qpp_contributions": self.box_cpp_qpp_contributions,
            "box_ei_premiums": self.box_ei_premiums,
            "box_qpip_premiums": self.box_qpip_premiums,
            "generated_at": self.generated_at
        }


class PayrollRun:
    """
    Central orchestrator for gross-to-net calculation and approval workflow.
    Aligns with Chapter 8:
    - Minimizing Convention Connascence via explicit class status constants.
    - Derived/Cached Attribute Optimization: maintains running totals (total_gross, total_deductions, total_net).
    - Formal Method Contracts with Preconditions, Postconditions, and Class Invariants.
    """
    STATUS_DRAFT = "Draft"
    STATUS_PENDING = "Pending_Approval"
    STATUS_RECALCULATED = "Recalculated"
    STATUS_APPROVED = "Approved"
    STATUS_REJECTED = "Rejected"

    VALID_STATUSES = {
        STATUS_DRAFT,
        STATUS_PENDING,
        STATUS_RECALCULATED,
        STATUS_APPROVED,
        STATUS_REJECTED
    }
    VALID_TRANSITIONS = {
        STATUS_DRAFT: {STATUS_PENDING},
        STATUS_PENDING: {STATUS_APPROVED, STATUS_REJECTED},
        STATUS_REJECTED: {STATUS_RECALCULATED},
        STATUS_RECALCULATED: {STATUS_PENDING},
        STATUS_APPROVED: set()
    }

    def __init__(self, run_id: int, client_id: int, period_start: str,
                 period_end: str, run_date: str = None, total_gross: float = 0.0,
                 total_deductions: float = 0.0, total_net: float = 0.0,
                 approval_status: str = "Draft", approved_at: str = None,
                 rejection_reason: str = None, pay_stubs: list = None):
        """
        Class Invariants (Chapter 8, Part F):
        - total_gross >= 0.0
        - total_deductions >= 0.0
        - total_net >= 0.0
        - approval_status in VALID_STATUSES
        - pay_stubs: collection of PayStub parts composing this Whole (Whole-Part Pattern)
        """
        self.run_id = int(run_id)
        self.client_id = int(client_id)
        self.period_start = str(period_start)
        self.period_end = str(period_end)
        self.run_date = run_date or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.total_gross = round(float(total_gross), 2)
        self.total_deductions = round(float(total_deductions), 2)
        self.total_net = round(float(total_net), 2)
        self.pay_stubs = list(pay_stubs or [])

        if self.total_gross < 0.0 or self.total_deductions < 0.0 or self.total_net < 0.0:
            raise ValueError("Class invariant violation: PayrollRun totals cannot be negative.")
        if approval_status not in self.VALID_STATUSES:
            raise ValueError(f"Class invariant violation: Invalid approval status '{approval_status}'. Must be one of {self.VALID_STATUSES}")
        self.approval_status = approval_status
        self.approved_at = approved_at
        self.rejection_reason = rejection_reason

    @classmethod
    def from_row(cls, row: dict) -> "PayrollRun":
        """Factory method to construct a PayrollRun domain object from a database row (Chapter 7: Factoring)."""
        return cls(
            run_id=row["run_id"],
            client_id=row["client_id"],
            period_start=row["period_start"],
            period_end=row["period_end"],
            run_date=row.get("run_date"),
            total_gross=float(row.get("total_gross", 0.0) or 0.0),
            total_deductions=float(row.get("total_deductions", 0.0) or 0.0),
            total_net=float(row.get("total_net", 0.0) or 0.0),
            approval_status=row.get("approval_status", "Draft"),
            approved_at=row.get("approved_at"),
            rejection_reason=row.get("rejection_reason")
        )

    def add_stub(self, stub: PayStub):
        """
        Whole-Part Composition Operation (Chapter 5 & Chapter 8, Slide 21):
        - PayrollRun is the composite Whole; PayStub is the component Part.
        - Part cannot exist without its owning Whole (assigns stub.run_id = self.run_id).
        - Accumulates itemized pay stub into running totals (Derived Attribute Optimization).
        """
        stub.run_id = self.run_id
        self.pay_stubs.append(stub)
        self.total_gross = round(self.total_gross + stub.gross_pay, 2)
        self.total_deductions = round(self.total_deductions + stub.total_deductions, 2)
        self.total_net = round(self.total_net + stub.net_pay, 2)

    def clear_stubs(self):
        """Resets composite pay stubs and derived summary totals."""
        self.pay_stubs.clear()
        self.total_gross = 0.0
        self.total_deductions = 0.0
        self.total_net = 0.0

    def submit_for_approval(self) -> bool:
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: PayrollRun.submit_for_approval
        - Class: PayrollRun
        - Clients: PayrollService (UC5)
        - Associated Use Case: UC5 (Approve Payroll)
        - Preconditions:
            1. self.approval_status == "Draft" (initial submission only)
        - Postconditions:
            1. self.approval_status == "Pending_Approval"
            2. self.rejection_reason is None
            3. Returns True
        """
        if self.approval_status != self.STATUS_DRAFT:
            raise ValueError(
                f"Invalid transition: Cannot submit payroll run in '{self.approval_status}' status. "
                f"Initial submission requires 'Draft'; rejected runs must be recalculated before resubmission."
            )
        self.approval_status = self.STATUS_PENDING
        self.rejection_reason = None
        return True

    def recalculate(self, recomputed_stubs: list) -> dict:
        """
        Contract Specification (M4 State Machine Remediation - Separate Recalculation Transition):
        - Preconditions:
            1. self.approval_status == "Rejected"
            2. recomputed_stubs is non-empty and all items are PayStub instances
        - Postconditions:
            1. Existing stubs cleared; recomputed stubs attached with matching run_id
            2. Derived totals (total_gross, total_deductions, total_net) recomputed
            3. self.approval_status == "Recalculated"
        """
        if self.STATUS_RECALCULATED not in self.VALID_TRANSITIONS.get(self.approval_status, set()):
            raise ValueError(
                f"Invalid transition: Cannot recalculate payroll run in '{self.approval_status}' status. "
                f"Only 'Rejected' payroll runs can enter 'Recalculated'."
            )
        if not recomputed_stubs:
            raise ValueError("Precondition violation: Recalculation requires at least one recomputed PayStub.")
        for stub in recomputed_stubs:
            if not isinstance(stub, PayStub):
                raise TypeError("recomputed_stubs must contain PayStub instances.")

        self.clear_stubs()
        for stub in recomputed_stubs:
            self.add_stub(stub)
        self.approval_status = self.STATUS_RECALCULATED

        return {
            "run_id": self.run_id,
            "approval_status": self.approval_status,
            "stub_count": len(self.pay_stubs),
            "total_gross": self.total_gross,
            "total_deductions": self.total_deductions,
            "total_net": self.total_net
        }

    def resubmit_for_approval(self) -> bool:
        """
        Contract Specification (M4 State Machine Remediation - Explicit Resubmission Transition):
        - Preconditions:
            1. self.approval_status == "Recalculated" (blocks direct Rejected -> Pending_Approval)
        - Postconditions:
            1. self.approval_status == "Pending_Approval"
            2. self.rejection_reason is None
            3. Returns True
        """
        if self.STATUS_PENDING not in self.VALID_TRANSITIONS.get(self.approval_status, set()):
            raise ValueError(
                f"Invalid transition: Cannot resubmit payroll run in '{self.approval_status}' status. "
                f"Rejected payroll runs must be recalculated into 'Recalculated' status first."
            )
        self.approval_status = self.STATUS_PENDING
        self.rejection_reason = None
        return True

    def approve(self, associated_timesheets: list = None) -> dict:
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: PayrollRun.approve
        - Class: PayrollRun
        - Clients: PayrollService (UC5)
        - Associated Use Case: UC5 (Approve Payroll)
        - Responsibilities: Approves pay run, locks all associated timesheets, enables tax remittance.
        - Preconditions:
            1. self.approval_status == "Pending_Approval"
        - Postconditions:
            1. self.approval_status == "Approved"
            2. self.approved_at is not None
            3. self.rejection_reason is None
            4. If associated_timesheets provided, each timesheet.status == "Locked"
            5. Returns dictionary with status, timestamp, and timesheets_locked count.
        """
        if self.approval_status != self.STATUS_PENDING:
            raise ValueError(f"Invalid transition: Cannot approve payroll run in '{self.approval_status}' status. Must be 'Pending_Approval'.")
        self.approval_status = self.STATUS_APPROVED
        self.approved_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.rejection_reason = None

        locked_count = 0
        if associated_timesheets:
            for ts in associated_timesheets:
                if ts.status != "Locked":
                    ts.lock()
                    locked_count += 1

        return {
            "status": "Approved",
            "approved_at": self.approved_at,
            "timesheets_locked": locked_count
        }

    def reject(self, reason: str, rejected_by: str = "Client Manager") -> dict:
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: PayrollRun.reject
        - Class: PayrollRun
        - Clients: PayrollService (UC5)
        - Associated Use Case: UC5 Alternative Flow 3a (Client Manager Rejection Loop)
        - Responsibilities: Records rejection justification and produces alert banner for Accounting Technician.
        - Preconditions:
            1. self.approval_status == "Pending_Approval"
            2. reason must be a non-empty string.
        - Postconditions:
            1. self.approval_status == "Rejected"
            2. self.rejection_reason == str(reason).strip()
            3. Returns alert payload dictionary destined for technician alert banner.
        """
        if self.approval_status != self.STATUS_PENDING:
            raise ValueError(f"Invalid transition: Cannot reject payroll run in '{self.approval_status}' status. Must be 'Pending_Approval'.")
        if not reason or not str(reason).strip():
            raise ValueError("A clear rejection reason must be entered by the Client Manager.")
        
        self.approval_status = self.STATUS_REJECTED
        self.rejection_reason = str(reason).strip()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        alert_payload = {
            "alert_type": "PAYROLL_REJECTION",
            "run_id": self.run_id,
            "client_id": self.client_id,
            "rejected_by": rejected_by,
            "timestamp": timestamp,
            "reason": self.rejection_reason,
            "banner_text": f"ALERT (UC5 Alt Flow 3a): {rejected_by} rejected Pay Run #{self.run_id} on {timestamp}. Reason: '{self.rejection_reason}'. Please revise hours and resubmit."
        }
        return alert_payload

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "client_id": self.client_id,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "run_date": self.run_date,
            "total_gross": self.total_gross,
            "total_deductions": self.total_deductions,
            "total_net": self.total_net,
            "approval_status": self.approval_status,
            "approved_at": self.approved_at,
            "rejection_reason": self.rejection_reason,
            "stub_count": len(self.pay_stubs),
            "pay_stubs": [s.to_dict() for s in self.pay_stubs]
        }

    def __repr__(self) -> str:
        return f"<PayrollRun #{self.run_id} for Client #{self.client_id}: Gross {self.total_gross} CAD | Net {self.total_net} CAD ({self.approval_status})>"
