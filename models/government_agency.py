"""
GovernmentAgency Domain Model (Use Case 4 & Use Case 5)
Represents statutory government tax authorities (CRA Federal / Revenu Quebec Provincial).
Directly resolves Milestone 3 Professor Feedback: Missing TaxSlip-GovernmentAgency association.
Aligns with Dennis, Wixom & Tegarden (Chapter 5: Structural Modeling & Chapter 8: Class Design).
"""

class GovernmentAgency:
    CRA = "CRA"
    REVENU_QUEBEC = "Revenu_Quebec"
    VALID_AGENCIES = {CRA, REVENU_QUEBEC}

    AGENCY_NAMES = {
        CRA: "Canada Revenue Agency",
        REVENU_QUEBEC: "Revenu Quebec"
    }

    AGENCY_PROFILES = {
        CRA: {
            "agency_id": "CRA",
            "agency_name": "Canada Revenue Agency",
            "jurisdiction": "Federal",
            "statutory_slips": ["T4"],
            "statutory_remittances": ["Federal Tax", "EI"],
            "filing_frequency": "Monthly (15th)",
            "gateway_endpoint": "https://api.cra-arc.gc.ca/remittances/v1"
        },
        REVENU_QUEBEC: {
            "agency_id": "Revenu_Quebec",
            "agency_name": "Revenu Quebec",
            "jurisdiction": "Provincial",
            "statutory_slips": ["Releve_1"],
            "statutory_remittances": ["Quebec Provincial Tax", "QPP", "QPIP"],
            "filing_frequency": "Monthly (15th)",
            "gateway_endpoint": "https://api.revenuquebec.ca/clicsequr/v2"
        }
    }

    def __init__(self, agency_id: str, agency_name: str = None, jurisdiction: str = None):
        """
        Class Invariants:
        - agency_id must be in VALID_AGENCIES ('CRA' or 'Revenu_Quebec')
        """
        if agency_id not in self.VALID_AGENCIES:
            raise ValueError(f"Invalid government agency '{agency_id}'. Must be one of {self.VALID_AGENCIES}")
        self.agency_id = agency_id
        profile = self.AGENCY_PROFILES[agency_id]
        self.agency_name = agency_name or profile["agency_name"]
        self.jurisdiction = jurisdiction or profile["jurisdiction"]

    @classmethod
    def get_agency_for_slip(cls, slip_type: str) -> "GovernmentAgency":
        """
        Factory method linking TaxSlip type to its respective GovernmentAgency.
        Establishes TaxSlip (*) <-> (1) GovernmentAgency association.
        """
        if slip_type == "T4":
            return cls(cls.CRA)
        elif slip_type in {"Releve_1", "RL-1"}:
            return cls(cls.REVENU_QUEBEC)
        else:
            raise ValueError(f"Unknown slip type '{slip_type}'. Cannot associate GovernmentAgency.")

    def to_dict(self) -> dict:
        return {
            "agency_id": self.agency_id,
            "agency_name": self.agency_name,
            "jurisdiction": self.jurisdiction,
            "filing_frequency": self.AGENCY_PROFILES[self.agency_id]["filing_frequency"]
        }

    def __repr__(self) -> str:
        return f"<GovernmentAgency {self.agency_id}: {self.agency_name} ({self.jurisdiction})>"
