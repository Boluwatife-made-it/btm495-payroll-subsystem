"""
Employee Repository (Data Access Management / DAM Layer)
Encapsulates SQL queries and persistence for the Employee aggregate (Chapter 7 C.5).
"""

from database.db import db
from models.employee import Employee, EmployeeProfileUpdate
from models.bank_account import BankAccount
from models.job_information import JobInformation
from models.compensation_structure import CompensationStructure

class EmployeeRepository:
    @staticmethod
    def get_employees_by_client(client_id: int):
        """Fetches raw employee profile records with joined bank, job, and comp details."""
        sql = """
            SELECT e.*, b.account_id, b.institution_number, b.transit_number, b.account_number, b.account_type,
                   j.job_id, j.job_title, j.department, j.employment_type, j.hourly_rate, j.base_salary,
                   c.structure_id, c.pay_frequency, c.overtime_multiplier, c.bonus_rate, c.commission_rate
            FROM employees e
            LEFT JOIN bank_accounts b ON e.employee_id = b.employee_id
            LEFT JOIN job_information j ON e.employee_id = j.employee_id
            LEFT JOIN compensation_structures c ON e.employee_id = c.employee_id
            WHERE e.client_id = ?
            ORDER BY e.employee_id ASC
        """
        return db.query_all(sql, (client_id,))

    @staticmethod
    def get_by_id(employee_id: int):
        """Fetches an employee record by primary key."""
        sql = "SELECT * FROM employees WHERE employee_id = ?"
        return db.query_one(sql, (employee_id,))

    @staticmethod
    def get_employee_profile(employee_id: int):
        """
        Fetches an individual employee profile aggregate, handling 0..1 optional BankAccount.
        Directly satisfies Milestone 3 Feedback on employee records lacking bank accounts.
        """
        sql = """
            SELECT e.*, b.account_id, b.institution_number, b.transit_number, b.account_number, b.account_type,
                   j.job_id, j.job_title, j.department, j.employment_type, j.hourly_rate, j.base_salary,
                   c.structure_id, c.pay_frequency, c.overtime_multiplier, c.bonus_rate, c.commission_rate
            FROM employees e
            LEFT JOIN bank_accounts b ON e.employee_id = b.employee_id
            LEFT JOIN job_information j ON e.employee_id = j.employee_id
            LEFT JOIN compensation_structures c ON e.employee_id = c.employee_id
            WHERE e.employee_id = ?
        """
        r = db.query_one(sql, (employee_id,))
        if not r:
            return None
        emp = Employee.from_row(r)
        has_bank = bool(r.get("institution_number") and r.get("transit_number"))
        bank = BankAccount.from_row(r) if has_bank else None
        if bank:
            emp.assign_bank_account(bank)
        job = JobInformation.from_row(r)
        comp = CompensationStructure.from_row(r)

        profile = emp.to_dict()
        profile["job"] = job.to_dict()
        profile["bank"] = bank.to_dict() if bank else None
        profile["compensation"] = comp.to_dict()
        return profile

    @staticmethod
    def save_employee_bundle(employee: Employee, bank: BankAccount, job: JobInformation, comp: CompensationStructure) -> int:
        """
        Persists a full employee onboarding aggregate atomically across 4 related tables
        in the data management tier (Chapter 9 Transaction Atomicity).
        """
        with db.transaction():
            # 1. Insert Employee entity (persisting only masked_sin per Ch. 8 Information Hiding & Law 25)
            emp_id = db.execute(
                """INSERT INTO employees (client_id, first_name, last_name, email, phone, hire_date, status, masked_sin)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (employee.client_id, employee.first_name, employee.last_name, employee.email,
                 employee.phone, employee.hire_date, employee.status, employee.get_masked_sin())
            )
            employee.employee_id = emp_id

            # 2. Insert BankAccount entity (Optional 0..1 Multiplicity per Milestone 3 Feedback)
            if bank is not None:
                db.execute(
                    """INSERT INTO bank_accounts (employee_id, institution_number, transit_number, account_number, account_type)
                       VALUES (?, ?, ?, ?, ?)""",
                    (emp_id, bank.institution_number, bank.transit_number, bank.account_number, bank.account_type)
                )

            # 3. Insert JobInformation entity
            db.execute(
                """INSERT INTO job_information (employee_id, job_title, department, employment_type, base_salary, hourly_rate)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (emp_id, job.job_title, job.department, job.employment_type, job.base_salary, job.hourly_rate)
            )

            # 4. Insert CompensationStructure entity
            db.execute(
                """INSERT INTO compensation_structures (employee_id, pay_frequency, overtime_multiplier, bonus_rate, commission_rate)
                   VALUES (?, ?, ?, ?, ?)""",
                (emp_id, comp.pay_frequency, comp.overtime_multiplier, comp.bonus_rate, comp.commission_rate)
            )

        return emp_id

    @staticmethod
    def update_employee_profile(profile: EmployeeProfileUpdate):
        """
        Updates employee profile attributes, banking coordinates (updating or inserting 0..1 BankAccount),
        and job placement atomically via EmployeeProfileUpdate parameter object.
        """
        with db.transaction():
            if profile.has_employee_fields():
                masked_sin_val = None
                if profile.sin is not None and profile.sin != "":
                    if not Employee.is_valid_sin_luhn(profile.sin):
                        raise ValueError(
                            f"Check digit validation failed (Ch. 10 SIN Mod-10 Luhn): '{profile.sin}' is not a valid 9-digit Canadian SIN."
                        )
                    digits = "".join(ch for ch in profile.sin if ch.isdigit())
                    masked_sin_val = f"***-***-{digits[-3:]}"
                db.execute(
                    """UPDATE employees
                       SET first_name = COALESCE(?, first_name),
                           last_name = COALESCE(?, last_name),
                           email = COALESCE(?, email),
                           phone = COALESCE(?, phone),
                           status = COALESCE(?, status),
                           masked_sin = COALESCE(?, masked_sin)
                       WHERE employee_id = ?""",
                    (profile.first_name, profile.last_name, profile.email,
                     profile.phone, profile.status, masked_sin_val, profile.employee_id)
                )

            if profile.has_bank_fields():
                existing_bank = db.query_one(
                    "SELECT * FROM bank_accounts WHERE employee_id = ?", (profile.employee_id,)
                )
                if existing_bank:
                    db.execute(
                        """UPDATE bank_accounts
                           SET institution_number = COALESCE(?, institution_number),
                               transit_number = COALESCE(?, transit_number),
                               account_number = COALESCE(?, account_number),
                               account_type = COALESCE(?, account_type)
                           WHERE employee_id = ?""",
                        (profile.institution_number, profile.transit_number,
                         profile.account_number, profile.account_type, profile.employee_id)
                    )
                else:
                    # Handle 0..1 BankAccount onboarding after initial hire (M3/Ch.9 fix)
                    new_bank = BankAccount(
                        account_id=0,
                        employee_id=profile.employee_id,
                        institution_number=profile.institution_number or "",
                        transit_number=profile.transit_number or "",
                        account_number=profile.account_number or "",
                        account_type=profile.account_type or "Checking"
                    )
                    db.execute(
                        """INSERT INTO bank_accounts (employee_id, institution_number, transit_number, account_number, account_type)
                           VALUES (?, ?, ?, ?, ?)""",
                        (profile.employee_id, new_bank.institution_number, new_bank.transit_number,
                         new_bank.account_number, new_bank.account_type)
                    )

            if profile.has_job_fields():
                existing_job = db.query_one(
                    "SELECT * FROM job_information WHERE employee_id = ?", (profile.employee_id,)
                )
                if existing_job:
                    db.execute(
                        """UPDATE job_information
                           SET job_title = COALESCE(?, job_title),
                               department = COALESCE(?, department),
                               employment_type = COALESCE(?, employment_type)
                           WHERE employee_id = ?""",
                        (profile.job_title, profile.department, profile.employment_type, profile.employee_id)
                    )
