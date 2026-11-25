"""
StatutoryRemittance Domain Model (Use Case 4: Submit Statutory Remittances)
Solves the Quebec Dual-Remittance Split (CRA Federal vs. Revenu Quebec Provincial).
Implements Alternative Flow 7a (Government Gateway Rejection / Timeout).
Aligns with Chapter 8: Preconditions, Postconditions, Class Invariants, and Derived Attributes.
"""

import random

class StatutoryRemittance:
    STATUS_CALCULATED = "Calculated"
    STATUS_SUBMITTED = "Submitted"
    STATUS_ACKNOWLEDGED = "Acknowledged"
    STATUS_FAILED_TIMEOUT = "Failed_Timeout"

    VALID_STATUSES = {STATUS_CALCULATED, STATUS_SUBMITTED, STATUS_ACKNOWLEDGED, STATUS_FAILED_TIMEOUT}

    def __init__(self, remittance_id: int, run_id: int, remittance_period: str,
                 cra_federal_tax: float = 0.0, cra_ei_deduction: float = 0.0,
                 cra_total_remitted: float = 0.0, cra_confirmation_number: str = None,
                 rq_provincial_tax: float = 0.0, rq_qpp_deduction: float = 0.0,
                 rq_qpip_deduction: float = 0.0, rq_total_remitted: float = 0.0,
                 rq_confirmation_number: str = None, status: str = "Calculated"):
        """
        Class Invariants (Chapter 8, Part F):
        - cra_total_remitted >= 0.0 and rq_total_remitted >= 0.0
        - status in VALID_STATUSES
        """
        self.remittance_id = int(remittance_id)
        self.run_id = int(run_id)
        self.remittance_period = str(remittance_period)
        self.cra_federal_tax = round(float(cra_federal_tax), 2)
        self.cra_ei_deduction = round(float(cra_ei_deduction), 2)
        self.cra_total_remitted = round(float(cra_total_remitted or (self.cra_federal_tax + self.cra_ei_deduction)), 2)
        self.cra_confirmation_number = cra_confirmation_number

        self.rq_provincial_tax = round(float(rq_provincial_tax), 2)
        self.rq_qpp_deduction = round(float(rq_qpp_deduction), 2)
        self.rq_qpip_deduction = round(float(rq_qpip_deduction), 2)
        self.rq_total_remitted = round(float(rq_total_remitted or (self.rq_provincial_tax + self.rq_qpp_deduction + self.rq_qpip_deduction)), 2)
        self.rq_confirmation_number = rq_confirmation_number

        if status not in self.VALID_STATUSES:
            raise ValueError(f"Class invariant violation: Invalid status '{status}'. Must be one of {self.VALID_STATUSES}")
        self.status = status

    @classmethod
    def from_payroll_run(cls, run_id: int, period_start: str,
                          fed_tax: float, ei: float, qc_tax: float,
                          qpp: float, qpip: float, remittance_id: int = 0) -> "StatutoryRemittance":
        """
        Contract Specification (Chapter 8, Slide 25-26):
        - Method: StatutoryRemittance.from_payroll_run
        - Class: StatutoryRemittance (Factory)
        - Clients: PayrollService (UC5 / UC4)
        - Responsibilities: Compiles draft statutory remittance from gross-to-net deduction totals.
        - Preconditions:
            1. All deduction amounts must be non-negative (>= 0.0).
            2. run_id must be non-negative.
        - Postconditions:
            1. Returns StatutoryRemittance in 'Calculated' status with dual-agency splits computed.
        """
        if any(d < 0.0 for d in [fed_tax, ei, qc_tax, qpp, qpip]):
            raise ValueError("Precondition violation: Statutory remittance deduction totals cannot be negative.")

        period_label = str(period_start)[:7]
        return cls(
            remittance_id=remittance_id,
            run_id=run_id,
            remittance_period=period_label,
            cra_federal_tax=fed_tax,
            cra_ei_deduction=ei,
            rq_provincial_tax=qc_tax,
            rq_qpp_deduction=qpp,
            rq_qpip_deduction=qpip,
            status=cls.STATUS_CALCULATED
        )

    @classmethod
    def from_row(cls, row: dict) -> "StatutoryRemittance":
        """Factory method to construct a StatutoryRemittance domain object from a database row (Chapter 7: Factoring)."""
        return cls(
            remittance_id=row["remittance_id"],
            run_id=row["run_id"],
            remittance_period=row["remittance_period"],
            cra_federal_tax=float(row.get("cra_federal_tax", 0.0) or 0.0),
            cra_ei_deduction=float(row.get("cra_ei_deduction", 0.0) or 0.0),
            cra_total_remitted=float(row.get("cra_total_remitted", 0.0) or 0.0),
            cra_confirmation_number=row.get("cra_confirmation_number"),
            rq_provincial_tax=float(row.get("rq_provincial_tax", 0.0) or 0.0),
            rq_qpp_deduction=float(row.get("rq_qpp_deduction", 0.0) or 0.0),
            rq_qpip_deduction=float(row.get("rq_qpip_deduction", 0.0) or 0.0),
            rq_total_remitted=float(row.get("rq_total_remitted", 0.0) or 0.0),
            rq_confirmation_number=row.get("rq_confirmation_number"),
            status=row.get("status", "Calculated")
        )

    def transmit(self, simulate_timeout: bool = False, gateway_client=None) -> dict:
        """
        Contract Specification (Chapter 8, Slide 25-26 & Chapter 12 Stub Support):
        - Method: StatutoryRemittance.transmit
        - Class: StatutoryRemittance
        - Clients: RemittanceService (UC4)
        - Associated Use Case: UC4 (Submit Statutory Remittances)
        - Responsibilities: Dispatches dual filing to CRA and Revenu Quebec gateways.
          Supports injected gateway_client (production client or Ch. 12 unit-test stub).
        - Preconditions:
            1. self.status in {"Calculated", "Failed_Timeout"}
        - Postconditions:
            1. On timeout: self.status == "Failed_Timeout", confirmation numbers remain None.
            2. On success: self.status == "Acknowledged", confirmation numbers assigned.
        """
        if self.status not in {self.STATUS_CALCULATED, self.STATUS_FAILED_TIMEOUT}:
            raise ValueError(
                f"Invalid transition: Cannot transmit remittance in '{self.status}' status. "
                f"Must be '{self.STATUS_CALCULATED}' or '{self.STATUS_FAILED_TIMEOUT}'."
            )
        self.status = self.STATUS_SUBMITTED

        if gateway_client is not None:
            try:
                cra_receipt = gateway_client.send_filing("CRA", self.remittance_period, self.cra_total_remitted)
                rq_receipt = gateway_client.send_filing("Revenu_Quebec", self.remittance_period, self.rq_total_remitted)
                self.cra_confirmation_number = cra_receipt["confirmation_number"]
                self.rq_confirmation_number = rq_receipt["confirmation_number"]
                self.status = self.STATUS_ACKNOWLEDGED
                return {
                    "success": True,
                    "status": self.status,
                    "cra_confirmation": self.cra_confirmation_number,
                    "rq_confirmation": self.rq_confirmation_number,
                    "total_remitted": round(self.cra_total_remitted + self.rq_total_remitted, 2),
                }
            except TimeoutError:
                self.status = self.STATUS_FAILED_TIMEOUT
                self.cra_confirmation_number = None
                self.rq_confirmation_number = None
                return {
                    "success": False,
                    "status": self.status,
                    "alert": "ALERT (UC4 Alt Flow 7a): Tax Authority Gateway timeout. Remittance flagged as Pending for Accounting Technician retry.",
                }

        if simulate_timeout:
            self.status = self.STATUS_FAILED_TIMEOUT
            self.cra_confirmation_number = None
            self.rq_confirmation_number = None
            return {
                "success": False,
                "status": self.status,
                "alert": "ALERT (UC4 Alt Flow 7a): Tax Authority Gateway timeout. Remittance flagged as Pending for Accounting Technician retry."
            }

        # Simulated successful tax authority transmission tokens
        random_suffix = random.randint(10000, 99999)
        self.cra_confirmation_number = f"CRA-CONF-2026-{random_suffix}-OK"
        self.rq_confirmation_number = f"RQ-BATCH-2026-QC-{random_suffix}"
        self.status = self.STATUS_ACKNOWLEDGED

        return {
            "success": True,
            "status": self.status,
            "cra_confirmation": self.cra_confirmation_number,
            "rq_confirmation": self.rq_confirmation_number,
            "total_remitted": round(self.cra_total_remitted + self.rq_total_remitted, 2)
        }

    def to_dict(self) -> dict:
        return {
            "remittance_id": self.remittance_id,
            "run_id": self.run_id,
            "remittance_period": self.remittance_period,
            "cra": {
                "federal_tax": self.cra_federal_tax,
                "ei_deduction": self.cra_ei_deduction,
                "total_remitted": self.cra_total_remitted,
                "confirmation_number": self.cra_confirmation_number
            },
            "revenu_quebec": {
                "provincial_tax": self.rq_provincial_tax,
                "qpp_deduction": self.rq_qpp_deduction,
                "qpip_deduction": self.rq_qpip_deduction,
                "total_remitted": self.rq_total_remitted,
                "confirmation_number": self.rq_confirmation_number
            },
            "combined_total": round(self.cra_total_remitted + self.rq_total_remitted, 2),
            "status": self.status
        }

    def __repr__(self) -> str:
        return f"<StatutoryRemittance #{self.remittance_id} for Run #{self.run_id}: CRA {self.cra_total_remitted} | RQ {self.rq_total_remitted} ({self.status})>"
