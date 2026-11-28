# MNP Centralized Cloud-Based Payroll Subsystem
### BTM 495 Working Prototype

**Course:** BTM 495 - Information Systems Design and Implementation  
**Academic Term:** Fall 2026  
**Institution:** John Molson School of Business, Concordia University  
**Professor:** Dr. Amin Ranj Bar  
**Project Team:**  
- Boluwatife Olayinka  
- Muhammed B Sillah  
- Yassine Chatta  
- Motaz Alarefi  
**Repository:** [https://github.com/Boluwatife-made-it/btm495-payroll-subsystem](https://github.com/Boluwatife-made-it/btm495-payroll-subsystem)  

---

## 1. Project Background & Problem Statement

MNP LLP is a national accounting, tax, and business consulting firm that manages external payroll operations for small and medium-sized enterprise (SME) clients across Canada. 

Prior to this system, MNP managed client payroll through standalone spreadsheets: client managers submitted weekly hours via email, accounting technicians manually entered figures into workbooks, and tax calculations were performed manually. This created three major operational bottlenecks:
1. **Spreadsheet Data Entry Errors:** Manual transcription frequently resulted in calculation discrepancies and incorrect direct deposit amounts.
2. **Statutory Penalty Exposure:** The Canada Revenue Agency (CRA) and Revenu Quebec (RQ) mandate monthly remittance filings by the 15th of the following month. Late or inaccurate remittances trigger automatic 10% statutory financial penalties.
3. **Disjointed Systems:** Personnel data, banking coordinates, and historical pay adjustments were stored in separate files with no central audit trail.

To solve this, our team developed a centralized, cloud-ready payroll subsystem that consolidates client records, automates Quebec and Canadian statutory tax calculations, enforces approval workflows, and provides an unalterable audit log.

---

## 2. System Architecture

We built the prototype using a layered architecture to keep presentation, business logic, domain models, and database operations decoupled:

```
┌────────────────────────────────────────────────────────────────────────┐
│                   PRESENTATION & DASHBOARD LAYER                       │
│      Responsive Web Interface (Tailwind CSS / Client Workspace)       │
│   (Multi-Tenant Switcher, 5 Use Case Views, Technician Alert Banners)  │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ HTTP / JSON REST API (CORS Enabled)
┌───────────────────────────────────▼────────────────────────────────────┐
│                       APPLICATION SERVICE LAYER                        │
│   EmployeeService  ·  TimesheetService  ·  CompensationService        │
│          RemittanceService       ·       PayrollService                │
└───────────────────┬───────────────────────────────────┬────────────────┘
                    │ Coordinates Business Rules        │ Queries / Persists
┌───────────────────▼────────────────────┐ ┌────────────▼────────────────┐
│      DOMAIN CLASS MODEL LAYER (9)      │ │  DATA ACCESS MANAGEMENT (DAM)│
│  Client · Employee · BankAccount       │ │  ClientRepository            │
│  JobInformation · Timesheet            │ │  EmployeeRepository          │
│  CompensationStructure                 │ │  TimesheetRepository         │
│  PayChangeHistory                      │ │  CompensationRepository      │
│  StatutoryRemittance                   │ │  RemittanceRepository        │
│  PayrollRun (PayStub, TaxSlip)         │ │  PayrollRepository           │
└───────────────────┬────────────────────┘ └────────────┬────────────────┘
                    │ Hydrates Domain Entities          │ Executes SQL
┌───────────────────▼───────────────────────────────────▼────────────────┐
│                    DUAL-ENGINE PERSISTENCE LAYER                       │
│  Primary: Cloud Supabase PostgreSQL (Managed Cloud Database)           │
│  Fallback: Local SQLite Engine (payroll.db - Auto-initialized)         │
└────────────────────────────────────────────────────────────────────────┘
```

### Architecture Highlights
- **Domain Layer:** 9 object-oriented Python classes matching our structural models 1-to-1, with typed attributes and domain validation methods.
- **Dual Database Engine:** The system connects to our cloud Supabase PostgreSQL instance (`mokqkxhoxalupsqyhcek`), while also including an automatic local SQLite fallback (`payroll.db`) so the application can be evaluated locally without credential configuration.
- **REST Service Layer:** A built-in HTTP server exposing CORS-enabled JSON endpoints for all 5 use cases.

---

## 3. Use Case Traceability Matrix

This matrix demonstrates how our 5 approved use cases map directly to our 9 domain classes, database tables, and business rules:

| Use Case ID | Use Case Name | Primary Actor | Domain Classes | Database Tables | Implemented Business Rules |
|---|---|---|---|---|---|
| **UC1** | Manage Employee Information | Accounting Technician | `Client`, `Employee`, `BankAccount`, `JobInformation` | `clients`, `employees`, `bank_accounts`, `job_information` | Multi-tenant scoping by `client_id`; 3-digit institution and 5-digit transit validation; banking masking (`****5678`). |
| **UC2** | Track Time & Attendance | Client Manager | `Timesheet` | `timesheets` | Status lifecycle (`Draft` -> `Submitted` -> `Approved` -> `Locked`); timesheet modification is blocked once a pay run is approved. |
| **UC3** | Manage Compensation & Earnings | Accounting Technician | `CompensationStructure`, `PayChangeHistory` | `compensation_structures`, `pay_change_history` | 1.5x overtime multiplier; immutable audit trail logging rate changes, dates, reasons, and authorizer. |
| **UC4** | Submit Statutory Remittances | Accounting Technician | `StatutoryRemittance` | `statutory_remittances` | Quebec dual-remittance calculation (CRA vs. RQ); confirmation code tracking; handling for tax gateway timeouts (Alternative Flow 7a). |
| **UC5** | Generate Tax Slips & Approve Payroll | Client Manager & Accounting Technician | `PayrollRun`, `PayStub`, `TaxSlip` | `payroll_runs`, `pay_stubs`, `tax_slips` | Gross-to-net deductions; approval locks period timesheets; rejection captures mandatory reason and notifies technician (Alternative Flow 3a). |

---

## 4. Core Business Rules & System Controls

We implemented four key business rules to reflect the legal, financial, and operational requirements of an accounting firm:

### 1. Multi-Tenant Data Isolation
Because MNP manages payroll for multiple independent client companies, all data queries are strictly scoped by `client_id`. Client managers can only access employee records, timesheets, and pay runs for their own firm. Cross-tenant queries are prevented at the database and service layers.

### 2. Post-Approval Timesheet Lockout
To maintain payroll integrity, work hours cannot be edited after management approval. The moment a `PayrollRun` status is set to `Approved`, all associated `Timesheet` records for that period transition to `Locked`. Attempting to modify hours on a locked timesheet triggers a `PermissionError` preventing data tampering.

### 3. Quebec Dual-Remittance Processing
Quebec operates a separate tax system from the rest of Canada. Employers must remit taxes to two distinct government agencies:
- **Canada Revenue Agency (CRA):** Federal Income Tax and Employment Insurance (EI).
- **Revenu Quebec (RQ):** Quebec Provincial Tax, Quebec Pension Plan (QPP), and Quebec Parental Insurance Plan (QPIP).
Our system calculates both remittances separately and records distinct government transmission tokens (`CRA-CONF-2026-XXXXX` and `RQ-BATCH-2026-QC-XXXXX`). It also accounts for Alternative Flow 7a (tax authority timeout/rejection) by flagging the remittance as pending for technician review.

### 4. Real-Time Rejection Feedback Loop
In our Milestone 2 feedback, Professor Ranj Bar pointed out that payroll rejection should notify the Accounting Technician. We implemented Alternative Flow 3a: if a client manager rejects a pay run, they must enter a mandatory rejection reason. The system updates the status to `Rejected` and immediately generates an alert banner containing the manager name, timestamp, and specific reason so the technician can make the required adjustments.

---

## 5. How to Run the Prototype

Our prototype requires only Python 3 and runs out-of-the-box on Windows, macOS, or Linux with zero third-party package dependencies.

### Option A: 1-Click Launch (Windows)
1. Double-click `run_tests.bat` to run the automated integration tests.
2. Double-click `start.bat` to launch the API server and automatically open the MNP web dashboard in your default browser.

### Option B: Terminal Command Line (Windows, macOS, Linux)
1. **Clone & Navigate:**
```bash
git clone https://github.com/Boluwatife-made-it/btm495-payroll-subsystem.git
cd btm495-payroll-subsystem
```

2. **Run the Verification Tests:**
- On Windows: `python test_prototype.py` (or `py test_prototype.py`)
- On macOS/Linux: `python3 test_prototype.py`

*Expected output:*
```
==================================================================
 STARTING MNP PAYROLL SUBSYSTEM INTEGRATION VERIFICATION
==================================================================
[DB Info] Database successfully initialized and seeded at payroll.db

[TEST 1] Verifying UC1: Tenant Isolation & Employee Retrieval...
  --> PASS: Tenant isolation confirmed. Apex (3 employees), Bakery (1 employee).
  --> PASS: Bank account masking active (****4567).
  --> PASS: UC1 SubFlow 3S.2 confirmed: Employee record updated (514-555-9999, Lead Logistics Coordinator).

[TEST 2] Verifying UC2: Timesheet Submission & Post-Approval Lockout...
  --> PASS: Post-approval tampering blocked: 'Tampering prevented: Cannot modify hours on a locked timesheet.'
  --> PASS: Timesheet #3 active with status 'Submitted'.

[TEST 3] Verifying UC3: Wage Modification & SOX Audit Logging...
  --> PASS: Hourly rate updated: 24.00 -> 28.00 CAD.
  --> PASS: SOX Audit badge verified: 'Rate updated from 24.00 CAD to 28.00 CAD on 2026-11-07 by Bolu Olayinka - Senior Accounting Technician: 'Completed Heavy Equipment Operating Certification''

[TEST 4] Verifying UC4: Quebec Dual Remittance & Gateway Tokens...
  --> PASS: CRA Federal Confirmation: CRA-CONF-2026-XXXXX-OK
  --> PASS: Revenu Quebec Confirmation: RQ-BATCH-2026-QC-XXXXX
  --> PASS: UC4 Alternate Flow 7a Handled: 'ALERT (UC4 Alt Flow 7a): Tax Authority Gateway timeout. Remittance flagged as Pending for Accounting Technician retry.'

[TEST 5] Verifying UC5: Approval Workflow & UC5 Rejection Feedback Loop...
  --> PASS: UC5 Alternate Flow 3a Alert Banner generated for Technician:
            'ALERT (UC5 Alt Flow 3a): Sarah Jenkins (Client Manager) rejected Pay Run #1. Reason: 'Discrepancy: Jean Beliveau unpaid leave counted as regular hours.'. Please revise hours and resubmit.'
  --> PASS: Chapter 6 Transition Guard blocked direct approval from 'Rejected': 'Invalid transition: Cannot approve payroll run in 'Rejected' status. Must be 'Pending_Approval'.'
  --> PASS: Payroll Run #1 resubmitted: status transitioned to 'Pending_Approval'.
  --> PASS: Payroll Run #1 Approved.
  --> PASS: Timesheet #3 locked via domain operation Timesheet.lock() during run approval.
  --> PASS: Chapter 6 Transition Guard blocked duplicate approval on 'Approved' run: 'Invalid transition: Cannot approve payroll run in 'Approved' status. Must be 'Pending_Approval'.'
  --> PASS: Itemized Pay Stubs generated for Marc Tremblay (Net: 2293.19 CAD).

[TEST 5b] Verifying UC5: Annual T4 & Releve 1 Tax Slip Generation...
  --> PASS: T4 Slip verified for Marc Tremblay (Employment Income: 3675.0 CAD).
  --> PASS: Releve 1 Slip verified for Marc Tremblay (QPIP: 18.01 CAD).
  --> PASS: UC5 Defensive Rule confirmed: Unapproved run blocked tax slip generation: 'Cannot generate tax slips: Payroll runs #999 (Pending_Approval) are not finalized. All pay runs for tax year 2026 must be Approved.'

[TEST 6] Verifying Domain Integrity: Draft Timesheet Exclusion & Salaried Pay Calculation...
  --> PASS: Chapter 6 Guard Verified: Draft timesheets excluded from pay run: 'No submitted timesheets found for Client #102 for period 2026-10-01 to 2026-10-15.'
  --> PASS: Timesheet #4 submitted and processed in Pay Run #1000.
  --> PASS: Chapter 7 Traceability Verified: Salaried employee Henri Richard earned 3000.0 CAD (78000/26), not 0 CAD.

[TEST 7] Verifying Explicit Transition Guards on Timesheet & PayrollRun...
  --> PASS: Timesheet transition guard blocked lock() from 'Draft': 'Invalid transition: Cannot lock timesheet in 'Draft' status. Only 'Submitted' or 'Approved' timesheets can be locked.'
  --> PASS: Timesheet transition guard blocked approve() from 'Draft': 'Invalid transition: Cannot approve timesheet in 'Draft' status. Only 'Submitted' timesheets can be approved.'
  --> PASS: Timesheet transition guard blocked submit() from 'Submitted': 'Invalid transition: Cannot submit timesheet in 'Submitted' status. Only 'Draft' timesheets can be submitted.'
  --> PASS: PayrollRun transition guard blocked approve() from 'Draft': 'Invalid transition: Cannot approve payroll run in 'Draft' status. Must be 'Pending_Approval'.'
  --> PASS: PayrollRun transition guard blocked reject() from 'Draft': 'Invalid transition: Cannot reject payroll run in 'Draft' status. Must be 'Pending_Approval'.'

[TEST 8] Verifying Data Access Management (DAM) Repositories & Domain Object Passing...
  --> PASS: ClientRepository returned 2 client aggregates for presentation layer.
  --> PASS: Chapter 7 E.1 Verified: Onboarded employee #6 by passing 4 domain objects directly.
  --> PASS: TimesheetRepository encapsulated SQL queries (3 timesheets returned).
  --> PASS: PayrollRepository encapsulated SQL queries (2 pay runs returned).

[TEST 9] Verifying Chapter 8: Contracts, Invariants, Information Hiding & Functional Cohesion...
  --> PASS: Precondition guard blocked negative wage rate: 'Precondition violation: New wage rate must be strictly greater than 0, got -10.0.'
  --> PASS: Precondition guard blocked blank wage justification: 'Precondition violation: A valid business justification reason is required for wage adjustments.'
  --> PASS: Derived Attribute Optimization confirmed: 104,000 base salary -> 50.0 CAD/hr.
  --> PASS: Precondition guard blocked negative hours in Timesheet: 'Precondition violation: Hours cannot be negative (regular=-20.0, overtime=5.0).'
  --> PASS: Derived Attribute Optimization confirmed: 40.0 reg + 7.5 ot -> 47.5 total hours.
  --> PASS: Chapter 8 Information Hiding Verified: Raw bank account omitted from public serialization; masked string preserved (****4321).
  --> PASS: Functional Method Cohesion verified: reject_run invoked without control flags.
  --> PASS: Functional Method Cohesion verified: approve_run invoked directly without control flags.

[TEST 10] Verifying Milestone 3 Feedback Structural Fixes...
  --> PASS: Fix 1 Verified: TaxSlip explicitly associates with GovernmentAgency (T4 -> CRA, RL-1 -> RQ).
  --> PASS: Fix 2a Verified: Timesheet ◆-> AttendanceRecord Whole-Part composition enforced. Tampering locked: 'Tampering prevented: Cannot add attendance records to a locked timesheet.'
  --> PASS: Fix 2b Verified: PayrollRun ◆-> PayStub Whole-Part composition lifecycle enforced.
  --> PASS: Fix 3 Verified: Employee 1 <-> 0..1 BankAccount optionality verified for new hire (ID #7).

==================================================================
 ALL INTEGRATION TESTS PASSED: 100% SUCCESS
 ALL 5 USE CASES, DOMAIN REFACTORS, CH 8 CONTRACTS & M3 FIXES VERIFIED
==================================================================
```

### 3. Start the REST API & Web Dashboard
To start the backend API server and interactive UI dashboard:
```bash
python3 app.py
```

*Console output:*
```
============================================================
 MNP Payroll Subsystem Prototype REST API Server
 Web Dashboard: http://localhost:8000
 API Health:    http://localhost:8000/api/health
 Dual-mode: SQLite (payroll.db) + Supabase Cloud Engine
============================================================
```

Opening `http://localhost:8000` in any web browser loads the interactive MNP Cloud Payroll Subsystem dashboard. The dashboard can also be viewed offline by double-clicking `frontend/index.html`.

---

## 6. REST API Endpoints

The API provides JSON endpoints for frontend integration and external services:

| Method | Endpoint | Use Case | Purpose |
|---|---|---|---|
| `GET` | `/api/health` | System | Healthcheck confirmation |
| `GET` | `/api/clients` | System | Returns client list for the multi-tenant dropdown |
| `GET` | `/api/employees?client_id=101` | UC1 | Returns employees with masked banking details |
| `POST` | `/api/employees` | UC1 | Onboards a new employee, bank account, and job record (SubFlow 3S.1) |
| `POST` | `/api/employees/update` | UC1 | Updates existing employee, bank, and job placement (SubFlow 3S.2) |
| `GET` | `/api/timesheets?client_id=101` | UC2 | Returns period timesheets with status indicators |
| `POST` | `/api/timesheets/submit` | UC2 | Submits timesheet for review |
| `POST` | `/api/timesheets/update` | UC2 | Updates hours (enforces lockout rule) |
| `POST` | `/api/compensation/update` | UC3 | Updates wage rate and creates audit entry |
| `GET` | `/api/compensation/audit?client_id=101` | UC3 | Returns wage adjustment audit trail |
| `GET` | `/api/remittances?run_id=1` | UC4 | Returns Quebec dual remittance breakdown |
| `POST` | `/api/remittances/transmit` | UC4 | Dispatches remittance to CRA and RQ gateways |
| `GET` | `/api/payroll/runs?client_id=101` | UC5 | Returns payroll runs and current approval statuses |
| `POST` | `/api/payroll/calculate` | UC5 | Calculates gross-to-net pay run in `Pending_Approval` |
| `POST` | `/api/payroll/approve` | UC5 | Approves run and locks all associated timesheets |
| `POST` | `/api/payroll/reject` | UC5 | Rejects run and generates technician alert banner |
| `POST` | `/api/payroll/resubmit` | UC5 | Resubmits rejected run back to `Pending_Approval` |
| `GET` | `/api/payroll/stubs?run_id=1` | UC5 | Returns itemized employee pay stubs |
| `GET` | `/api/payroll/tax-slips?client_id=101&tax_year=2026` | UC5 | Returns annual T4 and Releve 1 tax slips |
| `POST` | `/api/payroll/tax-slips/generate` | UC5 | Verifies finalized pay runs and generates T4 and Releve 1 slips |

---

## 7. Project File Structure

```
btm495-payroll-subsystem/
├── app.py                      ──▶ REST API Server (Python standard library HTTP server)
├── test_prototype.py           ──▶ Integration test suite verifying UC1 through UC5
├── README.md                   ──▶ System documentation & traceability matrix
├── .env.example                ──▶ Supabase cloud configuration template
├── database/
│   ├── db.py                   ──▶ Dual-engine database connection manager
│   ├── schema.sql              ──▶ DDL script for all 11 tables and constraints
│   ├── seed.sql                ──▶ Montreal and Quebec test scenarios
│   └── payroll.db              ──▶ Local SQLite database file (auto-generated)
├── models/
│   ├── __init__.py             ──▶ Exports all core domain classes
│   ├── client.py               ──▶ UC1: Client domain class
│   ├── employee.py             ──▶ UC1: Employee domain class (supports 0..1 BankAccount)
│   ├── bank_account.py         ──▶ UC1: BankAccount domain class (information hiding)
│   ├── job_information.py      ──▶ UC1: JobInformation domain class
│   ├── timesheet.py            ──▶ UC2: Timesheet domain class (Whole in Whole-Part Composition)
│   ├── attendance_record.py    ──▶ UC2: AttendanceRecord domain class (Part in Whole-Part Composition)
│   ├── compensation_structure.py ──▶ UC3: CompensationStructure domain class
│   ├── pay_change_history.py   ──▶ UC3: PayChangeHistory domain class
│   ├── statutory_remittance.py ──▶ UC4: StatutoryRemittance domain class
│   ├── government_agency.py    ──▶ UC4/UC5: GovernmentAgency domain class (CRA & RQ)
│   └── payroll_run.py          ──▶ UC5: PayrollRun, PayStub, and TaxSlip domain classes
├── repositories/
│   ├── __init__.py             ──▶ Exports Data Access Management (DAM) classes
│   ├── client_repository.py    ──▶ Client SQL persistence
│   ├── employee_repository.py  ──▶ Employee, Bank, and Job aggregate persistence
│   ├── timesheet_repository.py ──▶ Timesheet queries and lifecycle updates
│   ├── compensation_repository.py ──▶ SOX audit trail and rate persistence
│   ├── remittance_repository.py──▶ Dual-remittance gateway persistence
│   └── payroll_repository.py   ──▶ Pay runs, stubs, and tax slips persistence
└── services/
    ├── __init__.py             ──▶ Exports service orchestrators
    ├── employee_service.py     ──▶ UC1 Service
    ├── timesheet_service.py    ──▶ UC2 Service
    ├── compensation_service.py ──▶ UC3 Service
    ├── remittance_service.py   ──▶ UC4 Service
    └── payroll_service.py      ──▶ UC5 Service
```

---

## 8. Continuous Refactoring & Design Audit Log

To ensure our implementation aligns with textbook software engineering principles and the behavioral/structural modeling rules taught in BTM 495 (Chapters 6 and 7), our team conducted a comprehensive design audit and executed the following refactors:

### Sprint Update: 2026-11-01 15:30 EDT  -  Domain Model Integrity & State Machine Refactor (Phase 1: Core Domain)

| Area / Component | Finding / Violation | BTM 495 Principle | Architectural Fix | Why We Made This Change |
|---|---|---|---|---|
| `services/payroll_service.py` | Draft timesheets were queried and processed into gross pay calculations. | **Chapter 6 (Behavioral Modeling)  -  Guard Conditions:** Guard conditions must govern transitions and data entry into subsequent lifecycle states. | Added `AND t.status = 'Submitted'` filter to `calculate_new_run()`. Added automated test verifying `Draft` timesheets throw `ValueError`. | Prevents unreviewed or incomplete hours from generating unauthorized payouts or CRA/RQ remittance liabilities. |
| `services/payroll_service.py` | Salaried staff pay computed to 0 CAD because calculation only evaluated `hourly_rate * hours`. | **Chapter 7 (Moving on to Design)  -  Balancing Analysis Models & Attribute Traceability:** Analysis attributes (`base_salary`) must trace into concrete design operations. | Implemented bi-weekly annualized pay computation `round(base_salary / 26.0, 2)` when `hourly_rate == 0.0`. | Ensures management and salaried professionals are compensated correctly based on annual compensation terms. |
| `models/payroll_run.py` & `models/timesheet.py` | State models lacked transition guards (`approve()` was callable on `Approved` or `Rejected` runs; `lock()` was callable on `Draft` timesheets). | **Chapter 6 (Behavioral Modeling)  -  State Machine Lifecycle (Only Drawn Transitions):** Systems must only permit state transitions explicitly modeled in the behavioral state machine. | Defined explicit `VALID_TRANSITIONS` maps and state guards on domain methods. Blocked duplicate approvals, disallowed direct approvals from `Rejected` without resubmission, and added `resubmit_for_approval()`. | Prevents black holes, miracles, and illegal lifecycle states. Guarantees immutable terminal approval states. |
| `services/payroll_service.py` | Timesheets were locked via raw SQL (`UPDATE timesheets SET status = 'Locked'`), bypassing the domain layer. | **Chapter 7 (Moving on to Design)  -  Balancing Structural & Behavioral Models (Transitions Tie to Operations):** State changes must be driven by operations defined in the domain class. | Replaced raw SQL update with domain object hydration. The service now invokes `PayrollRun.approve(associated_timesheets=timesheet_objs)`, which calls `Timesheet.lock()` directly on each domain object before saving. | Preserves object encapsulation and adheres to the Three-Tier Architecture, ensuring business logic remains in domain models rather than leaking into raw SQL scripts. |

#### Automated Verification
- **Test Suite:** `test_prototype.py` updated with TEST 6 (Draft timesheet exclusion and salaried pay calculation) and TEST 7 (Domain state transition guards).
- **Result:** 7 integration test suites passing with 100% success rate.

### Sprint Update: 2026-11-01 16:30 EDT  -  Domain Cohesion & Factoring Refactor (Phase 2: Domain Cohesion & Factoring)

| Area / Component | Finding / Violation | BTM 495 Principle | Architectural Fix | Why We Made This Change |
|---|---|---|---|---|
| `services/payroll_service.py` & `models/payroll_run.py` | 120-line god method in `calculate_new_run()` handled querying, tax calculations, deduction aggregations, and multi-table insertions. | **Chapter 7 (Moving on to Design)  -  Method Cohesion:** A method should carry out a single, cohesive responsibility. Long multi-responsibility methods create high cognitive load and tight coupling. | Decomposed calculation pipeline: delegated gross/deductions math to `PayStub.calculate()`, aggregation to `PayrollRun.add_stub()`, and dual-remittance compilation to `StatutoryRemittance.from_payroll_run()`. | Dramatically improves maintainability and enables unit testing of tax logic without requiring database or HTTP mocks. |
| `services/payroll_service.py` & `models/statutory_remittance.py` | Business tax formulas and CRA/RQ remittance splits were hardcoded in the application service, leaving domain classes anemic. | **Chapter 5 (Structural Modeling) & Chapter 7 (Design)  -  Information Hiding & Cohesion (Knowing & Doing Together):** Classes should encapsulate both the data they hold and the operations that compute upon that data. | Transferred statutory deduction rules (federal tax, Quebec tax, EI, QPP, QPIP) into domain methods (`PayStub.calculate`, `StatutoryRemittance.from_payroll_run`). | Eliminates redundant logic, cures the Anemic Domain Model anti-pattern, and establishes a single source of truth for statutory payroll rules. |
| All `models/*.py` & `services/*.py` | Manual row-to-dictionary unpacking was duplicated across 8 distinct service methods. | **Chapter 7 (Moving on to Design)  -  Factoring & Reusability:** Repetitive structural logic should be factored into reusable class-level constructors. | Added `@classmethod from_row(cls, row: dict)` factory methods on `Employee`, `BankAccount`, `JobInformation`, `Timesheet`, `PayrollRun`, `PayStub`, `TaxSlip`, and `StatutoryRemittance`. | Drastically reduces code duplication. Adding or altering database columns now requires updating one domain model method rather than multiple service routines. |
| `models/employee.py` & `services/*.py` | String concatenation `f"{first_name} {last_name}"` was rebuilt ad-hoc in 6 different services. | **Chapter 5 (Structural Modeling)  -  Class Cohesion:** An entity class should own all operations that derive from its direct attributes. | Added `Employee.format_full_name(first_name, last_name)` static helper and `Employee.get_full_name()` instance method; updated all service modules to call the domain method. | Guarantees consistent name formatting across pay stubs, T4/Releve 1 tax slips, SOX audit trails, and timesheets. |

#### Automated Verification
- **Test Suite:** `test_prototype.py` verified across all 7 test suites, confirming full backward compatibility and zero regressions across all 5 use cases.
- **Result:** 7 integration test suites passing with 100% success rate.

### Sprint Update: 2026-11-01 16:55 EDT  -  Data Access Management (DAM) Layer & Domain Object Parameter Refactor (Phase 2: Architecture & Coupling)

| Area / Component | Finding / Violation | BTM 495 Principle | Architectural Fix | Why We Made This Change |
|---|---|---|---|---|
| `app.py:78` & all `services/*.py` | Services and HTTP route handlers wrote raw SQL queries directly, bypassing data management separation. | **Chapter 7 (Moving on to Design)  -  Layer Separation & Data Access Management (DAM) Classes:** Presentation tier interacts with services; services coordinate business logic; DAM/Repository classes encapsulate SQL and return domain objects. | Created 6 dedicated repository classes under `repositories/` (`ClientRepository`, `EmployeeRepository`, `TimesheetRepository`, `CompensationRepository`, `RemittanceRepository`, `PayrollRepository`). Eliminated direct SQL calls from `app.py` and application services. | Enforces strict multi-tier separation. Changes to database queries or schema engines can now be made entirely within the data layer without impacting business rules or REST controllers. |
| `services/employee_service.py` & `app.py:149-165` | Long 15-scalar parameter list across 4 distinct classes (`Employee`, `BankAccount`, `JobInformation`, `CompensationStructure`), with business defaults defined in the HTTP routing layer. | **Chapter 7 (Moving on to Design)  -  Coupling & Method Signatures (Pass the Object, Not its Attributes):** Methods should accept domain objects or cohesive parameter bundles rather than long lists of primitive scalar attributes. | Refactored `EmployeeService.create_employee()` to accept domain objects directly (`employee`, `bank_account`, `job_information`, `compensation`). Relocated business defaults from `app.py` into the service/domain layer. | Reduces data coupling, prevents signature explosion, and ensures business defaults remain encapsulated within the domain tier rather than leaking into HTTP handlers. |

#### Automated Verification
- **Test Suite:** `test_prototype.py` updated with TEST 8 (DAM repository encapsulation and 4-object domain passing).
- **Result:** All 8 integration test suites passing with 100% success rate.

---

## 9. Chapter 8 (Class and Method Design) Architecture Review and Alignment

Following the design criteria, object design activities, and formal specification techniques established by Dennis, Wixom, and Tegarden (Chapter 8: Class and Method Design), our team conducted an in-depth architecture review of the MNP Payroll Subsystem prototype. We executed safe, targeted refinements across the domain and service layers to ensure strict textbook compliance prior to Milestone 4 and Milestone 5 submissions.

### 9.1 Coupling Analysis and Optimization

Coupling measures the degree of interdependence between classes. Chapter 8 establishes two primary dimensions of coupling: Interaction Coupling (message passing between objects) and Inheritance Coupling (super/subclass hierarchies).

1. **Elimination of Control Coupling in Application Services:**
   - **Problem:** `PayrollService.process_approval` previously accepted a boolean flag parameter (`approve: bool`) that steered the internal branching logic of the method. In Chapter 8 (Slide 12), passing control flags introduces Control Coupling and its method-side counterpart, Logical Cohesion.
   - **Refactoring:** We factored the service into two dedicated, functionally cohesive operations: `PayrollService.approve_run(run_id: int)` and `PayrollService.reject_run(run_id: int, reason: str, rejected_by: str)`. Each method performs a single problem-related task and depends solely on Data Coupling. The original `process_approval` is retained as a backward-compatible adapter delegating to the appropriate functional method.
2. **Strict Law of Demeter Compliance ("Talk Only to Friends"):**
   - Chapter 8 (Slide 11) dictates that an object should only send messages to: (1) itself, (2) objects in its own attributes, (3) objects passed in as method parameters, (4) objects created within the method, or (5) global variables.
   - In `PayrollRun.approve(associated_timesheets=timesheet_objs)`, the pay run iterates across timesheets passed as parameters (Rule 3) and executes `ts.lock()`. The application service does not navigate deep object graphs (avoiding Demeter violations such as `run.getClient().getEmployees()[0].getTimesheets()`), but instead coordinates operations through explicit service and repository access paths.
   - In `JobInformation.update_hourly_rate`, the method instantiates a new `PayChangeHistory` audit record (Rule 4) and returns it directly to the caller.
3. **Inheritance Coupling and Simplification:**
   - In accordance with Chapter 8 (Slides 7-8 and 10), inheritance should only model strict generalization/specialization with complete substitutability, as improper inheritance creates maintenance risks and inheritance conflicts.
   - Our subsystem adopts composition over inheritance across all 9 domain entities. For instance, `JobInformation`, `BankAccount`, and `CompensationStructure` relate to `Employee` through composition rather than inheritance, avoiding the common structural error of subclassing for attribute reuse.

### 9.2 Cohesion Analysis and Optimization

Cohesion represents the single-mindedness of a class or method.

1. **Method Cohesion (Functional Cohesion):**
   - Chapter 8 ranks method cohesion from Functional (best) down to Coincidental (worst).
   - All domain operations exhibit pure Functional Cohesion:
     - `Timesheet.calculate_total_hours()` executes one calculation: summing regular and overtime hours.
     - `Timesheet.lock()` performs one lifecycle transition: moving submitted/approved timesheets to locked status.
     - `PayStub.calculate()` encapsulates the single task of computing gross pay and Quebec/Canadian statutory deductions from employee rate and duration inputs.
     - `BankAccount.validate_routing()` evaluates 3-digit institution and 5-digit transit compliance.
2. **Class Cohesion (Ideal Class Cohesion):**
   - Chapter 8 (Slide 15) categorizes class cohesion into Ideal, Mixed-Role, Mixed-Domain, and Mixed-Instance.
   - The MNP subsystem achieves Ideal Class Cohesion across all domain models:
     - **Zero Mixed-Domain Classes:** Problem domain models (`Employee`, `PayrollRun`, `Timesheet`, etc.) contain zero UI rendering logic, zero HTTP request parsing, and zero database query strings. Presentation resides entirely in `frontend/` and `app.py`, while persistence is fully encapsulated in `repositories/`.
     - **Zero Mixed-Role Classes:** Each class models one clear organizational concept. `Client` models employer tenancy; `JobInformation` models placement and base wage; `CompensationStructure` models frequency and overtime rules; `PayChangeHistory` models the SOX compliance audit trail.
     - **Zero Mixed-Instance Classes:** No class represents two distinct entity types. Supporting artifacts (`PayStub` and `TaxSlip`) are factored into dedicated classes rather than merged into `PayrollRun`.

### 9.3 Connascence and Encapsulation Boundaries

Connascence defines the degree of interdependence where a change in one software component necessitates a change in another. Chapter 8 (Slide 16) defines the foundational boundary rule: **maximize connascence within an encapsulation boundary; minimize connascence across boundaries.**

1. **Minimizing Convention Connascence:**
   - Convention connascence occurs when distinct modules must agree on arbitrary values (such as lifecycle status strings). When status strings are hardcoded across multiple files, renaming a status risks silent runtime failures.
   - We introduced explicit class constants on domain models to minimize cross-boundary convention connascence:
     - `Timesheet.STATUS_DRAFT = "Draft"`, `STATUS_SUBMITTED = "Submitted"`, `STATUS_APPROVED = "Approved"`, `STATUS_LOCKED = "Locked"`.
     - `PayrollRun.STATUS_DRAFT = "Draft"`, `STATUS_PENDING = "Pending_Approval"`, `STATUS_APPROVED = "Approved"`, `STATUS_REJECTED = "Rejected"`.
     - `StatutoryRemittance.STATUS_CALCULATED = "Calculated"`, `STATUS_SUBMITTED = "Submitted"`, `STATUS_ACKNOWLEDGED = "Acknowledged"`, `STATUS_FAILED_TIMEOUT = "Failed_Timeout"`.
2. **Minimizing Position Connascence:**
   - Position connascence arises when parameter order must be preserved exactly across method calls.
   - By structuring `EmployeeService.create_employee` to accept domain objects (`employee`, `bank_account`, `job_information`, `compensation`) rather than 15 sequential primitive arguments, parameter order dependencies are eliminated across layer boundaries.
3. **Strict Information Hiding (Encapsulation):**
   - Following the Smalltalk default principle highlighted in Chapter 8 (Slide 19), attributes are protected and internal representations are shielded from external callers.
   - We refactored `BankAccount.to_dict()` to strictly omit raw `account_number` from public dictionary representations, exposing only the cryptographically masked string (`masked_account: ****4567`). Raw account digits remain accessible only to internal persistence routines, safeguarding sensitive financial data under Canadian PIPEDA standards.

### 9.4 Constraints, Contracts, and Method Specifications

Chapter 8 (Part F, Slides 25-28) formalizes software documentation through contracts and constraints: Preconditions, Postconditions, and Class Invariants. Every public domain method in the MNP subsystem is now governed by explicit contract specifications and defensive assertion checks:

| Class | Method | Preconditions | Postconditions | Class Invariants |
|---|---|---|---|---|
| `JobInformation` | `update_hourly_rate(new_rate, reason, authorized_by)` | `new_rate > 0.0`; `reason` is non-empty; `authorized_by` is non-empty. | `self.hourly_rate` updated; `base_salary` adjusted proportionally if salaried; returns newly created `PayChangeHistory` audit record. | `hourly_rate >= 0.0`; `base_salary >= 0.0`; `employment_type in VALID_TYPES`. |
| `Timesheet` | `update_hours(regular_hours, overtime_hours)` | `self.status != 'Locked'`; `regular_hours >= 0.0`; `overtime_hours >= 0.0`. | `self.regular_hours` and `self.overtime_hours` updated to rounded values; returns `True`. | `regular_hours >= 0.0`; `overtime_hours >= 0.0`; `vacation_days >= 0`; `sick_days >= 0`; `status in VALID_STATUSES`. |
| `Timesheet` | `submit()` | `self.status != 'Locked'`; `self.status == 'Draft'`. | `self.status == 'Submitted'`; returns `True`. | Status lifecycle progression matches `VALID_TRANSITIONS`. |
| `Timesheet` | `approve()` | `self.status != 'Locked'`; `self.status == 'Submitted'`. | `self.status == 'Approved'`; returns `True`. | Status lifecycle progression matches `VALID_TRANSITIONS`. |
| `Timesheet` | `lock()` | `self.status in {'Submitted', 'Approved', 'Locked'}`. | `self.status == 'Locked'`; returns `True`. | Terminal state; no transitions allowed out of `Locked`. |
| `PayrollRun` | `approve(associated_timesheets)` | `self.approval_status == 'Pending_Approval'`. | `self.approval_status == 'Approved'`; `approved_at` timestamp set; all associated timesheets transition to `Locked`. | `total_gross >= 0.0`; `total_deductions >= 0.0`; `total_net >= 0.0`; `approval_status in VALID_STATUSES`. |
| `PayrollRun` | `reject(reason, rejected_by)` | `self.approval_status == 'Pending_Approval'`; `reason` is non-empty string. | `self.approval_status == 'Rejected'`; `self.rejection_reason` recorded; alert payload dictionary returned for technician banner. | Status lifecycle progression matches `VALID_TRANSITIONS`. |
| `PayStub` | `calculate(...)` | `regular_hours >= 0.0`; `overtime_hours >= 0.0`; `hourly_rate >= 0.0`; `base_salary >= 0.0`; `overtime_multiplier >= 1.0`. | Returns initialized `PayStub` where `gross = regular + overtime`, `deductions = fed + ei + qc + qpp + qpip`, and `net = gross - deductions`. | `gross_pay >= 0.0`; `total_deductions >= 0.0`; `net_pay == round(gross_pay - total_deductions, 2)`. |
| `StatutoryRemittance` | `transmit(simulate_timeout)` | `self.status in {'Calculated', 'Failed_Timeout'}`. | If `simulate_timeout` is True, `status == 'Failed_Timeout'`; otherwise `status == 'Acknowledged'` with valid CRA and RQ tokens. | `cra_total_remitted >= 0.0`; `rq_total_remitted >= 0.0`; `status in VALID_STATUSES`. |

### 9.5 Object Design Optimizations

Chapter 8 (Slide 23, Part E.5) details six design optimization moves to balance understandability and computational efficiency:

1. **Derived and Cached Attributes (Optimization Move 5):**
   - **Payroll Run Totals:** Rather than re-querying and re-summing all pay stubs each time a run summary is requested, `PayrollRun.add_stub(stub)` incrementally maintains `total_gross`, `total_deductions`, and `total_net`.
   - **Timesheet Total Duration:** `Timesheet.calculate_total_hours()` computes total duration on demand (`round(regular_hours + overtime_hours, 2)`), preventing data anomalies where a stored total drifts from its component values.
   - **Salaried Effective Hourly Rate:** `JobInformation.get_effective_hourly_rate()` computes an employee's annualized hourly equivalent (`round(base_salary / 2080.0, 2)`) on the fly, avoiding duplicate rate attributes in the database.
   - **Remittance Summaries:** `StatutoryRemittance` caches `cra_total_remitted` and `rq_total_remitted` as derived totals upon instantiation.
2. **Access Path Review (Optimization Move 1):**
   - Multi-table lookups for employee profiles previously required multiple queries. `EmployeeRepository.get_employees_by_client` combines `employees`, `bank_accounts`, and `job_information` via single-path SQL joins, hydrating domain bundles in a single access operation.
3. **Direct and Indirect Fan-Out Minimization (Optimization Move 3):**
   - Fan-out measures the number of messages sent by a method (direct) or its callees (indirect).
   - In `PayrollService.calculate_new_run`, fan-out is minimized by delegating distinct responsibilities to specialized collaborators: `TimesheetRepository` queries submitted records, `PayStub.calculate` handles mathematics, `PayrollRun.add_stub` updates totals, and `StatutoryRemittance.from_payroll_run` prepares the tax split. Each collaborator has single-direction message flows.

### 9.6 Summary of Chapter 8 Codebase Changes

| File / Component | Chapter 8 Dimension | Prior State | Refactored State | Engineering Benefit |
|---|---|---|---|---|
| `models/bank_account.py` | Information Hiding & Encapsulation | `to_dict()` returned plain `account_number: 1234567` alongside masked string. | Removed raw `account_number` from `to_dict()`; exposed only `masked_account: ****4567`. Added routing invariants. | Eliminates confidential account number leaks; enforces Canadian banking formatting invariants. |
| `models/job_information.py` | Contracts & Preconditions | `update_hourly_rate` accepted negative numbers and blank strings. | Added defensive precondition assertions rejecting `new_rate <= 0`, blank `reason`, and blank `authorized_by`. | Prevents invalid wage configurations and ensures compliance with SOX audit trail mandates. |
| `models/timesheet.py` | Convention Connascence & Invariants | Raw status strings used across methods; no non-negative hours verification in `update_hours`. | Defined explicit class status constants (`STATUS_DRAFT`, etc.); added non-negative preconditions and class invariants. | Eliminates typographical connascence errors; prevents negative work durations. |
| `models/payroll_run.py` | Contracts & Derived Attributes | Running totals and status strings were untyped; contracts lacked formal documentation. | Added class status constants; documented formal method contracts for `approve()`, `reject()`, and `calculate()`. | Guarantees clear pre/postconditions and explicit lifecycle state transitions. |
| `models/statutory_remittance.py` | Convention Connascence & Contracts | Status strings untyped; transmission pre/postconditions undocumented. | Added status constants (`STATUS_CALCULATED`, etc.) and formal method specifications for dual-gateway transmission. | Clarifies CRA/RQ dual remittance protocols and timeout fallback mechanics. |
| `services/payroll_service.py` | Interaction Coupling & Method Cohesion | `process_approval` accepted control flag (`approve: bool`), exhibiting Control Coupling and Logical Cohesion. | Factored into `approve_run()` and `reject_run()` with pure Data Coupling and Functional Cohesion. Retained adapter for compatibility. | Simplifies unit testing, removes control parameter flags, and aligns with high cohesion principles. |
| `test_prototype.py` | Automated Verification | Test suite had 8 integration tests covering Use Cases 1-5 and Chapter 6/7 refactors. | Added TEST 9 verifying Chapter 8 contracts, negative wage guards, Demeter compliance, and information hiding. | Provides 100% automated test coverage validating Chapter 8 architectural rules. |

---

## 10. Milestone 3 Professor Feedback Structural Remediation

Following the official academic review for Milestone 3 (Structural Modeling; Grade: 80.00 / 100), our team conducted a root-cause analysis on each docked element and implemented systematic architectural corrections across the domain layer, persistence tier, test suite, and CRC documentation.

### 10.1 Professor Feedback Analysis & Action Plan

| # | Official Professor Feedback (Verbatim) | Modeling Violation Identified | Textbook Reference | Engineering Remediation |
|---|---|---|---|---|
| **1** | *"Class Diag: Missing TaxSlip-GovernmentAgency association."* | `TaxSlip` was modeled as a floating entity without linking to the statutory tax authorities administering annual slips. | Dennis, Wixom & Tegarden (Chapter 5, Slide 7 & 17) | Created `GovernmentAgency` domain entity (modeling CRA Federal and Revenu Quebec Provincial). Established navigable `TaxSlip [*] <-> [1] GovernmentAgency` association linking T4 slips to CRA and Releve 1 slips to Revenu Quebec. |
| **2** | *"Timesheet-AttendanceRecord and PayrollRun-PayStub use ordinary associations rather than explicitly showing the whole-part nature of these records. Maybe composition is more meaningful."* | Overgeneralization of ordinary associations; omitted the Whole-Part Composition Pattern (`◆->`) where component parts cannot exist independently of their owning composite whole. | Dennis, Wixom & Tegarden (Chapter 5, Slide 20; Chapter 8, Slide 21) | Refactored `Timesheet` ◆-> `AttendanceRecord` and `PayrollRun` ◆-> `PayStub` into strict Whole-Part Composition. Part entities require the composite parent foreign key, composite wholes manage child collection lifecycles, and cascade operations (locking, clearing, deleting) propagate automatically. |
| **3** | *"the one-to-one Employee-BankAccount relationship requires every employee to have a bank account, which may not hold for new or incomplete employee records."* | Overly rigid `1 <-> 1` multiplicity prevented onboarding new or incomplete employee records prior to receiving banking coordinates. | Dennis, Wixom & Tegarden (Chapter 5, Slide 18; Chapter 8, Slide 14) | Updated multiplicity to `Employee [1] <-> [0..1] BankAccount`. Refactored `EmployeeService.create_employee` to support `include_bank=False`, and updated database repositories to execute conditional SQL insertions and safe `LEFT JOIN` hydration. |
| **4** | *"CRC: the required template is skipped."* | Submission utilized single-sided tables lacking Card IDs, Associated Use Cases, Typed Attributes, and explicit Back-Side Relationship compartments (Generalization, Aggregation/Composition, Other Associations). | Dennis, Wixom & Tegarden (Chapter 5, Slides 11-12) | Authored `BTM 495/CRC_CARDS_OFFICIAL_SPEC.md` providing complete two-sided CRC cards for all 13 domain classes, strictly matching the textbook front/back format. |

### 10.2 Architectural Implementation Details

#### 1. TaxSlip to GovernmentAgency Association (Fix 1)
- **Domain Modeling:** Created `GovernmentAgency` (`models/government_agency.py`) with static profiles for `CRA` (Canada Revenue Agency, Federal jurisdiction, governing T4 slips and monthly federal remittances) and `Revenu_Quebec` (Revenu Quebec, Provincial jurisdiction, governing Releve 1 slips and provincial remittances).
- **Association Navigation:** In `models/payroll_run.py`, `TaxSlip` now maintains a `government_agency` foreign identifier and provides `get_governing_agency()` to navigate the association dynamically.
- **Service & Persistence:** `PayrollService.generate_tax_slips` passes the governing agency during slip creation, and `PayrollRepository.save_tax_slip` persists `government_agency` into the database schema.

#### 2. Whole-Part Composition Lifecycle (Fix 2)
- **Timesheet ◆-> AttendanceRecord:**
  - `Timesheet` acts as the composite Whole (`models/timesheet.py`).
  - `AttendanceRecord` acts as the component Part (`models/attendance_record.py`).
  - An attendance record cannot exist without its owning timesheet (`timesheet_id` invariant).
  - Adding an attendance record via `Timesheet.add_attendance_record()` automatically updates cached regular and overtime hours, ensuring continuous derived attribute optimization.
  - Invariant locking: attempting to add or alter attendance records when a timesheet is in `Locked` status raises `PermissionError`, enforcing tamper-proof payroll controls.
- **PayrollRun ◆-> PayStub:**
  - `PayrollRun` acts as the composite Whole (`models/payroll_run.py`).
  - `PayStub` acts as the component Part (`models/payroll_run.py`).
  - An itemized pay stub cannot exist outside of an authorized payroll run (`run_id` invariant).
  - Adding stubs via `PayrollRun.add_stub()` incrementally maintains running summary totals (`total_gross`, `total_deductions`, `total_net`).
  - Resetting or canceling a run via `PayrollRun.clear_stubs()` cascades to clear component stubs and reset all running totals.

#### 3. Employee 1 to 0..1 BankAccount Multiplicity (Fix 3)
- **Optionality Handling:** In `models/employee.py`, `bank_account` is typed as `Optional[BankAccount]`, defaulting to `None`.
- **Query & Onboarding Adaptability:**
  - `EmployeeService.create_employee(..., include_bank=False)` successfully onboards new personnel without requiring immediate direct deposit details.
  - `Employee.has_direct_deposit()` returns a boolean flag indicating whether payment will be disbursed via electronic fund transfer or fallback physical payroll cheque.
  - `EmployeeRepository.get_employee_profile()` utilizes `LEFT JOIN bank_accounts` to return `"bank": None` cleanly for employees with pending banking paperwork.

#### 4. Official Two-Sided CRC Card Specification (Fix 4)
- **Specification Artifact:** Complete specification published in `BTM 495/CRC_CARDS_OFFICIAL_SPEC.md`.
- **Full Coverage:** 13 two-sided cards covering all entities: `Client`, `Employee`, `BankAccount`, `JobInformation`, `CompensationStructure`, `Timesheet`, `AttendanceRecord`, `PayrollRun`, `PayStub`, `TaxSlip`, `GovernmentAgency`, `StatutoryRemittance`, and `PayChangeHistory`.
- **Rigorous Mapping:** Each card includes Associated Use Cases on the front, and explicit Typed Attributes, Generalization, Aggregation/Composition (with Whole-Part distinctions), and Other Associations on the back.

### 10.3 Automated Verification (TEST 10)

The prototype test suite (`test_prototype.py`) includes dedicated integration assertions in **TEST 10** verifying all structural fixes:
1. **TaxSlip Agency Navigation:** Verifies T4 slips associate with CRA and Releve 1 slips associate with Revenu Quebec.
2. **Whole-Part Composition:** Verifies timesheet aggregation, child ID assignment, locked timesheet tampering prevention, and payroll run stub lifecycle cascading.
3. **0..1 Bank Account Optionality:** Verifies new hire onboarding without banking coordinates, checking that the database profile stores `"bank": None` and `"has_direct_deposit": False` without errors.

---

## 11. Chapter 9 Data Management Layer & Behavioral State-Machine Remediation (2026-11-14)

Following the Chapter 9 (Data Management Layer Design) audit and Milestone 4 (Behavioral Modeling) live review, the following state-machine invariants, validation contracts, and data management rules were enforced and verified in **TEST 11**:

| ID | Architectural / Behavioral Rule | Course Reference | Implementation & Verification |
|---|---|---|---|
| **D1** | **Duplicate Payroll Run & Idempotent Lock Prevention** | Chapter 6 (Only Drawn Transitions, L06 E.2) | `PayrollRepository.get_active_run_for_period()` and `PayrollService.calculate_new_run()` block duplicate payroll calculations when an active (`Pending_Approval` or `Approved`) run already exists for `(client_id, period_start, period_end)`. `Timesheet.lock()` enforces `VALID_TRANSITIONS` (`Locked -> set()`), rejecting direct re-locking of already locked timesheets. |
| **D2** | **Stale Pay Stub & Submitted Timesheet Edit Guard** | Chapter 7 (Transitions Tie to Operations, L07 B.4) | `Timesheet.update_hours()` enforces `self.status == STATUS_DRAFT` (`PermissionError` when `Locked`, `ValueError` when `Submitted` or `Approved`), preventing post-submission hour modifications while a payroll run is calculated. All lifecycle methods (`submit()`, `approve()`, `lock()`) validate transitions against `Timesheet.VALID_TRANSITIONS`. |
| **D3** | **Statutory Remittance State-Machine & Rejected Run Guard** | Chapter 6 & Chapter 8 (Preconditions, L08 F.2) | `StatutoryRemittance.transmit()` enforces its contract precondition (`self.status in {'Calculated', 'Failed_Timeout'}`), blocking duplicate transmission of already `Acknowledged` remittances. `RemittanceService.transmit_remittance()` verifies the owning `PayrollRun` status and blocks transmission if the run is `Rejected`. |
| **Alt Flow 6a** | **UC1 Bank Routing Format Validation on Update** | Chapter 6 (Sequence Alt Flow 6a) & Chapter 8 (Invariants) | `BankAccount` and `EmployeeService.update_employee()` validate Canadian CPA routing invariants (3-digit numeric `institution_number`, 5-digit numeric `transit_number`, and minimum 4-digit numeric `account_number`), raising `ValueError` (`Alt Flow 6a`) before persistence on malformed inputs. |
| **Ch 9** | **RDBMS Mapping Rules, FK Indexing & DAM Layer** | Chapter 9 (Rules 4 & 7, E.3 Indexing, G.1 DAM) | `database/schema.sql` enforces Rule 4 (`1:1` associations via `UNIQUE` foreign keys on `bank_accounts`, `job_information`, `compensation_structures`, `statutory_remittances`), Rule 7 (`1:M` foreign keys placed on the many side), 5 foreign-key B-tree indexes (`E.3`), and strict DAM repository isolation (`G.1`). |
| **S1** | **Environment Credential Hygiene** | Security & Governance | Replaced plaintext connection string in `.env.example` with sanitized placeholder template `postgresql://USER:PASSWORD@HOST:6543/postgres`. |

---

## 12. Chapters 7, 8 & 9 Code Audit and Milestone 4 State-Machine Remediation (2026-11-15)

Following Milestone 4 grading feedback (**98.00 / 100**; graded 2026-11-15) and an end-to-end codebase audit against BTM 495 **Chapter 7** (*Moving On to Design*), **Chapter 8** (*Class & Method Design*), and **Chapter 9** (*Data Management Layer Design*), all structural, behavioral, and persistence gaps were patched and verified in **TEST 12**.

### 12.1 Chapter 7 Audit & Changes (Layers, Factoring & Parameter Objects)

| Audit Finding | Chapter 7 Reference | Patch Applied | Files Modified |
|---|---|---|---|
| **13-scalar attribute chain** across HTTP handler, service, and repository during employee updates | E.1 Coupling / E.2 Factoring (`Pass the object, not its attributes`) | Created `EmployeeProfileUpdate` dataclass parameter object with `.from_dict()`, `.has_employee_fields()`, `.has_bank_fields()`, and `.has_job_fields()`; refactored `app.py` and `EmployeeRepository.update_employee_profile(profile)` to pass the parameter object cleanly (while preserving a kwarg adapter on `EmployeeService.update_employee`). | `models/employee.py`, `models/__init__.py`, `repositories/employee_repository.py`, `services/employee_service.py`, `app.py` |
| **0..1 bankless onboarding update silently ignored** when `bank_accounts` had no row yet | E.1 Multiplicity Navigation (`Employee 1 <-> 0..1 BankAccount`) | Fixed `EmployeeRepository.update_employee_profile` to validate and `INSERT INTO bank_accounts` when an employee hired with `include_bank=False` later adds direct deposit coordinates. | `repositories/employee_repository.py`, `services/employee_service.py` |
| **Presentation dict formatting duplicated** in DAM/service layers | B.1 Layer Responsibility & Factoring | Replaced manual field dictionaries in `EmployeeRepository.get_employee_profile` and `EmployeeService.get_employees_by_client` with `Employee.from_row()`, `emp.assign_bank_account()`, and `emp.to_dict()`. | `repositories/employee_repository.py`, `services/employee_service.py` |
| **Controller still called control-coupled adapter** `PayrollService.process_approval(approve=...)` | C.4 / Ch. 8 Method Cohesion & Data Coupling | Updated `app.py` `/api/payroll/approve` and `/api/payroll/reject` to invoke `PayrollService.approve_run` and `PayrollService.reject_run` directly, exposed endpoints for recalculation (`/api/payroll/recalculate`), timesheet correction/revalidation/archival, persisted attendance records, and client-scoped remittance lookup (`GET /api/remittances?client_id=...`). | `app.py`, `services/remittance_service.py`, `repositories/remittance_repository.py` |

### 12.2 Chapter 8 Audit & Changes (Milestone 4 State Machines, Contracts, Invariants & Connascence)

| Audit Finding | Chapter 8 / M4 Reference | Patch Applied | Files Modified |
|---|---|---|---|
| **`PayrollRun` combined recalculation and resubmission** (`Rejected -> Pending_Approval` without recomputing pay stubs) | M4 Feedback (`PayrollRun` state machine) & Formal Contracts | Added `STATUS_RECALCULATED = "Recalculated"`, `PayrollRun.recalculate(recomputed_stubs)` (`Rejected -> Recalculated`), and `PayrollRun.resubmit_for_approval()` (`Recalculated -> Pending_Approval`); restricted `submit_for_approval()` to `Draft -> Pending_Approval`. Added `PayrollService.recalculate_rejected_run(run_id)` to recompute `PayStub` rows, `PayrollRun` totals, and unacknowledged `StatutoryRemittance` splits while blocking recalculation if client period timesheets remain in `Correction_Required`. | `models/payroll_run.py`, `repositories/payroll_repository.py`, `repositories/remittance_repository.py`, `services/payroll_service.py` |
| **`Timesheet` had unimplemented `Submitted -> Draft` loop, inconsistent edit guards, and immediate `Locked` dead-end** | M4 Feedback (`Timesheet` correction/revalidation & post-lock clarification) + Ch. 8 Uniform Guards | Added `STATUS_CORRECTION = "Correction_Required"`, `STATUS_ARCHIVED = "Archived"`, `correction_reason`, `return_for_correction(reason)` (`Submitted -> Correction_Required`), `revalidate()` (`Correction_Required -> Submitted`), and `archive(tax_year_finalized=True)` (`Locked -> Archived` after year-end tax finalization). Extracted shared `Timesheet._require_editable()` guard so both `update_hours` and `add_attendance_record` block edits outside `{Draft, Correction_Required}`. | `models/timesheet.py`, `services/timesheet_service.py`, `repositories/timesheet_repository.py` |
| **Algorithm Connascence & Magic Rate Constants** between `CompensationStructure`, `PayStub`, `TaxSlip`, and `seed.sql` | Ch. 8 Avoiding Connascence (Convention & Algorithm) | Extracted `CompensationStructure.calculate_hours_earnings(...)` as single source of truth shared by `CompensationStructure.calculate_gross` and `PayStub.calculate`. Replaced unnamed tax floats with explicit constants on `PayStub` (`FED_TAX_RATE = 0.15`, `EI_RATE = 0.0166`, `QC_TAX_RATE = 0.15`, `QPP_RATE = 0.0545`, `QPIP_RATE = 0.0049` with exact `Decimal` `ROUND_HALF_UP` matching `seed.sql` PayStubs #1 & #2). Replaced hardcoded agency labels in `TaxSlip.to_dict()` with `GovernmentAgency.AGENCY_NAMES`. | `models/compensation_structure.py`, `models/payroll_run.py` |
| **Docstring-only class invariants unchecked in constructors** | Ch. 8 Part F (Preconditions, Postconditions & Class Invariants) | Enforced constructor validation in `PayStub.__init__` (non-negative totals, `net_pay == round(gross_pay - total_deductions, 2)`), `PayrollRun.__init__` (non-negative run totals), `Employee.__init__` (non-blank names and valid email), `CompensationStructure.__init__` (`overtime_multiplier >= 1.0`, non-negative bonus/commission), and `PayChangeHistory.__init__` (non-negative prior rate, positive new rate, non-empty reason and authorizer). | `models/payroll_run.py`, `models/employee.py`, `models/compensation_structure.py`, `models/pay_change_history.py` |

### 12.3 Chapter 9 Audit & Changes (Transactions, 3NF Normalization, Indexing & DAM Completeness)

| Audit Finding | Chapter 9 Reference | Patch Applied | Files Modified |
|---|---|---|---|
| **No multi-table atomic transaction support** across composite DAM/service writes | Ch. 9 G.2 Transaction Integrity & Concurrency | Added thread-local, savepoint-nesting `@contextmanager def transaction(self)` to `DatabaseManager` and updated `query_all`, `query_one`, and `execute` to participate cleanly. Wrapped multi-table writes (`save_employee_bundle`, `update_employee_profile`, `update_employee_wage`, `add_attendance_record`, `calculate_new_run`, `recalculate_rejected_run`, `approve_run`, `generate_tax_slips`) inside `with db.transaction():`. | `database/db.py`, `repositories/employee_repository.py`, `services/compensation_service.py`, `services/timesheet_service.py`, `services/payroll_service.py` |
| **Unnormalized `tax_slips.government_agency` string** lacking FK and missing `DROP TABLE` order entries | Ch. 9 Normalization (3NF) & Referential Integrity | Created `government_agencies` lookup table (`CRA`, `Revenu_Quebec`) in `schema.sql` and seeded both rows in `seed.sql`; added `FOREIGN KEY (government_agency) REFERENCES government_agencies(agency_code)` to `tax_slips`. Updated schema teardown drops to include `attendance_records` and `government_agencies`. Updated `timesheets` CHECK constraint (`Correction_Required`, `Archived`, `correction_reason`) and `payroll_runs` CHECK constraint (`Recalculated`). | `database/schema.sql`, `database/seed.sql` |
| **Missing secondary FK and query-path indexes** on high-traffic joins | Ch. 9 E.3 Physical Optimization & Indexing | Added 5 B-tree indexes (`idx_pay_stubs_employee_id`, `idx_tax_slips_employee_year`, `idx_attendance_timesheet_id`, `idx_timesheets_emp_period`, `idx_payroll_runs_client_period`), expanding schema coverage from 5 to 10 indexes. | `database/schema.sql` |
| **Missing `AttendanceRecord` DAM persistence, seed mismatch, and unapproved YTD stub leak** | Ch. 9 G.1 DAM Encapsulation & Query Correctness | Added `TimesheetRepository.get_attendance_records`, `add_attendance_record`, and `get_timesheets_for_period_by_employees`; completed seeded `attendance_records` for Timesheet #3 (`5` daily shifts totaling `40.00h` reg, `2.00h` ot). Added `AND r.approval_status = 'Approved'` to `PayrollRepository.get_ytd_stub_totals_for_year`, plus `delete_stubs_by_run`, `update_run_after_recalculation`, and `RemittanceRepository.update_calculated_amounts`. | `repositories/timesheet_repository.py`, `repositories/payroll_repository.py`, `repositories/remittance_repository.py`, `database/seed.sql` |

### 12.4 Automated Verification Update (**TEST 12**)

Running `python3 test_prototype.py` exercises **TEST 1** through **TEST 12** (with **TEST 5** and **TEST 9** updated to enforce `Rejected -> Recalculated -> Pending_Approval`):
- **TEST 12.1:** Confirms seeded `AttendanceRecord` parts for Timesheet #3 sum cleanly to `40.00h` regular and `2.00h` overtime.
- **TEST 12.2:** Confirms `add_attendance_record` is blocked on `'Submitted'`, works cleanly in `'Correction_Required'`, persists to SQLite, clears `correction_reason` on `revalidate()`, blocks archival prior to year-end finalization, and transitions `Locked -> Archived`.
- **TEST 12.3:** Verifies `EmployeeProfileUpdate` parameter object attaches a new `0..1` `BankAccount` row to a bankless employee (`Chantal Gagnon`), flipping `has_direct_deposit` from `False` to `True`.
- **TEST 12.4:** Verifies separated `PayrollService.recalculate_rejected_run` -> `resubmit_for_approval` workflow and confirms unapproved run stubs are excluded from `PayrollRepository.get_ytd_stub_totals_for_year`.
- **TEST 12.5:** Verifies enforced constructor invariants (`Employee`, `PayStub`, `CompensationStructure`, `PayChangeHistory`) and single-source-of-truth `CompensationStructure.calculate_hours_earnings`.
- **TEST 12.6:** Confirms `db.transaction()` atomic rollback on mid-transaction exception, `government_agencies` FK enforcement rejecting invalid agencies in `tax_slips`, and existence of all 10 `idx_*` SQLite indexes.

### 12.5 Gap Closure: Live Frontend API Wiring & Seed Consistency (**TEST 13**)

1. **Gap 1 Closed (Frontend-to-Backend REST Integration):** Replaced the hardcoded `CLIENTS` / `INITIAL_AUDIT` mock state in `frontend/index.html` with live `fetch('/api/...')` calls against `app.py` while preserving the MNP design system and bundled `IBM Plex Sans` / `IBM Plex Mono` offline fonts. Added full interactive controls for all 5 Use Cases and M4 State Machine flows: employee onboarding (`0..1` optional direct deposit) and editing, timesheet correction/revalidation/archival and persisted `AttendanceRecord` shift management, live compensation rate adjustment with SOX audit commit, dual CRA/RQ remittance transmission + timeout retry, and `PayrollRun` calculation, approval, rejection, separated `Recalculate -> Resubmit`, pay-stub inspection, and T4/RL-1 tax-slip generation.
2. **Gap 2 Closed (Seed Discrepancy Reconciliation):** Updated `database/seed.sql` so Marc Tremblay's seeded `compensation_structures.bonus_rate` (`0.00`) aligns with `PayStub.calculate` / `pay_stubs` #1 (`3675.00 CAD`), synchronized `payroll_runs` #1 deduction/net totals (`2359.41` / `3915.59`) with `pay_stubs` #1-#2 and `statutory_remittances` #1, and exposed `compensation` details (`pay_frequency`, `overtime_multiplier`, `bonus_rate`, `commission_rate`) via `/api/employees`.
3. **TEST 13 Verification:** Verified Marc Tremblay's `bonus_rate == 0.00` / `3675.00 CAD` calculation consistency, live ephemeral HTTP `/api/*` endpoint JSON contracts, client-scoped remittance isolation, and decoded `frontend/index.html` API integration.


---

## 13. Chapters 10, 11 & 12 Code Audit and Final Prototype Hardening (2026-11-25)

Following the Milestone 5 and Milestone 6 design freeze, we conducted a full codebase audit across **Chapter 10 (HCI Layer Design)**, **Chapter 11 (Physical Architecture & Nonfunctional Requirements)**, and **Chapter 12 (Construction: Programming, Documentation, and Testing)**:

### 13.1 Chapter 10 (HCI Layer) Remediations
- **Confirmation Modal Before Irreversible Lock (`#5.1b`):** Clicking *Approve Payroll Run* now opens an explicit confirmation modal summarizing period gross/deductions/net and warning that approval permanently locks all period timesheets before `POST /api/payroll/approve` executes.
- **Complete 5 Message Types (`Error`, `Confirmation`, `Acknowledgment`, `Delay`, `Help`):** Added live processing **Delay** banners (cleaned up deterministically in `finally` blocks) during gateway remittances and run finalization plus an inline `? Help` quick-reference modal alongside Error, Confirmation, and Acknowledgment feedback.
- **Plain Business Terminology (MOAIT) & Role-Gated Controls:** Replaced all developer/UML/enum strings (`Correction_Required`, `Pending_Approval`, `Failed_Timeout`, `Releve_1`, `0..1`, `3NF`, `M4 Split Path`) across user-facing labels, drawers, pay stubs, and tax slips with plain accounting terminology (`Relevé 1 (RL-1)`, `Direct Deposit Bank Details (Optional)`, `Payroll Cheque`, `Tax Agency`, `Two-Step Review`), and hid/disabled unauthorized controls per active role to prevent avoidable `403` errors.
- **Check Digit Validation (SIN Mod-10 Luhn), Masked Persistence & Viewport Fit:** Added strict numeric `Employee.is_valid_sin_luhn()` 9-digit Canadian SIN Mod-10 check-digit validation, persisted only the masked identifier (`***-***-NNN`) in `employees.masked_sin` (never storing raw SIN digits at rest per Law 25 & Ch. 8 Information Hiding), exposed masked SIN viewing/updating in the Employee Drawer, and tightened table cell padding so all Employee Directory columns fit cleanly at `1280x800`.

### 13.2 Chapter 11 (Physical Architecture & Security NFRs) Remediations
- **Multi-Threaded Concurrency & Loopback Binding:** Upgraded `app.py` from single-threaded `HTTPServer` on `0.0.0.0` to `ThreadingHTTPServer` bound to `127.0.0.1` by default (`HOST` / `PORT` configurable), with RFC-compliant `HEAD` responses (`0`-byte body).
- **Authentication & Role-Based Access Control (RBAC):** Added `#0.0` Sign-In & Role Gate (`POST /api/auth/login`) issuing Base64URL-JSON + HMAC-SHA256 signed session tokens (`X-Session-Token`), rejecting unsigned role-header spoofing (`HTTP 403`), enforcing GET and POST least-privilege separation of duties across `Client Manager`, `Senior Accounting Technician`, and `Employee` roles, and requiring signed tokens on all non-public endpoints when `APP_ENV=production`.
- **Strict CORS & 3-Server Environment Separation:** Replaced wildcard `Access-Control-Allow-Origin: *` with strict regex-validated loopback/`CORS_ORIGIN` headers (blocking prefix-spoofing origins) plus `X-Content-Type-Options: nosniff`, and isolated `test_prototype.py` onto an ephemeral `payroll_test.db` (`SQLITE_DB_PATH`) so running tests never mutates the seeded `database/payroll.db` demo database.

### 13.3 Chapter 12 (Construction: User Documentation & Unit/Stub Testing) Remediations
- **Complete User Documentation (`USER_GUIDE.md`):** Added standalone operator documentation structured into **Tutorial** (coarsest grain), **Procedure Manual** (middle grain), **Command Reference** (finest grain), a **Search/Navigation Index** with user vocabulary synonyms, and a **Payroll & Statutory Glossary**.
- **Pure Unit Testing & Stub Isolation (`TEST 14` & `TEST 15`):** Extended `StatutoryRemittance.transmit(gateway_client=...)` to accept an injected gateway client or unit-test **Stub** (`StubTaxGatewayClient`) for isolated in-memory verification without database dependencies, bringing automated verification to **15/15 passing test suites**.


---

## 14. Chapter 13: Installation, Migration Plan & Post-Implementation Operations (2026-11-28)

To close out the complete SDLC lifecycle across Chapters 1 through 13, the production rollout of the MNP Cloud Payroll Subsystem follows Kurt Lewin's three-stage change model (**Unfreeze -> Move -> Refreeze**):

### 14.1 Migration Plan: Technical Conversion & Change Management
- **Technical Conversion (Hardware -> Software -> Automated Data Conversion):**
  - *Strategy (Risk-First Ranking):* Because payroll and dual CRA/Revenu Quebec statutory remittances cannot tolerate silent calculation bugs, MNP begins with a **Parallel + Pilot** conversion on a small set of representative client tenants (comparing legacy and cloud pay-stub outputs to the penny), followed by a **Phased** rollout across remaining client firms.
  - *Data Conversion:* Automated ETL conversion scripts migrate legacy employee profiles, bank routing numbers (CPA Standard 005), and year-to-date earnings into the 3NF PostgreSQL schema.
- **Organizational Change Management (4 Steps):**
  1. **Revise Management Policies:** Management updates formal **SOPs** (written payroll cutoffs and digital approval rules), aligns **measurements and rewards** to error-free digital runs, and commits **resource allocation** (direct funding for training/support + symbolic executive commitment).
  2. **Assess Costs and Benefits:** Separate cost-benefit lists for MNP as an organization and for each adopter group (specifically addressing **middle managers / client managers** whose approval oversight changes).
  3. **Motivate Adoption:** Lead with an **informational strategy** emphasizing **problem reduction** (eliminating manual dual CRA/RQ math and rejected payroll rework) and empower **Ready Adopters (20 to 30%)** to bring along **Reluctant Adopters (40 to 60%)**.
  4. **Conduct Training (20/80 Task Focus):** Train users on core job tasks (the 20% of payroll functions used 80% of the time) using a blend of **CBT** (high reach across client offices), **classroom sessions**, and **one-on-one coaching** for Senior Accounting Technicians.

### 14.2 Post-Implementation Operations (Refreeze)
- **System Support:** Handoff from project team to the Operations Group using online self-service (`USER_GUIDE.md` + `? Help`), **Level I Help Desk** (~80% resolution), and **Level II Payroll Specialists** (trained during implementation/testing, receiving escalated 8-field **Problem Reports**).
- **System Maintenance & Change Control:** All five change request sources (problem reports, users, other projects, underlying software upgrades, senior management) route through the **Project Manager** and **Change Committee** (for feasibility and priority) before assignment to an analyst and programmer.
- **Project Assessment:**
  - *Project Team Review (right after implementation):* Individual self-reviews compiled by the PM into an **anonymous Lessons Learned** document (never naming individuals).
  - *System Review (several months post-launch):* Compares estimated vs. actual operating costs and payroll-processing savings to establish baseline metrics for future MNP engagements.
