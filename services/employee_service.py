"""
Employee Service (Use Case 1: Manage Employee Information)
Handles client employee onboarding, profile retrieval, and tenant-scoped lookups.
Coordinates with EmployeeRepository for Data Access Management (Chapter 7 C.5).
"""

from models.employee import Employee, EmployeeProfileUpdate
from models.bank_account import BankAccount
from models.job_information import JobInformation
from models.compensation_structure import CompensationStructure
from repositories.employee_repository import EmployeeRepository

class EmployeeService:
    @staticmethod
    def get_employees_by_client(client_id: int):
        """
        Fetches all employees for a client, enforcing tenant isolation.
        Handles Employee (1) <-> (0..1) BankAccount optionality per Milestone 3 Feedback.
        """
        rows = EmployeeRepository.get_employees_by_client(client_id)
        results = []
        for r in rows:
            emp = Employee.from_row(r)
            has_bank = bool(r.get("institution_number") and r.get("transit_number"))
            bank = BankAccount.from_row(r) if has_bank else None
            if bank:
                emp.assign_bank_account(bank)
            job = JobInformation.from_row(r)
            comp = CompensationStructure.from_row(r)
            item = emp.to_dict()
            item["job"] = job.to_dict()
            item["bank"] = bank.to_dict() if bank else None
            item["compensation"] = comp.to_dict()
            results.append(item)
        return results

    @staticmethod
    def create_employee(employee: Employee = None, bank_account: BankAccount = None,
                        job_information: JobInformation = None,
                        compensation: CompensationStructure = None, **kwargs):
        """
        Creates an employee along with their optional bank details, job profile, and compensation structure.
        Implements Chapter 7 E.1: 'Pass the object, not its attributes'.
        Supports Employee (1) <-> (0..1) BankAccount multiplicity (Milestone 3 Feedback):
        New or incomplete employee records can be created before banking coordinates are submitted.
        Pass include_bank=False to onboard an employee without an active bank account.
        """
        # 1. Hydrate Employee domain object
        if employee is None:
            client_id = int(kwargs.get("client_id", 101))
            first_name = kwargs.get("first_name", "")
            last_name = kwargs.get("last_name", "")
            email = kwargs.get("email", "")
            phone = kwargs.get("phone", "514-555-0100")
            hire_date = kwargs.get("hire_date", "2026-10-01")
            status = kwargs.get("status", "Active")
            employee = Employee(
                employee_id=0, client_id=client_id, first_name=first_name,
                last_name=last_name, email=email, phone=phone, hire_date=hire_date,
                status=status, sin=kwargs.get("sin")
            )

        # 2. Hydrate BankAccount domain object (Optional 0..1 Multiplicity)
        if kwargs.get("include_bank") is False:
            bank_account = None
        elif bank_account is None and kwargs.get("include_bank", True):
            bank_account = BankAccount(
                account_id=0, employee_id=employee.employee_id,
                institution_number=kwargs.get("institution_number", "001"),
                transit_number=kwargs.get("transit_number", "10234"),
                account_number=kwargs.get("account_number", "1234567"),
                account_type=kwargs.get("account_type", "Checking")
            )

        # 3. Hydrate JobInformation domain object with domain defaults
        if job_information is None:
            job_information = JobInformation(
                job_id=0, employee_id=employee.employee_id,
                job_title=kwargs.get("job_title", "Staff Associate"),
                department=kwargs.get("department", "Operations"),
                employment_type=kwargs.get("employment_type", "Full-Time"),
                hourly_rate=float(kwargs.get("hourly_rate", 25.0)),
                base_salary=float(kwargs.get("base_salary", 0.0))
            )

        # 4. Hydrate CompensationStructure domain object with domain defaults
        if compensation is None:
            compensation = CompensationStructure(
                structure_id=0, employee_id=employee.employee_id,
                pay_frequency=kwargs.get("pay_frequency", "Bi-Weekly"),
                overtime_multiplier=float(kwargs.get("overtime_multiplier", 1.50)),
                bonus_rate=float(kwargs.get("bonus_rate", 0.0)),
                commission_rate=float(kwargs.get("commission_rate", 0.0))
            )

        # Persist through Data Access Management (DAM) Layer
        emp_id = EmployeeRepository.save_employee_bundle(employee, bank_account, job_information, compensation)
        full_name = Employee.format_full_name(employee.first_name, employee.last_name)
        return {"employee_id": emp_id, "message": f"Employee {full_name} successfully created."}

    @staticmethod
    def update_employee(profile_update: EmployeeProfileUpdate = None, **kwargs):
        """
        Updates an existing employee record, bank coordinates, and job placement.
        Accepts an EmployeeProfileUpdate parameter object (or compatible kwargs adapter)
        and passes the parameter object directly to EmployeeRepository (Chapter 7 & 8).
        """
        if profile_update is None:
            emp_id_raw = kwargs.pop("employee_id", None)
            if emp_id_raw is None:
                raise ValueError("employee_id is required when updating an employee.")
            profile_update = EmployeeProfileUpdate.from_dict(int(emp_id_raw), kwargs)

        emp_id = profile_update.employee_id
        emp = EmployeeRepository.get_by_id(emp_id)
        if not emp:
            raise ValueError(f"Employee #{emp_id} not found.")

        fn = profile_update.first_name if profile_update.first_name is not None else emp["first_name"]
        ln = profile_update.last_name if profile_update.last_name is not None else emp["last_name"]
        em = profile_update.email if profile_update.email is not None else emp["email"]
        ph = profile_update.phone if profile_update.phone is not None else emp["phone"]
        st = profile_update.status if profile_update.status is not None else emp["status"]

        # Validate Employee domain invariants (non-empty names, valid email, valid status)
        validated_emp = Employee(
            employee_id=emp_id,
            client_id=emp["client_id"],
            first_name=fn,
            last_name=ln,
            email=em,
            phone=ph,
            hire_date=emp["hire_date"],
            status=st
        )
        profile_update.first_name = validated_emp.first_name
        profile_update.last_name = validated_emp.last_name
        profile_update.email = validated_emp.email
        profile_update.phone = validated_emp.phone
        profile_update.status = validated_emp.status

        # Enforce UC1 Alt Flow 6a bank detail validation via BankAccount domain invariants
        if profile_update.has_bank_fields():
            profile = EmployeeRepository.get_employee_profile(emp_id)
            existing_bank = (profile or {}).get("bank")
            if existing_bank:
                validated_bank = BankAccount(
                    account_id=existing_bank.get("account_id", 0),
                    employee_id=emp_id,
                    institution_number=profile_update.institution_number if profile_update.institution_number is not None else existing_bank.get("institution_number", ""),
                    transit_number=profile_update.transit_number if profile_update.transit_number is not None else existing_bank.get("transit_number", ""),
                    account_number=profile_update.account_number if profile_update.account_number is not None else "1234567",
                    account_type=profile_update.account_type if profile_update.account_type is not None else existing_bank.get("account_type", "Checking")
                )
            else:
                validated_bank = BankAccount(
                    account_id=0,
                    employee_id=emp_id,
                    institution_number=profile_update.institution_number or "",
                    transit_number=profile_update.transit_number or "",
                    account_number=profile_update.account_number or "",
                    account_type=profile_update.account_type or "Checking"
                )
                profile_update.account_type = validated_bank.account_type

            profile_update.institution_number = validated_bank.institution_number if profile_update.institution_number is not None else None
            profile_update.transit_number = validated_bank.transit_number if profile_update.transit_number is not None else None
            profile_update.account_number = validated_bank.account_number if profile_update.account_number is not None else None
            if existing_bank and profile_update.account_type is not None:
                profile_update.account_type = validated_bank.account_type

        if profile_update.has_job_fields():
            profile = EmployeeRepository.get_employee_profile(emp_id)
            existing_job = (profile or {}).get("job") or {}
            JobInformation(
                job_id=existing_job.get("job_id", 0),
                employee_id=emp_id,
                job_title=profile_update.job_title or existing_job.get("job_title", "Staff Associate"),
                department=profile_update.department or existing_job.get("department", "Operations"),
                employment_type=profile_update.employment_type or existing_job.get("employment_type", "Full-Time"),
                base_salary=existing_job.get("base_salary", 0.0),
                hourly_rate=existing_job.get("hourly_rate", 0.0)
            )

        EmployeeRepository.update_employee_profile(profile_update)

        full_name = validated_emp.get_full_name()
        return {
            "employee_id": emp_id,
            "full_name": full_name,
            "status": validated_emp.status,
            "message": f"Employee #{emp_id} ({full_name}) successfully updated."
        }
