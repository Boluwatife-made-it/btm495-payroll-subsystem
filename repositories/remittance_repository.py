"""
Remittance Repository (Data Access Management / DAM Layer)
Encapsulates SQL queries and persistence for Statutory Remittances (Chapter 7 C.5).
"""

from database.db import db
from models.statutory_remittance import StatutoryRemittance

class RemittanceRepository:
    @staticmethod
    def get_by_run_id(run_id: int):
        """Fetches remittance record for a specific payroll run."""
        sql = "SELECT * FROM statutory_remittances WHERE run_id = ?"
        return db.query_one(sql, (run_id,))

    @staticmethod
    def get_latest_by_client(client_id: int):
        """Fetches the most recent statutory remittance scoped to a specific tenant client."""
        sql = """
            SELECT s.*
            FROM statutory_remittances s
            JOIN payroll_runs r ON s.run_id = r.run_id
            WHERE r.client_id = ?
            ORDER BY s.remittance_id DESC
            LIMIT 1
        """
        return db.query_one(sql, (client_id,))

    @staticmethod
    def get_by_id(remittance_id: int):
        """Fetches remittance record by primary key."""
        sql = "SELECT * FROM statutory_remittances WHERE remittance_id = ?"
        return db.query_one(sql, (remittance_id,))

    @staticmethod
    def save_initial(remittance: StatutoryRemittance) -> int:
        """Inserts an initial calculated statutory remittance record."""
        return db.execute(
            """INSERT INTO statutory_remittances (run_id, remittance_period, cra_federal_tax,
                                                 cra_ei_deduction, cra_total_remitted,
                                                 rq_provincial_tax, rq_qpp_deduction,
                                                 rq_qpip_deduction, rq_total_remitted, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Calculated')""",
            (remittance.run_id, remittance.remittance_period, remittance.cra_federal_tax,
             remittance.cra_ei_deduction, remittance.cra_total_remitted,
             remittance.rq_provincial_tax, remittance.rq_qpp_deduction,
             remittance.rq_qpip_deduction, remittance.rq_total_remitted)
        )

    @staticmethod
    def update_calculated_amounts(remittance: StatutoryRemittance):
        """Updates recalculated statutory remittance split amounts when a rejected run is recalculated."""
        db.execute(
            """UPDATE statutory_remittances
               SET cra_federal_tax = ?, cra_ei_deduction = ?, cra_total_remitted = ?,
                   rq_provincial_tax = ?, rq_qpp_deduction = ?, rq_qpip_deduction = ?,
                   rq_total_remitted = ?, status = ?
               WHERE remittance_id = ?""",
            (remittance.cra_federal_tax, remittance.cra_ei_deduction, remittance.cra_total_remitted,
             remittance.rq_provincial_tax, remittance.rq_qpp_deduction, remittance.rq_qpip_deduction,
             remittance.rq_total_remitted, remittance.status, remittance.remittance_id)
        )

    @staticmethod
    def update_transmission(remittance_id: int, status: str, cra_confirmation: str = None, rq_confirmation: str = None):
        """Updates transmission status and government gateway confirmation tokens."""
        db.execute(
            """UPDATE statutory_remittances
               SET status = ?, cra_confirmation_number = ?, rq_confirmation_number = ?
               WHERE remittance_id = ?""",
            (status, cra_confirmation, rq_confirmation, remittance_id)
        )
