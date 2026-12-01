# MNP Cloud Multi-Tenant Payroll Management Subsystem

Working prototype for BTM 495 (Information Systems Design and Implementation), Fall 2026, John Molson School of Business, Concordia University.

**Group 1:** David (Boluwatife) Olayinka, Yassine Chatta, Muhammed B Sillah, Motaz Alarefi

## Overview

MNP prepares payroll for small and medium-sized businesses. This prototype replaces spreadsheets with one system that keeps each client's data separate, records every pay change, locks approved timesheets, and produces pay stubs, remittances, and year-end slips.

The filing of remittances and tax slips is simulated. No data is sent to a government agency, and no money is sent to a bank.

## Use Cases

| ID | Use case | Main classes |
|---|---|---|
| UC1 | Manage Employee Information | `Client`, `Employee`, `BankAccount`, `JobInformation` |
| UC2 | Track Time and Attendance | `Timesheet`, `AttendanceRecord` |
| UC3 | Manage Compensation and Earnings | `CompensationStructure`, `JobInformation`, `PayChangeHistory` |
| UC4 | Submit Statutory Remittances | `StatutoryRemittance`, `GovernmentAgency` |
| UC5 | Generate Tax Slips and Approve Payroll | `PayrollRun`, `PayStub`, `TaxSlip`, `GovernmentAgency` |

## Architecture

| Layer | Location | Contents |
|---|---|---|
| Interface | `frontend/` | Browser client (HTML, CSS, JavaScript) |
| Server | `app.py` | Python standard library HTTP server, JSON API, sign-in, role checks |
| Controllers | `services/` | Six services (five workflow services + `access_service.py`) |
| Problem domain | `models/` | 13 classes, plus the `EmployeeProfileUpdate` parameter object |
| Data management | `repositories/`, `database/` | Six repositories, transactions, schema, sample data |

- **Database:** SQLite (`database/payroll.db`), 13 tables. All queries run on SQLite.
- **ORM:** none. The repositories map objects to tables with hand-written SQL.
- **Dependencies:** none beyond Python 3.
- **Production proposal:** our report recommends PostgreSQL on a cloud deployment. This prototype does not include it.

## How to Run

```bash
git clone https://github.com/Boluwatife-made-it/btm495-payroll-subsystem.git
cd btm495-payroll-subsystem
./start.sh
```

On Windows, double-click `start.bat`. The app opens at `http://localhost:8000` on the Sign-In & Role Gate. Pick a role to auto-fill a demo account and enter any non-blank password:

| Role | Demo Email | Tenant Scope |
|---|---|---|
| Senior Accounting Technician | `bolu.olayinka@mnp.ca` | All clients |
| Client Manager (Apex Logistics) | `payroll@apexlogistics.ca` | Client `#101` only |
| Client Manager (Boulangerie SL) | `admin@boulangeriesl.ca` | Client `#102` only |
| Employee | `m.tremblay@apexlogistics.ca` (or `s.jenkins@`, `j.beliveau@`, `a.poulin@boulangeriesl.ca`) | Own records only |

To reset the demo database back to the clean initial seed at any time:

```bash
python3 database/db.py
```

See `USER_GUIDE.md` for step-by-step operator instructions.

## Tests

```bash
./run_tests.sh
```

On Windows, double-click `run_tests.bat`. All 16 suites pass. They cover the five use cases, state guards, contracts, data access, the API, tenant isolation, role checks, and recovery from a gateway timeout using a stub.

## Key Rules

- **Client separation:** employees, timesheets, and payroll runs are kept separate by client.
- **Locking:** approving a payroll run locks its timesheets, and later edits are refused.
- **Rejection:** a rejected run alerts the Accounting Technician, and is recalculated before it is resubmitted.
- **Audit:** every pay change records the reason and the person who authorized it.
- **Bank details:** optional, and account numbers are masked.
- **Remittances:** CRA and Revenu Quebec amounts are kept separate. A timeout keeps the amounts and leaves the confirmation numbers empty for a retry.

## API Endpoints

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
| `POST` | `/api/payroll/approve` | UC5 | Approves run and locks timesheets for employees paid in that run |
| `POST` | `/api/payroll/reject` | UC5 | Rejects run and generates technician alert banner |
| `POST` | `/api/payroll/resubmit` | UC5 | Resubmits a recalculated run back to `Pending_Approval` |
| `GET` | `/api/payroll/stubs?run_id=1` | UC5 | Returns itemized employee pay stubs |
| `GET` | `/api/payroll/tax-slips?client_id=101&tax_year=2026` | UC5 | Returns annual T4 and Releve 1 tax slips |
| `POST` | `/api/payroll/tax-slips/generate` | UC5 | Verifies finalized pay runs and generates T4 and Releve 1 slips |
| `POST` | `/api/auth/login` | System | Signs in a user and returns a session token |
| `GET` | `/api/timesheets/attendance` | UC2 | Returns attendance records |
| `POST` | `/api/timesheets/attendance` | UC2 | Adds an attendance record |
| `POST` | `/api/timesheets/return-for-correction` | UC2 | Returns a submitted timesheet with a reason |
| `POST` | `/api/timesheets/revalidate` | UC2 | Returns a corrected timesheet to Submitted |
| `POST` | `/api/timesheets/archive` | UC2 | Archives a locked timesheet |
| `POST` | `/api/payroll/recalculate` | UC5 | Recalculates a rejected run |
