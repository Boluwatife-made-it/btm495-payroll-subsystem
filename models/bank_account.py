"""
BankAccount Domain Model (Use Case 1: Direct Deposit Banking)
Encapsulates direct deposit routing validation and account number masking.
Aligns with Chapter 8: Information Hiding and Class Invariants.
"""

class BankAccount:
    VALID_TYPES = {"Checking", "Savings"}

    def __init__(self, account_id: int, employee_id: int, institution_number: str,
                 transit_number: str, account_number: str, account_type: str = "Checking"):
        """
        Class Invariants (Chapter 8, Part F):
        - institution_number must be exactly 3 digits
        - transit_number must be exactly 5 digits
        - account_type must be in VALID_TYPES
        """
        self.account_id = int(account_id)
        self.employee_id = int(employee_id)
        raw_inst = str(institution_number or "").strip()
        raw_trans = str(transit_number or "").strip()
        raw_acct = str(account_number or "").strip()

        if not raw_inst.isdigit() or len(raw_inst) > 3 or len(raw_inst) == 0:
            raise ValueError(
                f"Alt Flow 6a (Bank Detail Validation Failed): Institution number must be 3 digits, got '{institution_number}'."
            )
        if not raw_trans.isdigit() or len(raw_trans) > 5 or len(raw_trans) == 0:
            raise ValueError(
                f"Alt Flow 6a (Bank Detail Validation Failed): Transit number must be 5 digits, got '{transit_number}'."
            )
        if not raw_acct.isdigit() or len(raw_acct) < 4:
            raise ValueError(
                f"Alt Flow 6a (Bank Detail Validation Failed): Account number must be at least 4 digits, got '{account_number}'."
            )

        self.institution_number = raw_inst.zfill(3)
        self.transit_number = raw_trans.zfill(5)
        self.account_number = raw_acct

        if account_type not in self.VALID_TYPES:
            raise ValueError(f"Class invariant violation: Invalid account type '{account_type}'. Must be one of {self.VALID_TYPES}")
        self.account_type = account_type

    @classmethod
    def from_row(cls, row: dict) -> "BankAccount":
        """Factory method to construct a BankAccount domain object from a database row (Chapter 7: Factoring)."""
        return cls(
            account_id=int(row.get("account_id", 0) or 0),
            employee_id=int(row["employee_id"]),
            institution_number=row.get("institution_number") or "000",
            transit_number=row.get("transit_number") or "00000",
            account_number=row.get("account_number") or "0000",
            account_type=row.get("account_type") or "Checking"
        )

    def validate_routing(self) -> bool:
        """
        Contract Specification (Chapter 8, Part F):
        - Responsibilities: Verifies Canadian CPA standard (3-digit institution + 5-digit transit).
        - Preconditions: None.
        - Postconditions: Returns True if routing format is compliant, False otherwise.
        """
        return (len(self.institution_number) == 3 and self.institution_number.isdigit() and
                len(self.transit_number) == 5 and self.transit_number.isdigit())

    def get_masked_account(self) -> str:
        """
        Contract Specification (Chapter 8, Part F):
        - Responsibilities: Encapsulates account number masking to enforce strict information hiding.
        - Preconditions: account_number is assigned.
        - Postconditions: Returns masked string preserving only terminal 4 digits.
        """
        if len(self.account_number) <= 4:
            return "****"
        return f"****{self.account_number[-4:]}"

    def to_dict(self) -> dict:
        """
        Serializes banking summary for presentation layer.
        Information Hiding Rule (Chapter 8, Slide 4 & 16):
        Raw account number is strictly omitted to prevent confidential financial data leakage.
        """
        return {
            "account_id": self.account_id,
            "employee_id": self.employee_id,
            "institution_number": self.institution_number,
            "transit_number": self.transit_number,
            "masked_account": self.get_masked_account(),
            "account_type": self.account_type,
            "is_valid_routing": self.validate_routing()
        }

    def __repr__(self) -> str:
        return f"<BankAccount #{self.account_id} for Emp #{self.employee_id}: {self.get_masked_account()}>"
