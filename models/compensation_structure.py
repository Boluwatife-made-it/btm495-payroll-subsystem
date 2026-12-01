"""
CompensationStructure Domain Model (Use Case 3: Manage Compensation & Earnings)
Defines pay frequency rules and overtime compensation formulas.
"""

import math

class CompensationStructure:
    VALID_FREQUENCIES = {"Weekly", "Bi-Weekly", "Semi-Monthly", "Monthly"}

    def __init__(self, structure_id: int, employee_id: int, pay_frequency: str = "Bi-Weekly",
                 overtime_multiplier: float = 1.50, bonus_rate: float = 0.0,
                 commission_rate: float = 0.0):
        self.structure_id = int(structure_id)
        self.employee_id = int(employee_id)

        if pay_frequency not in self.VALID_FREQUENCIES:
            raise ValueError(f"Invalid pay frequency '{pay_frequency}'. Must be one of {self.VALID_FREQUENCIES}")
        self.pay_frequency = pay_frequency

        self.overtime_multiplier = float(overtime_multiplier)
        if not math.isfinite(self.overtime_multiplier) or self.overtime_multiplier < 1.0:
            raise ValueError(f"Invalid overtime_multiplier '{overtime_multiplier}'. Must be a finite number at least 1.0.")

        self.bonus_rate = float(bonus_rate)
        if not math.isfinite(self.bonus_rate) or self.bonus_rate < 0.0:
            raise ValueError(f"Invalid bonus_rate '{bonus_rate}'. Must be finite and non-negative.")

        self.commission_rate = float(commission_rate)
        if not math.isfinite(self.commission_rate) or self.commission_rate < 0.0:
            raise ValueError(f"Invalid commission_rate '{commission_rate}'. Must be finite and non-negative.")

    @classmethod
    def from_row(cls, row: dict) -> "CompensationStructure":
        """Factory method to construct a CompensationStructure domain object from a database row (Chapter 7: Factoring)."""
        return cls(
            structure_id=int(row.get("structure_id", 0) or 0),
            employee_id=int(row["employee_id"]),
            pay_frequency=row.get("pay_frequency") or "Bi-Weekly",
            overtime_multiplier=float(row.get("overtime_multiplier", 1.50) or 1.50),
            bonus_rate=float(row.get("bonus_rate", 0.0) or 0.0),
            commission_rate=float(row.get("commission_rate", 0.0) or 0.0)
        )

    @staticmethod
    def calculate_hours_earnings(regular_hours: float, overtime_hours: float, hourly_rate: float,
                                 base_salary: float = 0.0, overtime_multiplier: float = 1.50) -> dict:
        """
        Single source of truth for regular and overtime earnings math
        (eliminates Chapter 8 Algorithm Connascence between CompensationStructure and PayStub).
        """
        reg_hrs = float(regular_hours or 0.0)
        ot_hrs = float(overtime_hours or 0.0)
        rate = float(hourly_rate or 0.0)
        base_sal = float(base_salary or 0.0)
        ot_mult = float(overtime_multiplier or 1.50)

        if reg_hrs < 0 or ot_hrs < 0 or rate < 0 or base_sal < 0:
            raise ValueError("Hours, hourly_rate, and base_salary cannot be negative.")
        if ot_mult < 1.0:
            raise ValueError("overtime_multiplier must be at least 1.0.")

        if rate > 0:
            reg_earnings = round(reg_hrs * rate, 2)
        elif base_sal > 0:
            reg_earnings = round(base_sal / 26.0, 2)
        else:
            reg_earnings = 0.0

        ot_rate = round(rate * ot_mult, 2) if rate > 0 else 0.0
        ot_earnings = round(ot_hrs * ot_rate, 2) if rate > 0 else 0.0

        return {
            "regular_earnings": reg_earnings,
            "overtime_rate": ot_rate,
            "overtime_earnings": ot_earnings,
            "hours_gross": round(reg_earnings + ot_earnings, 2)
        }

    def calculate_gross(self, regular_hours: float, overtime_hours: float, hourly_rate: float,
                        base_salary: float = 0.0) -> dict:
        """Calculates itemized regular earnings, overtime premium, and total gross pay."""
        hours_part = self.calculate_hours_earnings(
            regular_hours=regular_hours,
            overtime_hours=overtime_hours,
            hourly_rate=hourly_rate,
            base_salary=base_salary,
            overtime_multiplier=self.overtime_multiplier
        )
        total_gross = round(hours_part["hours_gross"] + self.bonus_rate + self.commission_rate, 2)

        return {
            "regular_earnings": hours_part["regular_earnings"],
            "overtime_rate": hours_part["overtime_rate"],
            "overtime_earnings": hours_part["overtime_earnings"],
            "bonus_amount": self.bonus_rate,
            "commission_amount": self.commission_rate,
            "total_gross": total_gross
        }

    def to_dict(self) -> dict:
        return {
            "structure_id": self.structure_id,
            "employee_id": self.employee_id,
            "pay_frequency": self.pay_frequency,
            "overtime_multiplier": self.overtime_multiplier,
            "bonus_rate": self.bonus_rate,
            "commission_rate": self.commission_rate
        }

    def __repr__(self) -> str:
        return f"<CompStructure #{self.structure_id} for Emp #{self.employee_id}: {self.pay_frequency} (OT: {self.overtime_multiplier}x)>"
