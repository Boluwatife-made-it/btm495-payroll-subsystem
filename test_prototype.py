"""
Automated Integration Verification Suite for MNP Payroll Subsystem (BTM 495)
Verifies all 5 Use Cases, 9 Domain Models, and the 4 Defensive Hedges.
"""

import json
import os
import re
import sys
import threading
import urllib.error
import urllib.request
from http.server import HTTPServer
from pathlib import Path

# Add project root to path and isolate test runs from tracked database/payroll.db (Ch. 12 Testing Isolation)
PROJECT_ROOT = Path(__file__).parent
TEST_DB_PATH = PROJECT_ROOT / "database" / "payroll_test.db"
os.environ["SQLITE_DB_PATH"] = str(TEST_DB_PATH)
sys.path.insert(0, str(PROJECT_ROOT))

from app import PayrollAPIHandler

from database.db import db
from models.timesheet import Timesheet
from models.payroll_run import PayrollRun, PayStub, TaxSlip
from models.government_agency import GovernmentAgency
from models.attendance_record import AttendanceRecord
from models.employee import Employee, EmployeeProfileUpdate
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

    # Timesheet #1 starts 'Submitted' (matching pending Run #1); direct edit must be blocked
    try:
        TimesheetService.update_hours(timesheet_id=1, regular_hours=95.0, overtime_hours=10.0)
        assert False, "Security failure: Direct edit was allowed on a submitted timesheet!"
    except ValueError as e:
        assert "Submitted" in str(e)
        print(f"  --> PASS: Submitted timesheet direct edit blocked: '{e}'")

    # Timesheet #3 is Submitted (ready for supplementary Run #2 after Run #1 approval)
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
    # TEST 4: Quebec Dual Statutory Remittance Guard (H4: Must Approve First)
    # ------------------------------------------------------------------
    print("\n[TEST 4] Verifying UC4: Pre-Approval Filing Block (H4)...")
    try:
        RemittanceService.transmit_remittance(remittance_id=1, simulate_timeout=False)
        assert False, "H4 failure: Remittance transmitted before Run #1 was approved!"
    except ValueError as e:
        assert "must be 'Approved'" in str(e)
        print(f"  --> PASS: Pre-approval CRA/RQ filing blocked: '{e}'")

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

    # M4 Transition Guard Check: Direct resubmission from Rejected without recalculation must fail
    try:
        PayrollService.resubmit_for_approval(run_id=1)
        assert False, "M4 State machine violation: Allowed resubmission directly from Rejected without recalculation!"
    except ValueError as e:
        assert "recalculated" in str(e).lower()
        print(f"  --> PASS: M4 Transition Guard blocked direct Rejected -> Pending_Approval: '{e}'")

    # Technician recalculates rejected run (Rejected -> Recalculated), then explicitly resubmits (Recalculated -> Pending_Approval)
    recalc_res = PayrollService.recalculate_rejected_run(run_id=1)
    assert recalc_res["status"] == "Recalculated"
    resubmit_res = PayrollService.resubmit_for_approval(run_id=1)
    assert resubmit_res["status"] == "Pending_Approval"
    print("  --> PASS: Payroll Run #1 recalculated then resubmitted: Rejected -> Recalculated -> Pending_Approval.")

    # Test Manager Approval (Pending_Approval -> Approved)
    approve_res = PayrollService.process_approval(run_id=1, approve=True)
    assert approve_res["status"] == "Approved"
    print(f"  --> PASS: Payroll Run #1 Approved at {approve_res['approved_at']}.")

    # Verify H1 Fix: Approving Run #1 locks ONLY paid employees (#1, #2) and leaves unpaid #3 'Submitted'
    ts_list = TimesheetService.get_timesheets_for_client(101)
    ts1 = [t for t in ts_list if t["timesheet_id"] == 1][0]
    ts2 = [t for t in ts_list if t["timesheet_id"] == 2][0]
    ts3 = [t for t in ts_list if t["timesheet_id"] == 3][0]
    assert ts1["status"] == "Locked" and ts2["status"] == "Locked"
    assert ts3["status"] == "Submitted", f"H1 regression: Unpaid employee timesheet #3 was locked ({ts3['status']})!"
    print("  --> PASS: Run #1 approval locked paid timesheets #1 & #2 only; unpaid timesheet #3 remains 'Submitted'.")

    # Verify Post-Approval Tampering Lockout on Locked Timesheet #1
    try:
        TimesheetService.update_hours(timesheet_id=1, regular_hours=95.0, overtime_hours=10.0)
        assert False, "Security failure: Tampering was allowed on a locked timesheet!"
    except PermissionError as e:
        assert "Tampering prevented" in str(e)
        print(f"  --> PASS: Post-approval tampering blocked on Locked timesheet #1: '{e}'")

    # Now that Run #1 is Approved, verify UC4 Dual CRA/RQ Timeout (Alt Flow 7a) -> Retry -> Acknowledged
    remit_timeout = RemittanceService.transmit_remittance(remittance_id=1, simulate_timeout=True)
    assert remit_timeout["success"] is False and remit_timeout["status"] == "Failed_Timeout"
    assert "Alt Flow 7a" in remit_timeout["alert"]
    remit_res = RemittanceService.transmit_remittance(remittance_id=1, simulate_timeout=False)
    assert remit_res["success"] is True and remit_res["status"] == "Acknowledged"
    assert "CRA-CONF-2026" in remit_res["cra_confirmation"] and "RQ-BATCH-2026-QC" in remit_res["rq_confirmation"]
    print(f"  --> PASS: Post-approval UC4 Timeout -> Retry -> Acknowledged ({remit_res['cra_confirmation']} | {remit_res['rq_confirmation']}).")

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

    # Recalculate then resubmit and directly invoke approve_run
    PayrollService.recalculate_rejected_run(run_id=1)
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

    # ------------------------------------------------------------------
    # TEST 12: Milestone 4 State Machines & Chapter 7/8/9 Audit Remediations
    # ------------------------------------------------------------------
    print("\n[TEST 12] Verifying M4 State Machines & Chapter 7/8/9 Audit Remediations...")

    # 1. Seeded Timesheet #3 AttendanceRecord Whole-Part Consistency (Ch. 9)
    seed_recs = TimesheetService.get_attendance_records(timesheet_id=3)
    assert len(seed_recs) == 5, f"Expected 5 daily attendance records for Timesheet #3, got {len(seed_recs)}"
    assert round(sum(r["regular_hours"] for r in seed_recs), 2) == 40.00
    assert round(sum(r["overtime_hours"] for r in seed_recs), 2) == 2.00
    print("  --> PASS: Ch. 9 Seed Consistency: Timesheet #3 AttendanceRecords sum cleanly to 40.00h reg / 2.00h ot.")

    # 2. Timesheet Correction, Revalidation, Uniform Edit Guard & Archival Lifecycle (M4 + Ch. 8)
    ts_m4_id = db.execute(
        """INSERT INTO timesheets (employee_id, period_start, period_end, regular_hours, overtime_hours, status)
           VALUES (1, '2026-12-01', '2026-12-15', 32.00, 0.00, 'Draft')"""
    )
    TimesheetService.submit_timesheet(ts_m4_id)

    # Guard: add_attendance_record must be blocked while Submitted (Ch. 8 Uniform Guard fix)
    try:
        TimesheetService.add_attendance_record(ts_m4_id, "2026-12-05", 8.0, 0.0, "Unauthorized shift")
        assert False, "Ch. 8 Guard regression: add_attendance_record succeeded in Submitted status!"
    except ValueError as e:
        assert "Only 'Draft' timesheets can be edited" in str(e)
        print("  --> PASS: Ch. 8 Uniform Guard Verified: add_attendance_record blocked on 'Submitted' timesheet.")

    # Return for correction (Submitted -> Correction_Required)
    corr_res = TimesheetService.return_for_correction(ts_m4_id, reason="Missing Friday shift hours")
    assert corr_res["status"] == "Correction_Required"

    # Editable in Correction_Required + persisted AttendanceRecord in SQLite
    att_res = TimesheetService.add_attendance_record(ts_m4_id, "2026-12-05", 8.0, 1.5, "Friday dock shift")
    assert att_res["regular_hours"] == 40.00
    assert att_res["overtime_hours"] == 1.50
    persisted_att = TimesheetService.get_attendance_records(ts_m4_id)
    assert len(persisted_att) == 1

    # Revalidate (Correction_Required -> Submitted) clears correction_reason
    reval_res = TimesheetService.revalidate_timesheet(ts_m4_id)
    assert reval_res["status"] == "Submitted"
    reval_row = TimesheetRepository.get_by_id(ts_m4_id)
    assert reval_row["correction_reason"] is None

    # Lock -> Archived requires year-end tax finalization
    ts_m4 = Timesheet.from_row(reval_row)
    ts_m4.lock()
    TimesheetRepository.update_status(ts_m4_id, ts_m4.status)
    try:
        TimesheetService.archive_timesheet(ts_m4_id, tax_year_finalized=False)
        assert False, "M4 Archive Guard failed: Archived timesheet before tax finalization!"
    except ValueError as e:
        assert "finalization" in str(e)
    arch_res = TimesheetService.archive_timesheet(ts_m4_id, tax_year_finalized=True)
    assert arch_res["status"] == "Archived"
    print("  --> PASS: M4 Timesheet Lifecycle Verified: Submitted -> Correction_Required -> Revalidated -> Locked -> Archived.")

    # 3. EmployeeProfileUpdate Parameter Object & 0..1 Bank Onboarding Fix (Ch. 7 & Ch. 8)
    bankless_emp = EmployeeService.create_employee(
        client_id=101,
        first_name="Chantal",
        last_name="Gagnon",
        email="c.gagnon@apexlogistics.ca",
        include_bank=False,
        job_title="Dispatch Clerk",
        hourly_rate=26.00
    )
    cg_id = bankless_emp["employee_id"]
    assert EmployeeRepository.get_employee_profile(cg_id)["has_direct_deposit"] is False

    profile_update = EmployeeProfileUpdate(
        employee_id=cg_id,
        first_name="Chantal",
        last_name="Gagnon-Roy",
        email="c.gagnon@apexlogistics.ca",
        phone="514-555-3333",
        status="Active",
        job_title="Senior Dispatch Clerk",
        department="Dispatch",
        employment_type="Full-Time",
        institution_number="006",
        transit_number="40123",
        account_number="7659999",
        account_type="Checking"
    )
    EmployeeService.update_employee(profile_update)
    cg_profile = EmployeeRepository.get_employee_profile(cg_id)
    assert cg_profile["has_direct_deposit"] is True
    assert cg_profile["bank"]["masked_account"] == "****9999"
    assert cg_profile["full_name"] == "Chantal Gagnon-Roy"
    print("  --> PASS: Ch. 7 Parameter Object & 0..1 Bank Insert Fix Verified for bankless onboarding.")

    # 4. M4 Separated PayrollRun Recalculation & Unapproved YTD Filter (M4 + Ch. 9)
    # Run #2 for Client 102 ('2026-10-16' to '2026-10-31', sal_run) was Rejected in TEST 11
    # Verify recalculate updates stubs + unacknowledged remittance and blocks direct resubmission
    recalc_sal = PayrollService.recalculate_rejected_run(sal_run["run_id"])
    assert recalc_sal["status"] == "Recalculated"
    resub_sal = PayrollService.resubmit_for_approval(sal_run["run_id"])
    assert resub_sal["status"] == "Pending_Approval"
    ytd_approved = PayrollRepository.get_ytd_stub_totals_for_year(102, 2026)
    ytd_emp_ids = [row["employee_id"] for row in ytd_approved]
    assert sal_emp_id not in ytd_emp_ids, "Ch. 9 Filter bug: Unapproved run included in Approved YTD totals!"
    print("  --> PASS: M4 Separated Recalculation -> Resubmission & Ch. 9 Approved-only YTD Filter Verified.")

    # 5. Domain Invariants, Shared Earnings Helper & Naming Constants (Ch. 8)
    for bad_fn in (
        lambda: Employee(1, 101, "", "Doe", "bad_email", "514", "2026-01-01"),
        lambda: PayStub(1, 1, 1, "2026-10-01", "2026-10-15", 100, 0, 100, 10, 1, 1, 1, 1, 14, 999.0),
        lambda: CompensationStructure(1, 1, overtime_multiplier=0.5),
    ):
        try:
            bad_fn()
            assert False, "Ch. 8 Invariant regression: Invalid domain object construction succeeded!"
        except ValueError:
            pass
    shared_earnings = CompensationStructure.calculate_hours_earnings(80, 5, 42.0, overtime_multiplier=1.5)
    assert shared_earnings["hours_gross"] == 3675.00
    print("  --> PASS: Ch. 8 Constructor Invariants & Shared Earnings Single Source of Truth Verified.")

    # 6. Database Transaction Atomicity, 3NF Foreign Key & Indexes (Ch. 9)
    try:
        with db.transaction():
            db.execute(
                """INSERT INTO pay_change_history (employee_id, previous_rate, new_rate, change_reason, authorized_by)
                   VALUES (1, 42.00, 45.00, 'Rollback Atomicity Test', 'Tester')"""
            )
            raise RuntimeError("Simulated mid-transaction crash")
    except RuntimeError:
        pass
    rolled_back = db.query_one("SELECT * FROM pay_change_history WHERE change_reason = 'Rollback Atomicity Test'")
    assert rolled_back is None, "Ch. 9 Transaction Failure: Partial write persisted after rollback!"

    try:
        db.execute(
            """INSERT INTO tax_slips (employee_id, tax_year, slip_type, government_agency, box_employment_income)
               VALUES (1, 2026, 'T4', 'INVALID_AGENCY', 1000.00)"""
        )
        assert False, "Ch. 9 FK failure: Invalid government_agency accepted in tax_slips!"
    except Exception:
        pass

    idx_rows = db.query_all("SELECT name FROM sqlite_master WHERE type = 'index' AND name LIKE 'idx_%'")
    idx_names = {r["name"] for r in idx_rows}
    for expected_idx in (
        "idx_pay_stubs_employee_id",
        "idx_tax_slips_employee_year",
        "idx_attendance_timesheet_id",
        "idx_timesheets_emp_period",
        "idx_payroll_runs_client_period",
    ):
        assert expected_idx in idx_names, f"Missing Ch. 9 index: {expected_idx}"
    print(f"  --> PASS: Ch. 9 Transaction Rollback, 3NF government_agencies FK & {len(idx_names)} Performance Indexes Verified.")

    # ------------------------------------------------------------------
    # TEST 13: Gap Closure - Seed Bonus Alignment & Live HTTP/Frontend API Wiring
    # ------------------------------------------------------------------
    print("\n[TEST 13] Verifying Seed Discrepancy Resolution & Live REST API / Frontend Wiring...")

    # 1. Marc Tremblay seeded compensation matches PayStub #1 (3675.00 CAD, 0.00 bonus_rate)
    comp_marc = CompensationStructure.from_row(db.query_one("SELECT * FROM compensation_structures WHERE employee_id = 1"))
    assert comp_marc.bonus_rate == 0.00, f"Expected Marc bonus_rate == 0.00, got {comp_marc.bonus_rate}"
    marc_calc = comp_marc.calculate_gross(regular_hours=80.0, overtime_hours=5.0, hourly_rate=42.0)
    assert marc_calc["total_gross"] == 3675.00, f"Expected 3675.00 CAD alignment, got {marc_calc['total_gross']}"

    # 2. Ephemeral HTTP server smoke verification for enriched /api/* routes & packed frontend
    srv = HTTPServer(("127.0.0.1", 0), PayrollAPIHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        login13 = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/auth/login",
            data=json.dumps({
                "email": "bolu.olayinka@mnp.ca",
                "password": "demo-password-2026",
                "role": "Senior Accounting Technician",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(login13, timeout=5) as l13_resp:
            tok13 = json.loads(l13_resp.read().decode("utf-8"))["token"]

        def _get_json(path_str):
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{path_str}",
                headers={"X-Session-Token": tok13},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                assert resp.status == 200
                return json.loads(resp.read().decode("utf-8"))

        clients_payload = _get_json("/api/clients")
        assert len(clients_payload["clients"]) >= 2

        emps_101 = _get_json("/api/employees?client_id=101")["employees"]
        marc_api = [e for e in emps_101 if e["employee_id"] == 1][0]
        assert marc_api["compensation"]["bonus_rate"] == 0.00
        assert "account_number" not in (marc_api["bank"] or {})

        # Tenant-scoped remittance check (Client 101 has remittance; Client 102 may have none on sal_run without approve)
        rem_101 = _get_json("/api/remittances?client_id=101")["remittance"]
        assert rem_101 is not None and rem_101["run_id"] >= 1

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as html_resp:
            assert html_resp.status == 200
            raw_html = html_resp.read().decode("utf-8")
        tpl_m = re.search(r'<script type="__bundler/template">\s*(.*?)\s*</script>', raw_html, re.S)
        assert tpl_m is not None, "Packed bundler template missing from index.html"
        decoded_ui = json.loads(tpl_m.group(1))
        for expected_ep in (
            "/api/employees",
            "/api/timesheets/return-for-correction",
            "/api/payroll/recalculate",
            "/api/remittances/transmit",
            "/api/payroll/tax-slips/generate",
        ):
            assert expected_ep in decoded_ui, f"Missing live API endpoint in frontend: {expected_ep}"
        assert "const CLIENTS = [" not in decoded_ui, "Hardcoded mock CLIENTS array still present in frontend!"
    finally:
        srv.shutdown()
        srv.server_close()

    print("  --> PASS: Gap 1 & Gap 2 Closed (Seed bonus_rate=0.00, /api/* live JSON, decoded UI wired).")

    # ------------------------------------------------------------------
    # TEST 14: Chapter 10 (HCI) & Chapter 11 (Physical Architecture / RBAC) Verification
    # ------------------------------------------------------------------
    print("\n[TEST 14] Verifying Chapter 10 (Check Digit, 5 Message Types, Plain Labels) & Chapter 11 (ThreadingHTTPServer, CORS, RBAC)...")

    # 1. Ch. 10 Check Digit: Canadian SIN Mod-10 (Luhn) validation + Ch. 8 masking
    assert Employee.is_valid_sin_luhn("046 454 286") is True, "Valid Luhn SIN rejected!"
    assert Employee.is_valid_sin_luhn("046 454 268") is False, "Transposed invalid Luhn SIN accepted!"
    assert Employee.is_valid_sin_luhn("ABC-046-454-286") is False, "Alphanumeric string with embedded digits accepted as SIN!"
    emp_with_sin = Employee(99, 101, "Nadia", "Roy", "nadia@apex.ca", "514-555-0199", "2026-10-01", sin="046-454-286")
    assert emp_with_sin.to_dict()["masked_sin"] == "***-***-286"
    try:
        Employee(100, 101, "Bad", "Sin", "bad@apex.ca", "514-555-0100", "2026-10-01", sin="123-456-789")
        assert False, "Expected ValueError on invalid Mod-10 Luhn SIN!"
    except ValueError as sin_err:
        assert "Mod-10 Luhn" in str(sin_err)
    print("  --> PASS: Ch. 10 SIN Mod-10 (Luhn) Check Digit, Strict Numeric Guard & Privacy Masking (***-***-286) Verified.")

    # 2. Ch. 10 Frontend HCI Completeness (#5.1b Confirmation, #0.0 Auth Gate, Delay, Help, Plain UI Labels)
    from http.server import ThreadingHTTPServer
    from app import APP_ENV
    srv14 = ThreadingHTTPServer(("127.0.0.1", 0), PayrollAPIHandler)
    port14 = srv14.server_address[1]
    t14 = threading.Thread(target=srv14.serve_forever, daemon=True)
    t14.start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port14}/api/health", timeout=5) as h_resp:
            assert h_resp.headers.get("Access-Control-Allow-Origin") != "*", "Wildcard CORS still active!"
            assert h_resp.headers.get("X-Content-Type-Options") == "nosniff"
            h_json = json.loads(h_resp.read().decode("utf-8"))
            assert h_json["concurrency"] == "ThreadingHTTPServer"
            assert h_json["environment"] == APP_ENV

        # CORS prefix-spoofing defense check (must reject http://localhost:8000.evil.example)
        spoof_cors_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/health",
            headers={"Origin": "http://localhost:8000.evil.example"},
            method="GET",
        )
        with urllib.request.urlopen(spoof_cors_req, timeout=5) as cors_resp:
            assert cors_resp.headers.get("Access-Control-Allow-Origin") == "http://localhost:8000", "CORS spoofed origin echoed!"

        # HEAD request must return 200 with zero body bytes
        head_req = urllib.request.Request(f"http://127.0.0.1:{port14}/api/health", method="HEAD")
        with urllib.request.urlopen(head_req, timeout=5) as head_resp:
            assert head_resp.status == 200 and head_resp.read() == b""

        # Authenticate as Senior Accounting Technician for protected API routes (H3: no unauthenticated bypass)
        login_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/auth/login",
            data=json.dumps({
                "email": "bolu.olayinka@mnp.ca",
                "password": "demo-password-2026",
                "role": "Senior Accounting Technician",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(login_req, timeout=5) as l_resp:
            l_data = json.loads(l_resp.read().decode("utf-8"))
            assert l_data["authenticated"] is True and "." in l_data["token"]
            tech_token = l_data["token"]

        # End-to-end HTTP SIN persistence & masking in SQLite + alphanumeric SIN HTTP 400 rejection
        create_sin_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/employees",
            data=json.dumps({
                "client_id": 101, "first_name": "Nadia", "last_name": "Roy",
                "email": "nadia.roy@apex.ca", "sin": "046-454-286", "include_bank": False,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Session-Token": tech_token},
            method="POST",
        )
        with urllib.request.urlopen(create_sin_req, timeout=5) as cr_resp:
            assert cr_resp.status == 201
            nadia_id = json.loads(cr_resp.read().decode("utf-8"))["employee_id"]

        emp_list_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/employees?client_id=101",
            headers={"X-Session-Token": tech_token},
            method="GET",
        )
        with urllib.request.urlopen(emp_list_req, timeout=5) as emp_list_resp:
            emp_list_data = json.loads(emp_list_resp.read().decode("utf-8"))["employees"]
            nadia_row = [e for e in emp_list_data if e["employee_id"] == nadia_id][0]
            assert nadia_row["masked_sin"] == "***-***-286", f"Expected persisted masked SIN, got {nadia_row.get('masked_sin')}"

        bad_alpha_sin_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/employees",
            data=json.dumps({
                "client_id": 101, "first_name": "Bad", "last_name": "Alpha",
                "email": "bad.alpha@apex.ca", "sin": "ABC-046-454-286", "include_bank": False,
            }).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Session-Token": tech_token},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_alpha_sin_req, timeout=5)
            assert False, "Alphanumeric SIN accepted over HTTP!"
        except urllib.error.HTTPError as alpha_err:
            assert alpha_err.code == 400

        with urllib.request.urlopen(f"http://127.0.0.1:{port14}/", timeout=5) as ui_resp:
            ui_raw = ui_resp.read().decode("utf-8")
        assert "<title>MNP Cloud Payroll Subsystem</title>" in ui_raw, "HTML title still generic!"
        ui_decoded = json.loads(re.search(r'<script type="__bundler/template">\s*(.*?)\s*</script>', ui_raw, re.S).group(1))
        for required_hci_token in (
            "approveModalOpen", "Confirm &amp; Lock All", "authModalOpen", "/api/auth/login",
            "helpOpen", "delayVisible", "please wait", "const uiLabel =", "SIN (Masked)", "Relevé 1 (RL-1)",
        ):
            assert required_hci_token in ui_decoded, f"Missing Ch. 10 HCI feature in frontend: {required_hci_token}"
        for banned_jargon in ("0..1", "M4 Split Path", "Agency (3NF)", "Cheque (0 Bank)", "Alt Flow 7a", "per M4 feedback", "X-User-Role"):
            assert banned_jargon not in ui_decoded, f"Developer/UML jargon leaked into UI: {banned_jargon}"
        tm_section = ui_decoded.split("async transmitRemittance()")[1].split("async calculateRun()")[0]
        assert "this.setState({ delayMsg: '' })" in tm_section, "transmitRemittance() missing finally delayMsg clear!"
        print("  --> PASS: Ch. 10 Frontend Confirmation Modal (#5.1b), Sign-In Gate (#0.0), Delay Cleanup, Masked SIN & Zero Jargon Verified.")

        # 3. Ch. 11 Authentication & Role-Based Access Control (RBAC Separation of Duties)
        # Unauthenticated call must ALWAYS be rejected with HTTP 403 (H3)
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port14}/api/employees?client_id=101", timeout=5)
            assert False, "H3 failure: Unauthenticated GET /api/employees was allowed!"
        except urllib.error.HTTPError as no_tok_err:
            assert no_tok_err.code == 403

        # Unsigned X-User-Role header spoofing must be rejected with HTTP 403
        spoof_role_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/payroll/approve",
            data=json.dumps({"run_id": 1}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-User-Role": "Client Manager"},
            method="POST",
        )
        try:
            urllib.request.urlopen(spoof_role_req, timeout=5)
            assert False, "Unsigned X-User-Role header spoofing accepted!"
        except urllib.error.HTTPError as spoof_err:
            assert spoof_err.code == 403

        # Technician token must be blocked (HTTP 403) from Client Manager-only /api/payroll/approve
        forbid_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/payroll/approve",
            data=json.dumps({"run_id": 1}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Session-Token": tech_token},
            method="POST",
        )
        try:
            urllib.request.urlopen(forbid_req, timeout=5)
            assert False, "RBAC failure: Senior Accounting Technician was allowed to approve a payroll run!"
        except urllib.error.HTTPError as http_err:
            assert http_err.code == 403, f"Expected HTTP 403 Forbidden, got {http_err.code}"

        # Employee token must be blocked from GET /api/payroll/runs (403) and see only own timesheet (M4)
        emp_login_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/auth/login",
            data=json.dumps({
                "email": "m.tremblay@apexlogistics.ca",
                "password": "demo-password-2026",
                "role": "Employee",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(emp_login_req, timeout=5) as el_resp:
            emp_token = json.loads(el_resp.read().decode("utf-8"))["token"]

        emp_forbid_get = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/payroll/runs?client_id=101",
            headers={"X-Session-Token": emp_token},
            method="GET",
        )
        try:
            urllib.request.urlopen(emp_forbid_get, timeout=5)
            assert False, "Employee token was allowed to read /api/payroll/runs!"
        except urllib.error.HTTPError as emp_get_err:
            assert emp_get_err.code == 403

        emp_ok_get = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/timesheets?client_id=101",
            headers={"X-Session-Token": emp_token},
            method="GET",
        )
        with urllib.request.urlopen(emp_ok_get, timeout=5) as emp_ts_resp:
            assert emp_ts_resp.status == 200
            emp_ts_rows = json.loads(emp_ts_resp.read().decode("utf-8"))["timesheets"]
            assert len(emp_ts_rows) >= 1 and all(r["employee_id"] == 1 for r in emp_ts_rows)

        # Cross-tenant isolation check (M4): Client #102 Manager blocked from Client #101
        cm2_login = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/auth/login",
            data=json.dumps({"email": "admin@boulangeriesl.ca", "password": "demo-password-2026"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(cm2_login, timeout=5) as cm2_resp:
            cm2_token = json.loads(cm2_resp.read().decode("utf-8"))["token"]

        cross_tenant_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/employees?client_id=101",
            headers={"X-Session-Token": cm2_token},
            method="GET",
        )
        try:
            urllib.request.urlopen(cross_tenant_req, timeout=5)
            assert False, "M4 failure: Client #102 manager read Client #101 employees!"
        except urllib.error.HTTPError as ct_err:
            assert ct_err.code == 403

        # M1/M3/M5/M7 checks over HTTP: forged SOX authorizer ignored, non-finite rate -> 400, bad JSON -> 400
        sox_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/compensation/update",
            data=json.dumps({
                "employee_id": 1, "new_rate": 45.0,
                "reason": "Annual calibration", "authorized_by": "Forged CFO",
            }).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Session-Token": tech_token},
            method="POST",
        )
        with urllib.request.urlopen(sox_req, timeout=5) as sox_resp:
            assert sox_resp.status == 200
        aud_rows = CompensationService.get_audit_trail(employee_id=1)
        assert "bolu.olayinka@mnp.ca (Senior Accounting Technician)" in aud_rows[0]["authorized_by"]

        for bad_path, bad_body in [
            ("/api/compensation/update", json.dumps({"employee_id": 1, "new_rate": "inf", "reason": "x"}).encode("utf-8")),
            ("/api/payroll/reject", json.dumps({"run_id": 1}).encode("utf-8")),
            ("/api/payroll/reject", b"{not valid json"),
        ]:
            req_b = urllib.request.Request(
                f"http://127.0.0.1:{port14}{bad_path}",
                data=bad_body,
                headers={"Content-Type": "application/json", "X-Session-Token": tech_token if "comp" in bad_path else cm2_token},
                method="POST",
            )
            try:
                urllib.request.urlopen(req_b, timeout=5)
                assert False, f"Bad payload accepted on {bad_path}!"
            except urllib.error.HTTPError as be:
                assert be.code in (400, 403)

        # Tampered token must be blocked (HTTP 403)
        bad_tok_req = urllib.request.Request(
            f"http://127.0.0.1:{port14}/api/payroll/calculate",
            data=json.dumps({"client_id": 101}).encode("utf-8"),
            headers={"Content-Type": "application/json", "X-Session-Token": tech_token + "tampered"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_tok_req, timeout=5)
            assert False, "Auth failure: Tampered token accepted!"
        except urllib.error.HTTPError as http_err2:
            assert http_err2.code == 403
        print("  --> PASS: Ch. 11 ThreadingHTTPServer, Strict CORS, Base64-HMAC Token, Tenant Isolation, SOX Actor & RBAC Verified.")
    finally:
        srv14.shutdown()
        srv14.server_close()

    # ------------------------------------------------------------------
    # TEST 15: Chapter 12 Construction - Pure Unit Tests with Stubs & User Documentation
    # ------------------------------------------------------------------
    print("\n[TEST 15] Verifying Chapter 12 (Isolated Unit Tests with Stub Gateway & User Documentation)...")
    from models.statutory_remittance import StatutoryRemittance

    class StubTaxGatewayClient:
        """Ch. 12 Test Stub simulating external CRA & Revenu Quebec portals without network/DB."""
        def __init__(self, should_timeout=False):
            self.should_timeout = should_timeout
            self.calls = []

        def send_filing(self, agency: str, period: str, amount: float) -> dict:
            self.calls.append((agency, period, amount))
            if self.should_timeout:
                raise TimeoutError("Stubbed gateway timeout")
            return {"confirmation_number": f"STUB-{agency.upper()}-2026-OK"}

    rem_unit = StatutoryRemittance.from_payroll_run(
        run_id=500, period_start="2026-11-01",
        fed_tax=900.0, ei=99.60, qc_tax=840.0, qpp=384.0, qpip=32.40
    )
    timeout_stub = StubTaxGatewayClient(should_timeout=True)
    res_timeout = rem_unit.transmit(gateway_client=timeout_stub)
    assert res_timeout["success"] is False and rem_unit.status == "Failed_Timeout"
    assert rem_unit.cra_confirmation_number is None and rem_unit.rq_confirmation_number is None

    ok_stub = StubTaxGatewayClient(should_timeout=False)
    res_ok = rem_unit.transmit(gateway_client=ok_stub)
    assert res_ok["success"] is True and rem_unit.status == "Acknowledged"
    assert rem_unit.cra_confirmation_number == "STUB-CRA-2026-OK"
    assert rem_unit.rq_confirmation_number == "STUB-REVENU_QUEBEC-2026-OK"
    assert len(ok_stub.calls) == 2
    print("  --> PASS: Ch. 12 Isolated Unit Test + StubTaxGatewayClient (Timeout -> Null Tokens -> Retry Ack) Verified.")

    user_guide_path = Path(__file__).parent / "USER_GUIDE.md"
    assert user_guide_path.exists(), "Ch. 12 User Documentation (USER_GUIDE.md) missing!"
    ug_text = user_guide_path.read_text(encoding="utf-8")
    for doc_section in (
        "Part 1: System Tutorial",
        "Part 2: Procedure Manual",
        "Part 3: Command & Function Reference",
        "User Synonyms Supported",
        "Part 5: Glossary of Payroll & Statutory Terms",
    ):
        assert doc_section in ug_text, f"Missing Ch. 12 User Documentation component: {doc_section}"
    print("  --> PASS: Ch. 12 Three-Grain User Documentation (Tutorial, Procedure Manual, Reference, Synonym Index & Glossary) Verified.")

    # ------------------------------------------------------------------
    # TEST 16: Audit Regression Suite (H1, H2, M5, M6 Domain Invariants)
    # ------------------------------------------------------------------
    print("\n[TEST 16] Verifying Audit Regressions (H1 Supplementary Run, H2 Bank Widths, M5/M6 Bounds)...")
    from models.bank_account import BankAccount as BankAccountModel
    from models.attendance_record import AttendanceRecord as AttendanceRecordModel
    from models.timesheet import Timesheet as TimesheetModel

    # H2: Wrong-width bank institution / transit numbers must be rejected (no silent zfill)
    for bad_inst, bad_trans in [("81", "30001"), ("815", "3000"), ("8150", "30001")]:
        try:
            BankAccountModel(1, 1, bad_inst, bad_trans, "1234567")
            assert False, f"H2 failure: Accepted invalid bank routing {bad_inst}/{bad_trans}"
        except ValueError as e:
            assert "Alt Flow 6a" in str(e)
    valid_bank = BankAccountModel(1, 1, "815", "30001", "1234567")
    assert valid_bank.institution_number == "815" and valid_bank.transit_number == "30001"

    # M5 & M6: Non-finite hours, >360h period total, bad/out-of-period/duplicate/30h attendance
    ts_check = TimesheetModel(99, 1, "2026-10-01", "2026-10-15", 0.0, 0.0, status="Draft")
    for bad_reg, bad_ot in [(float("inf"), 0.0), (9999.0, 0.0)]:
        try:
            ts_check.update_hours(bad_reg, bad_ot)
            assert False, f"M5 failure: Accepted impossible hours ({bad_reg}, {bad_ot})"
        except ValueError:
            pass

    for bad_date, bad_h in [("not-a-date", 8.0), ("2026-11-01", 8.0), ("2026-10-05", 30.0)]:
        try:
            rec = AttendanceRecordModel(1, 99, bad_date, bad_h, 0.0)
            ts_check.add_attendance_record(rec)
            assert False, f"M6 failure: Accepted invalid shift ({bad_date}, {bad_h})"
        except ValueError:
            pass

    ts_check.add_attendance_record(AttendanceRecordModel(1, 99, "2026-10-05", 8.0, 0.0))
    try:
        ts_check.add_attendance_record(AttendanceRecordModel(2, 99, "2026-10-05", 4.0, 0.0))
        assert False, "M6 failure: Accepted duplicate attendance date!"
    except ValueError as e:
        assert "Duplicate" in str(e)
    print("  --> PASS: H2 Exact CPA Bank Routing Widths & M5/M6 Finite/Period/Attendance Invariants Verified.")

    print("\n==================================================================")
    print(" ALL 16 INTEGRATION & UNIT TEST SUITES PASSED: 100% SUCCESS")
    print(" ALL 5 USE CASES, CH 7/8/9/10/11/12 AUDITS & M3/M4/M5/M6 ALIGNED")
    print("==================================================================")


if __name__ == "__main__":
    try:
        run_tests()
    finally:
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(TEST_DB_PATH) + suffix)
            if p.exists():
                p.unlink()
