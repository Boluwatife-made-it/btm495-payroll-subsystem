"""
Employee Domain Model (Use Case 1: Manage Employee Information)
Master record for individual client personnel.
Aligns with Dennis, Wixom & Tegarden (Chapter 5: Structural Modeling):
- Multiplicity: Employee (1) <-> (0..1) BankAccount (Optional Direct Deposit).
- New or incomplete employee records can be created before banking details are assigned.
"""

class Employee:
    VALID_STATUSES = {"Active", "On Leave", "Terminated"}

    def __init__(self, employee_id: int, client_id: int, first_name: str, 
                 last_name: str, email: str, phone: str, hire_date: str, 
                 status: str = "Active", bank_account = None):
        self.employee_id = int(employee_id)
        self.client_id = int(client_id)
        self.first_name = str(first_name)
        self.last_name = str(last_name)
        self.email = str(email)
        self.phone = str(phone)
        self.hire_date = str(hire_date)
        self.bank_account = bank_account
        
        if status not in self.VALID_STATUSES:
            raise ValueError(f"Invalid status '{status}'. Must be one of {self.VALID_STATUSES}")
        self.status = status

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
            "has_direct_deposit": self.has_direct_deposit(),
            "disbursement_method": "Direct_Deposit" if self.has_direct_deposit() else "Cheque"
        }

    def __repr__(self) -> str:
        return f"<Employee #{self.employee_id}: {self.get_full_name()} ({self.status})>"
