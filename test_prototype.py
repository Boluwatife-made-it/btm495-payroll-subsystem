"""
Automated Integration Verification Suite for MNP Payroll Subsystem (BTM 495)
Verifies all 5 Use Cases, 9 Domain Models, and the 4 Defensive Hedges.
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from database.db import db
from models.timesheet import Timesheet
from models.payroll_run import PayrollRun, PayStub, TaxSlip
from models.government_agency import GovernmentAgency
from models.attendance_record import AttendanceRecord
from models.employee import Employee
from models.bank_account import BankAccount
from models.job_information import JobInformation
from models.compensation_structure import CompensationStructure
from repositories.client_repository import ClientRepository
from repositories.employee_repository import EmployeeRepository
from repositories.timesheet_repository import TimesheetRepository
from repositories.payroll_repository import PayrollRepository
from repositories.compensation_repository import CompensationRepository
from repositories.remittance_repository import RemittanceRepository
from services.employee_service import EmployeeService
from services.timesheet_service import TimesheetService
from services.compensation_service import CompensationService
from services.remittance_service import RemittanceService
from services.payroll_service import PayrollService

def run_tests():
    print("==================================================================")
    print(" STARTING MNP PAYROLL SUBSYSTEM INTEGRATION VERIFICATION")
    print("==================================================================")

    # Reset and seed database for a clean test run
    db.init_database(force_reset=True)

    # ------------------------------------------------------------------
    # TEST 1: Multi-Tenant Client & Employee Isolation (Use Case 1)
    # ------------------------------------------------------------------
    print("\n[TEST 1] Verifying UC1: Tenant Isolation & Employee Retrieval...")
    apex_employees = EmployeeService.get_employees_by_client(101)
    bakery_employees = EmployeeService.get_employees_by_client(102)

    assert len(apex_employees) == 3, f"Expected 3 employees for Apex Logistics, got {len(apex_employees)}"
    assert len(bakery_employees) == 1, f"Expected 1 employee for Boulangerie, got {len(bakery_employees)}"
    assert apex_employees[0]["bank"]["masked_account"] == "****4567"
    print("  --> PASS: Tenant isolation confirmed. Apex (3 employees), Bakery (1 employee).")
    print("  --> PASS: Bank account masking active (****4567).")

    # SubFlow 3S.2: Edit Existing Employee Record
    update_res = EmployeeService.update_employee(
        employee_id=1,
        phone="514-555-9999",
        job_title="Lead Logistics Coordinator"
    )
    assert update_res["employee_id"] == 1
    updated_emp = EmployeeService.get_employees_by_client(101)[0]
    assert updated_emp["phone"] == "514-555-9999"
    assert updated_emp["job"]["job_title"] == "Lead Logistics Coordinator"
    print("  --> PASS: UC1 SubFlow 3S.2 confirmed: Employee record updated (514-555-9999, Lead Logistics Coordinator).")

    # ------------------------------------------------------------------
    # TEST 2: Timesheet Submission & Post-Approval Lockout (Use Case 2)
    # ------------------------------------------------------------------
    print("\n[TEST 2] Verifying UC2: Timesheet Submission & Post-Approval Lockout...")
    timesheets = TimesheetService.get_timesheets_for_client(101)
    assert len(timesheets) == 3, f"Expected 3 timesheets, got {len(timesheets)}"

    # Timesheet #1 is already Locked from seed run #1
    try:
        TimesheetService.update_hours(timesheet_id=1, regular_hours=95.0, overtime_hours=10.0)
        assert False, "Security failure: Tampering was allowed on a locked timesheet!"
    except PermissionError as e:
        assert "Tampering prevented" in str(e)
        print(f"  --> PASS: Post-approval tampering blocked: '{e}'")

    # Timesheet #3 is Submitted
    ts3 = [t for t in timesheets if t["timesheet_id"] == 3][0]
    assert ts3["status"] == "Submitted"
    print(f"  --> PASS: Timesheet #{ts3['timesheet_id']} active with status '{ts3['status']}'.")

    # ------------------------------------------------------------------
    # TEST 3: Compensation Modification & SOX Audit Trail (Use Case 3)
    # ------------------------------------------------------------------
    print("\n[TEST 3] Verifying UC3: Wage Modification & SOX Audit Logging...")
    # Update Jean Beliveau (employee #3) rate from 24.00 to 28.00 CAD
    audit_res = CompensationService.update_employee_wage(
        employee_id=3,
        new_rate=28.00,
        reason="Completed Heavy Equipment Operating Certification",
        authorized_by="Bolu Olayinka - Senior Accounting Technician"
    )
    assert audit_res["previous_rate"] == 24.00
    assert audit_res["new_rate"] == 28.00

    # Verify audit trail database row exists
    audit_rows = CompensationService.get_audit_trail(employee_id=3)
    assert len(audit_rows) >= 1
    assert "Heavy Equipment" in audit_rows[0]["change_reason"]
    print(f"  --> PASS: Hourly rate updated: 24.00 -> 28.00 CAD.")
    print(f"  --> PASS: SOX Audit badge verified: '{audit_rows[0]['audit_summary']}'")

    # ------------------------------------------------------------------
    # TEST 4: Quebec Dual Statutory Remittance & CRA/RQ Tokens (Use Case 4)
    # ------------------------------------------------------------------
    print("\n[TEST 4] Verifying UC4: Quebec Dual Remittance & Gateway Tokens...")
    # Test Alternative Flow 7a first (Calculated -> Failed_Timeout)
    remit_timeout = RemittanceService.transmit_remittance(remittance_id=1, simulate_timeout=True)
    assert remit_timeout["success"] is False
    assert remit_timeout["status"] == "Failed_Timeout"
    assert "Alt Flow 7a" in remit_timeout["alert"]
    print(f"  --> PASS: UC4 Alternate Flow 7a Handled: '{remit_timeout['alert']}'")

    # Retry transmission for Run #1 (Failed_Timeout -> Acknowledged)
    remit_res = RemittanceService.transmit_remittance(remittance_id=1, simulate_timeout=False)
    assert remit_res["success"] is True
    assert remit_res["status"] == "Acknowledged"
    assert "CRA-CONF-2026" in remit_res["cra_confirmation"]
    assert "RQ-BATCH-2026-QC" in remit_res["rq_confirmation"]
    print(f"  --> PASS: CRA Federal Confirmation: {remit_res['cra_confirmation']}")
    print(f"  --> PASS: Revenu Quebec Confirmation: {remit_res['rq_confirmation']}")

    # ------------------------------------------------------------------
    # TEST 5: Payroll Approval Workflow & Rejection Alert Banner (Use Case 5)
    # ------------------------------------------------------------------
    print("\n[TEST 5] Verifying UC5: Approval Workflow & UC5 Rejection Feedback Loop...")
    # Test Manager Rejection (UC5 Alternative Flow 3a - Feedback Loop)
    reject_res = PayrollService.process_approval(
        run_id=1,
        approve=False,
        reason="Discrepancy: Jean Beliveau unpaid leave counted as regular hours.",
        rejected_by="Sarah Jenkins (Client Manager)"
    )
    assert reject_res["status"] == "Rejected"
    alert = reject_res["alert"]
    assert "Alt Flow 3a" in alert["banner_text"]
    assert "Sarah Jenkins" in alert["banner_text"]
    print(f"  --> PASS: UC5 Alternate Flow 3a Alert Banner generated for Technician:")
    print(f"            '{alert['banner_text']}'")

    # Transition Guard Check: Cannot directly approve an already Rejected run without resubmission (Chapter 6: Behavioral Modeling)
    try:
        PayrollService.process_approval(run_id=1, approve=True)
        assert False, "State machine violation: Direct approval allowed from Rejected state without resubmission!"
    except ValueError as e:
        assert "Cannot approve" in str(e)
        print(f"  --> PASS: Chapter 6 Transition Guard blocked direct approval from 'Rejected': '{e}'")

    # Technician addresses discrepancy and resubmits (Rejected -> Pending_Approval)
    resubmit_res = PayrollService.resubmit_for_approval(run_id=1)
    assert resubmit_res["status"] == "Pending_Approval"
    print("  --> PASS: Payroll Run #1 resubmitted: status transitioned to 'Pending_Approval'.")

    # Test Manager Approval (Pending_Approval -> Approved)
    approve_res = PayrollService.process_approval(run_id=1, approve=True)
    assert approve_res["status"] == "Approved"
    print(f"  --> PASS: Payroll Run #1 Approved at {approve_res['approved_at']}.")

    # Verify Timesheet domain operations were invoked (Chapter 7: Transitions Tie to Class Operations)
    # Timesheet 3 was 'Submitted' prior to approval, now locked via Timesheet.lock()
    ts_list = TimesheetService.get_timesheets_for_client(101)
    ts3 = [t for t in ts_list if t["timesheet_id"] == 3][0]
    assert ts3["status"] == "Locked"
    print("  --> PASS: Timesheet #3 locked via domain operation Timesheet.lock() during run approval.")

    # Transition Guard Check: Terminal state prevents duplicate approval (Chapter 6: Only Drawn Transitions)
    try:
        PayrollService.process_approval(run_id=1, approve=True)
        assert False, "State machine violation: Allowed approving an already Approved run!"
    except ValueError as e:
        assert "Cannot approve" in str(e)
        print(f"  --> PASS: Chapter 6 Transition Guard blocked duplicate approval on 'Approved' run: '{e}'")

    # Verify Pay Stubs
    stubs = PayrollService.get_stubs_by_run(run_id=1)
    assert len(stubs) == 2
    assert stubs[0]["earnings"]["gross"] > 0
    assert stubs[0]["net_pay"] > 0
    print(f"  --> PASS: Itemized Pay Stubs generated for {stubs[0]['employee_name']} (Net: {stubs[0]['net_pay']} CAD).")

    # ------------------------------------------------------------------
    # TEST 5b: UC5 Year-End Tax Slip Generation (T4 & Releve 1)
    # ------------------------------------------------------------------
    print("\n[TEST 5b] Verifying UC5: Annual T4 & Releve 1 Tax Slip Generation...")
    # Generate 2026 tax slips for Client 101 (Apex Logistics)
    tax_res = PayrollService.generate_tax_slips(client_id=101, tax_year=2026)
    assert tax_res["success"] is True
    assert tax_res["count"] == 4, f"Expected 4 slips (2 employees x 2 slip types), got {tax_res['count']}"

    # Query generated tax slips
    slips = PayrollService.get_tax_slips(client_id=101, tax_year=2026)
    assert len(slips) == 4

    t4_slips = [s for s in slips if s["slip_type"] == "T4"]
    rl1_slips = [s for s in slips if s["slip_type"] == "Releve_1"]
    assert len(t4_slips) == 2
    assert len(rl1_slips) == 2

    # Verify YTD numbers match pay stubs
    marc_t4 = [s for s in t4_slips if s["employee_id"] == 1][0]
    assert marc_t4["box_employment_income"] == 3675.00
    assert marc_t4["box_income_tax_deducted"] == 551.25
    assert marc_t4["box_ei_premiums"] == 61.01
    assert marc_t4["box_cpp_qpp_contributions"] == 200.29

    marc_rl1 = [s for s in rl1_slips if s["employee_id"] == 1][0]
    assert marc_rl1["box_employment_income"] == 3675.00
    assert marc_rl1["box_income_tax_deducted"] == 551.25
    assert marc_rl1["box_qpip_premiums"] == 18.01

    print(f"  --> PASS: T4 Slip verified for {marc_t4['employee_name']} (Employment Income: {marc_t4['box_employment_income']} CAD).")
    print(f"  --> PASS: Releve 1 Slip verified for {marc_rl1['employee_name']} (QPIP: {marc_rl1['box_qpip_premiums']} CAD).")

    # Verify Defensive Rule: Unapproved run prevents tax slip generation
    db.execute(
        """INSERT INTO payroll_runs (run_id, client_id, period_start, period_end, total_gross,
                                    total_deductions, total_net, approval_status)
           VALUES (999, 101, '2026-11-01', '2026-11-15', 5000.0, 1500.0, 3500.0, 'Pending_Approval')"""
    )
    try:
        PayrollService.generate_tax_slips(client_id=101, tax_year=2026)
        assert False, "Defensive check failed: Tax slips generated while a pay run was unapproved!"
    except ValueError as e:
        assert "must be Approved" in str(e)
        print(f"  --> PASS: UC5 Defensive Rule confirmed: Unapproved run blocked tax slip generation: '{e}'")

    # ------------------------------------------------------------------
    # TEST 6: Domain Integrity - Draft Timesheet Exclusion (Chapter 6) & Salaried Staff Pay (Chapter 7)
    # ------------------------------------------------------------------
    print("\n[TEST 6] Verifying Domain Integrity: Draft Timesheet Exclusion & Salaried Pay Calculation...")
    # 1. Draft Timesheet Exclusion (Chapter 6: Guard Conditions)
    # Timesheet #4 for Client 102 (Boulangerie) is currently in 'Draft'
    try:
        PayrollService.calculate_new_run(client_id=102, period_start="2026-10-01", period_end="2026-10-15")
        assert False, "Accounting integrity failure: Draft timesheet was processed and paid!"
    except ValueError as e:
        assert "No submitted timesheets found" in str(e)
        print(f"  --> PASS: Chapter 6 Guard Verified: Draft timesheets excluded from pay run: '{e}'")

    # Submit Timesheet #4 so it becomes payable
    TimesheetService.submit_timesheet(timesheet_id=4)
    run_bakery = PayrollService.calculate_new_run(client_id=102, period_start="2026-10-01", period_end="2026-10-15")
    assert run_bakery["run_id"] is not None
    print(f"  --> PASS: Timesheet #4 submitted and processed in Pay Run #{run_bakery['run_id']}.")

    # 2. Salaried Staff Pay Calculation (Chapter 7: Attribute Traceability)
    # Add a purely salaried employee (hourly_rate = 0.00, base_salary = 78000.00)
    new_sal_emp = EmployeeService.create_employee(
        client_id=102,
        first_name="Henri",
        last_name="Richard",
        email="h.richard@boulangeriesl.ca",
        phone="514-555-8888",
        hire_date="2026-01-15",
        institution_number="001",
        transit_number="12345",
        account_number="9876543",
        account_type="Checking",
        job_title="Executive Pastry Chef",
        department="Kitchen",
        employment_type="Full-Time",
        hourly_rate=0.00,
        base_salary=78000.00,
        pay_frequency="Bi-Weekly"
    )
    sal_emp_id = new_sal_emp["employee_id"]

    # Seed a submitted timesheet for Henri for the next pay period
    db.execute(
        """INSERT INTO timesheets (employee_id, period_start, period_end, regular_hours, overtime_hours, status)
           VALUES (?, '2026-10-16', '2026-10-31', 80.00, 0.00, 'Submitted')""",
        (sal_emp_id,)
    )

    sal_run = PayrollService.calculate_new_run(client_id=102, period_start="2026-10-16", period_end="2026-10-31")
    sal_stubs = PayrollService.get_stubs_by_run(sal_run["run_id"])
    henri_stub = [s for s in sal_stubs if s["employee_id"] == sal_emp_id][0]

    # Expected bi-weekly regular earnings: 78000 / 26 = 3000.00 CAD
    expected_sal_reg = round(78000.00 / 26.0, 2)
    assert henri_stub["earnings"]["regular"] == expected_sal_reg
    assert henri_stub["earnings"]["gross"] == expected_sal_reg
    print(f"  --> PASS: Chapter 7 Traceability Verified: Salaried employee {henri_stub['employee_name']} earned {henri_stub['earnings']['gross']} CAD (78000/26), not 0 CAD.")

    # ------------------------------------------------------------------
    # TEST 7: Domain State Machine Transition Guards (Chapter 6: Behavioral Modeling)
    # ------------------------------------------------------------------
    print("\n[TEST 7] Verifying Explicit Transition Guards on Timesheet & PayrollRun...")
    
    # Timesheet Transition Guards:
    ts_test = Timesheet(timesheet_id=999, employee_id=1, period_start="2026-11-01", period_end="2026-11-15", status="Draft")
    
    # Guard: Cannot lock from Draft
    try:
        ts_test.lock()
        assert False, "State violation: Timesheet.lock() succeeded from Draft!"
    except ValueError as e:
        assert "Cannot lock timesheet" in str(e)
        print(f"  --> PASS: Timesheet transition guard blocked lock() from 'Draft': '{e}'")

    # Guard: Cannot approve from Draft
    try:
        ts_test.approve()
        assert False, "State violation: Timesheet.approve() succeeded from Draft!"
    except ValueError as e:
        assert "Cannot approve timesheet" in str(e)
        print(f"  --> PASS: Timesheet transition guard blocked approve() from 'Draft': '{e}'")

    # Transition Draft -> Submitted
    ts_test.submit()
    assert ts_test.status == "Submitted"

    # Guard: Cannot submit from Submitted
    try:
        ts_test.submit()
        assert False, "State violation: Timesheet.submit() succeeded from Submitted!"
    except ValueError as e:
        assert "Cannot submit timesheet" in str(e)
        print(f"  --> PASS: Timesheet transition guard blocked submit() from 'Submitted': '{e}'")

    # PayrollRun Transition Guards:
    pr_test = PayrollRun(run_id=888, client_id=101, period_start="2026-11-01", period_end="2026-11-15", approval_status="Draft")
    
    # Guard: Cannot approve from Draft
    try:
        pr_test.approve()
        assert False, "State violation: PayrollRun.approve() succeeded from Draft!"
    except ValueError as e:
        assert "Cannot approve payroll run" in str(e)
        print(f"  --> PASS: PayrollRun transition guard blocked approve() from 'Draft': '{e}'")

    # Guard: Cannot reject from Draft
    try:
        pr_test.reject("Draft rejection")
        assert False, "State violation: PayrollRun.reject() succeeded from Draft!"
    except ValueError as e:
        assert "Cannot reject payroll run" in str(e)
        print(f"  --> PASS: PayrollRun transition guard blocked reject() from 'Draft': '{e}'")

    # ------------------------------------------------------------------
    # TEST 8: Data Access Management (DAM) Repositories & Domain Object Onboarding (Chapter 7)
    # ------------------------------------------------------------------
    print("\n[TEST 8] Verifying Data Access Management (DAM) Repositories & Domain Object Passing...")

    # 1. Verify ClientRepository replaces raw SQL in Presentation Tier
    clients = ClientRepository.get_all()
    assert len(clients) >= 2
    assert any(c["client_name"] == "Apex Logistics Inc." for c in clients)
    print(f"  --> PASS: ClientRepository returned {len(clients)} client aggregates for presentation layer.")

    # 2. Verify Chapter 7 E.1: Pass Domain Objects, Not Scalar Attributes
    emp_entity = Employee(
        employee_id=0,
        client_id=101,
        first_name="Lucas",
        last_name="Dubois",
        email="l.dubois@apexlogistics.ca",
        phone="514-555-7777",
        hire_date="2026-11-01",
        status="Active"
    )
    bank_entity = BankAccount(
        account_id=0,
        employee_id=0,
        institution_number="003",
        transit_number="54321",
        account_number="7654321",
        account_type="Checking"
    )
    job_entity = JobInformation(
        job_id=0,
        employee_id=0,
        job_title="Senior Fleet Coordinator",
        department="Logistics",
        employment_type="Full-Time",
        base_salary=82000.0,
        hourly_rate=0.0
    )
    comp_entity = CompensationStructure(
        structure_id=0,
        employee_id=0,
        pay_frequency="Bi-Weekly",
        overtime_multiplier=1.50
    )

    onboard_res = EmployeeService.create_employee(
        employee=emp_entity,
        bank_account=bank_entity,
        job_information=job_entity,
        compensation=comp_entity
    )
    assert onboard_res["employee_id"] is not None
    assert "Lucas Dubois" in onboard_res["message"]
    print(f"  --> PASS: Chapter 7 E.1 Verified: Onboarded employee #{onboard_res['employee_id']} by passing 4 domain objects directly.")

    # 3. Verify Repository Layer isolation for Timesheets, Runs, and Remittances
    lucas_ts = TimesheetRepository.get_timesheets_for_client(client_id=101)
    assert len(lucas_ts) >= 3
    print(f"  --> PASS: TimesheetRepository encapsulated SQL queries ({len(lucas_ts)} timesheets returned).")

    runs = PayrollRepository.get_runs_by_client(client_id=101)
    assert len(runs) >= 1
    print(f"  --> PASS: PayrollRepository encapsulated SQL queries ({len(runs)} pay runs returned).")

    # ------------------------------------------------------------------
    # TEST 9: Chapter 8 Class & Method Design (Contracts, Invariants & Encapsulation)
    # ------------------------------------------------------------------
    print("\n[TEST 9] Verifying Chapter 8: Contracts, Invariants, Information Hiding & Functional Cohesion...")

    # 1. Precondition Enforcement: Negative wage rates blocked
    job_spec = JobInformation(
        job_id=99, employee_id=1, job_title="Coordinator", department="Fleet",
        employment_type="Full-Time", base_salary=0.0, hourly_rate=25.0
    )
    try:
        job_spec.update_hourly_rate(new_rate=-10.0, reason="Invalid Adjustment", authorized_by="Auditor")
        assert False, "Contract violation: Negative wage rate was accepted without error!"
    except ValueError as e:
        assert "strictly greater than 0" in str(e)
        print(f"  --> PASS: Precondition guard blocked negative wage rate: '{e}'")

    # Precondition: Empty reason blocked
    try:
        job_spec.update_hourly_rate(new_rate=30.0, reason="", authorized_by="Auditor")
        assert False, "Contract violation: Blank justification reason accepted!"
    except ValueError as e:
        assert "justification reason is required" in str(e)
        print(f"  --> PASS: Precondition guard blocked blank wage justification: '{e}'")

    # Derived Attribute Optimization: Annualized effective rate computation (Move 5)
    salaried_job = JobInformation(
        job_id=100, employee_id=2, job_title="Operations Director", department="Executive",
        employment_type="Full-Time", base_salary=104000.0, hourly_rate=0.0
    )
    assert salaried_job.get_effective_hourly_rate() == 50.0  # 104,000 / 2,080 standard hours
    print(f"  --> PASS: Derived Attribute Optimization confirmed: 104,000 base salary -> {salaried_job.get_effective_hourly_rate()} CAD/hr.")

    # 2. Timesheet Preconditions & Invariants: Negative hours rejected
    ts_spec = Timesheet(timesheet_id=101, employee_id=1, period_start="2026-11-01", period_end="2026-11-15", status="Draft")
    try:
        ts_spec.update_hours(regular_hours=-20.0, overtime_hours=5.0)
        assert False, "Contract violation: Negative hours accepted!"
    except ValueError as e:
        assert "cannot be negative" in str(e)
        print(f"  --> PASS: Precondition guard blocked negative hours in Timesheet: '{e}'")

    # Derived Total Hours verification
    ts_spec.update_hours(regular_hours=40.0, overtime_hours=7.5)
    assert ts_spec.calculate_total_hours() == 47.5
    print(f"  --> PASS: Derived Attribute Optimization confirmed: 40.0 reg + 7.5 ot -> {ts_spec.calculate_total_hours()} total hours.")

    # 3. Information Hiding / Encapsulation: Raw bank account number omitted from public dictionary
    bank_spec = BankAccount(
        account_id=55, employee_id=1, institution_number="001",
        transit_number="12345", account_number="987654321", account_type="Checking"
    )
    bank_dict = bank_spec.to_dict()
    assert "account_number" not in bank_dict, "Encapsulation breach: Raw account number exposed in public dictionary!"
    assert bank_dict["masked_account"] == "****4321"
    print("  --> PASS: Chapter 8 Information Hiding Verified: Raw bank account omitted from public serialization; masked string preserved (****4321).")

    # 4. Method Cohesion: Direct functional operations (approve_run and reject_run) without control coupling flags
    # Resubmit run 1 to Pending_Approval
    PayrollRepository.update_approval_status(1, "Pending_Approval")
    direct_reject = PayrollService.reject_run(run_id=1, reason="Audit check on hours", rejected_by="QA Lead")
    assert direct_reject["status"] == "Rejected"
    assert "Audit check on hours" in direct_reject["alert"]["reason"]
    print(f"  --> PASS: Functional Method Cohesion verified: reject_run invoked without control flags.")

    # Resubmit and directly invoke approve_run
    PayrollService.resubmit_for_approval(run_id=1)
    direct_approve = PayrollService.approve_run(run_id=1)
    assert direct_approve["status"] == "Approved"
    print(f"  --> PASS: Functional Method Cohesion verified: approve_run invoked directly without control flags.")

    # ------------------------------------------------------------------
    # TEST 10: Milestone 3 Professor Feedback Structural Remediation
    # ------------------------------------------------------------------
    print("\n[TEST 10] Verifying Milestone 3 Feedback Structural Fixes...")

    # Fix 1: TaxSlip <-> GovernmentAgency Association
    t4_slip = TaxSlip(
        slip_id=1, employee_id=1, tax_year=2026, slip_type="T4",
        box_employment_income=50000.0, box_income_tax_deducted=7500.0,
        box_cpp_qpp_contributions=2700.0, box_ei_premiums=830.0,
        box_qpip_premiums=0.0
    )
    rl1_slip = TaxSlip(
        slip_id=2, employee_id=1, tax_year=2026, slip_type="RL-1",
        box_employment_income=50000.0, box_income_tax_deducted=7500.0,
        box_cpp_qpp_contributions=2700.0, box_ei_premiums=0.0,
        box_qpip_premiums=247.0
    )
    assert t4_slip.government_agency == "CRA"
    assert t4_slip.get_governing_agency().agency_name == "Canada Revenue Agency"
    assert rl1_slip.government_agency == "Revenu_Quebec"
    assert rl1_slip.get_governing_agency().agency_name == "Revenu Quebec"
    print("  --> PASS: Fix 1 Verified: TaxSlip explicitly associates with GovernmentAgency (T4 -> CRA, RL-1 -> RQ).")

    # Fix 2: Whole-Part Composition (Timesheet -> AttendanceRecord and PayrollRun -> PayStub)
    # 2a. Timesheet ◆-> AttendanceRecord
    ts_comp = Timesheet(timesheet_id=201, employee_id=1, period_start="2026-11-01", period_end="2026-11-15", status="Draft")
    rec1 = AttendanceRecord(record_id=1, timesheet_id=0, work_date="2026-11-02", regular_hours=8.0, overtime_hours=2.0, activity_notes="Day 1 shift")
    rec2 = AttendanceRecord(record_id=2, timesheet_id=0, work_date="2026-11-03", regular_hours=7.5, overtime_hours=0.0, activity_notes="Day 2 shift")
    ts_comp.add_attendance_record(rec1)
    ts_comp.add_attendance_record(rec2)
    assert rec1.timesheet_id == 201, "Part must inherit parent Timesheet ID on composition!"
    assert len(ts_comp.attendance_records) == 2
    assert ts_comp.regular_hours == 15.5
    assert ts_comp.overtime_hours == 2.0
    assert ts_comp.calculate_total_hours() == 17.5

    # Tampering protection: locked timesheet prevents adding records
    ts_comp.submit()
    ts_comp.approve()
    ts_comp.lock()
    try:
        rec3 = AttendanceRecord(record_id=3, timesheet_id=0, work_date="2026-11-04", regular_hours=8.0)
        ts_comp.add_attendance_record(rec3)
        assert False, "Whole-Part integrity violation: Added record to locked timesheet!"
    except PermissionError as e:
        assert "Cannot add attendance records to a locked timesheet" in str(e)
        print(f"  --> PASS: Fix 2a Verified: Timesheet ◆-> AttendanceRecord Whole-Part composition enforced. Tampering locked: '{e}'")

    # 2b. PayrollRun ◆-> PayStub
    run_comp = PayrollRun(run_id=50, client_id=101, period_start="2026-11-01", period_end="2026-11-15")
    stub1 = PayStub.calculate(employee_id=1, regular_hours=40.0, overtime_hours=0.0, hourly_rate=25.0, base_salary=0.0, overtime_multiplier=1.5, period_start="2026-11-01", period_end="2026-11-15")
    stub2 = PayStub.calculate(employee_id=2, regular_hours=0.0, overtime_hours=0.0, hourly_rate=0.0, base_salary=104000.0, overtime_multiplier=1.5, period_start="2026-11-01", period_end="2026-11-15")
    run_comp.add_stub(stub1)
    run_comp.add_stub(stub2)
    assert stub1.run_id == 50
    assert len(run_comp.pay_stubs) == 2
    assert run_comp.total_gross == round(stub1.gross_pay + stub2.gross_pay, 2)
    assert run_comp.total_net == round(stub1.net_pay + stub2.net_pay, 2)

    # Reset/cascade lifecycle
    run_comp.clear_stubs()
    assert len(run_comp.pay_stubs) == 0
    assert run_comp.total_gross == 0.0
    assert run_comp.total_net == 0.0
    print("  --> PASS: Fix 2b Verified: PayrollRun ◆-> PayStub Whole-Part composition lifecycle enforced.")

    # Fix 3: Employee (1) <-> (0..1) BankAccount Optionality
    new_emp_result = EmployeeService.create_employee(
        client_id=101,
        first_name="Jordan",
        last_name="Lee",
        email="jordan.lee@apexlogistics.ca",
        phone="514-555-0199",
        hire_date="2026-11-05",
        job_title="Junior Analyst",
        department="Finance",
        employment_type="Full-Time",
        hourly_rate=28.00,
        base_salary=0.0,
        pay_frequency="Bi-Weekly",
        include_bank=False  # Simulates new hire onboarding prior to submitting direct deposit void cheque
    )
    jordan_id = new_emp_result["employee_id"]
    jordan_profile = EmployeeRepository.get_employee_profile(jordan_id)
    assert jordan_profile["bank"] is None, "Incomplete employee profile must allow 0..1 optional bank account!"
    assert jordan_profile["has_direct_deposit"] is False
    print(f"  --> PASS: Fix 3 Verified: Employee 1 <-> 0..1 BankAccount optionality verified for new hire (ID #{jordan_id}).")

    # ------------------------------------------------------------------
    # TEST 11: 2026-11-02 Design & Security Review Regression Checks (D1, D2, D3, S3)
    # ------------------------------------------------------------------
    print("\n[TEST 11] Verifying Design & Security Review Regression Guards (D1, D2, D3, S3)...")

    # Check 1 (D1): Cannot calculate a second payroll run for the same client and period while an active run exists
    try:
        PayrollService.calculate_new_run(client_id=102, period_start="2026-10-01", period_end="2026-10-15")
        assert False, "D1 regression: Allowed duplicate payroll run calculation for the same period!"
    except ValueError as e:
        assert "Duplicate payroll run blocked" in str(e)
        print(f"  --> PASS: D1 Guard Verified: Duplicate period calculation blocked: '{e}'")

    # Check 1b (D1): Timesheet.lock() rejects already-locked timesheets via VALID_TRANSITIONS
    locked_ts = Timesheet(timesheet_id=901, employee_id=1, period_start="2026-10-01", period_end="2026-10-15", status="Locked")
    try:
        locked_ts.lock()
        assert False, "D1 regression: Timesheet.lock() succeeded on an already-locked timesheet!"
    except ValueError as e:
        assert "Cannot lock timesheet" in str(e)
        print(f"  --> PASS: D1 Guard Verified: Direct lock() on 'Locked' timesheet blocked: '{e}'")

    # Check 2 (D2): Cannot edit hours on a Submitted timesheet after run calculation
    try:
        TimesheetService.update_hours(timesheet_id=4, regular_hours=200.0, overtime_hours=0.0)
        assert False, "D2 regression: Allowed editing hours on a 'Submitted' timesheet!"
    except ValueError as e:
        assert "Only 'Draft' timesheets can be edited" in str(e)
        print(f"  --> PASS: D2 Guard Verified: Editing 'Submitted' timesheet blocked: '{e}'")

    # Check 3 (D3a): Rejecting a run blocks transmitting its statutory remittance
    PayrollService.reject_run(run_id=sal_run["run_id"], reason="Disputed salaried period dates", rejected_by="Client Manager")
    sal_remit = RemittanceService.get_remittance_by_run(sal_run["run_id"])
    try:
        RemittanceService.transmit_remittance(remittance_id=sal_remit["remittance_id"], simulate_timeout=False)
        assert False, "D3 regression: Transmitted remittance for a Rejected payroll run!"
    except ValueError as e:
        assert "is 'Rejected'" in str(e)
        print(f"  --> PASS: D3a Guard Verified: Remittance transmission blocked on Rejected run: '{e}'")

    # Check 4 (D3b): Cannot re-transmit an already Acknowledged remittance
    try:
        RemittanceService.transmit_remittance(remittance_id=1, simulate_timeout=False)
        assert False, "D3 regression: Re-transmitted an already 'Acknowledged' remittance!"
    except ValueError as e:
        assert "Cannot transmit remittance in 'Acknowledged' status" in str(e)
        print(f"  --> PASS: D3b Guard Verified: Duplicate transmission of 'Acknowledged' remittance blocked: '{e}'")

    # Check 5 (S3): Service-level wage update rejects negative or zero rates
    try:
        CompensationService.update_employee_wage(employee_id=1, new_rate=-50.0, reason="Test negative rate", authorized_by="anyone")
        assert False, "S3 regression: Service accepted negative wage rate!"
    except ValueError as e:
        assert "strictly greater than 0" in str(e)
        print(f"  --> PASS: S3 Guard Verified: Service-level negative wage update blocked: '{e}'")

    # Check 6 (UC1 Alt Flow 6a - Milestone 4 Feedback): Invalid bank details rejected during employee update
    try:
        EmployeeService.update_employee(employee_id=1, institution_number="INVALID_INST", transit_number="9999999")
        assert False, "Alt Flow 6a regression: Invalid bank routing accepted during update_employee!"
    except ValueError as e:
        assert "Alt Flow 6a" in str(e)
        print(f"  --> PASS: UC1 Alt Flow 6a Guard Verified: Invalid bank routing rejected: '{e}'")

    print("\n==================================================================")
    print(" ALL INTEGRATION TESTS PASSED: 100% SUCCESS")
    print(" ALL 5 USE CASES, DOMAIN REFACTORS, CH 8 CONTRACTS & M3 FIXES VERIFIED")
    print("==================================================================")

if __name__ == "__main__":
    run_tests()
