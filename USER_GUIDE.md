# MNP Cloud Payroll Subsystem — User Documentation Guide

Welcome to the operator manual for the **MNP Multi-Tenant Cloud Payroll Management Subsystem**. While `README.md` provides **System Documentation** for developers and architects, this guide provides **User Documentation** organized into three progressive levels of detail (**Tutorial**, **Procedure Manual**, and **Reference Document**) plus a searchable **Index with Common Synonyms**.

---

## Table of Contents (Navigation Control 1)
1. [Part 1: System Tutorial (Coarsest Grain — Getting Oriented)](#part-1-system-tutorial-coarsest-grain--getting-oriented)
2. [Part 2: Procedure Manual (Middle Grain — Step-by-Step Business Tasks)](#part-2-procedure-manual-middle-grain--step-by-step-business-tasks)
   - [Procedure 2.1: Onboard a New Employee (Direct Deposit or Cheque)](#procedure-21-onboard-a-new-employee-direct-deposit-or-cheque)
   - [Procedure 2.2: Return, Correct, and Revalidate a Disputed Timesheet](#procedure-22-return-correct-and-revalidate-a-disputed-timesheet)
   - [Procedure 2.3: Review, Reject/Recalculate, or Approve a Payroll Run](#procedure-23-review-rejectrecalculate-or-approve-a-payroll-run)
   - [Procedure 2.4: Transmit & Retry CRA and Revenu Quebec Remittances](#procedure-24-transmit--retry-cra-and-revenu-quebec-remittances)
   - [Procedure 2.5: Generate Year-End T4 and Releve 1 Tax Slips](#procedure-25-generate-year-end-t4-and-releve-1-tax-slips)
3. [Part 3: Command & Function Reference (Finest Grain — Single Controls)](#part-3-command--function-reference-finest-grain--single-controls)
4. [Part 4: Search & Navigation Index (Commands, Concepts, Tasks & Synonyms)](#part-4-search--navigation-index-commands-concepts-tasks--synonyms)
5. [Part 5: Glossary of Payroll & Statutory Terms](#part-5-glossary-of-payroll--statutory-terms)
6. [Part 6: System Support, Help Desk Escalation & Problem Report Template](#part-6-system-support-help-desk-escalation--problem-report-template)

---

## Part 1: System Tutorial (Coarsest Grain — Getting Oriented)

The MNP Cloud Payroll Subsystem separates every client company into an isolated multi-tenant workspace (for example, **Client #101: Apex Logistics Inc.** and **Client #102: Boulangerie St-Laurent**).

### Core End-to-End Bi-Weekly Cycle
1. **Select Client & Role:** Use the top-left client selector to pick your active client tenant, and click **Role (Switch / Sign In)** in the top-right header if you want to enforce strict role permissions (**Senior Accounting Technician**, **Client Manager**, or **Employee**).
2. **Maintain Roster (`Employee & Client Management`):** Verify active staff, hourly/salaried rates, and optional Direct Deposit routing.
3. **Validate Hours (`Time & Attendance`):** Review submitted employee timesheets. Return incomplete sheets for correction, add missing daily shift records, and revalidate.
4. **Adjust Pay Rates (`Compensation & Earnings`):** Model earnings or commit authorized hourly rate updates to the append-only SOX audit trail.
5. **Run & Approve Payroll (`Payroll Run & Pay Stubs`):** Calculate the pay run, review gross-to-net stubs, and have the **Client Manager** confirm approval (which permanently locks all period timesheets).
6. **Remit Taxes (`Statutory Remittances`):** Transmit Federal (CRA) and Provincial (Revenu Quebec) deductions and store gateway confirmation receipts.

---

## Part 2: Procedure Manual (Middle Grain — Step-by-Step Business Tasks)

### Procedure 2.1: Onboard a New Employee (Direct Deposit or Cheque)
1. Open **Employee & Client Management** in the left sidebar and click **+ Add Employee**.
2. Enter **First Name**, **Last Name**, **Email**, **Phone**, **Job Title**, **Department**, **Employment Type**, and **Hourly Rate**.
3. *(Optional)* Enter a 9-digit **Canadian SIN**; the system verifies the **Mod-10 (Luhn) check digit** automatically and masks it (`***-***-286`) after saving.
4. **For Direct Deposit:** Keep *Include Direct Deposit Bank Account* checked and enter a **3-digit Institution**, **5-digit Transit**, and **Account Number** (minimum 4 digits; standard 7 to 12 digits).
5. **For Cheque Disbursement:** Uncheck *Include Direct Deposit Bank Account* to onboard immediately without banking details (you can attach banking later via **View / Edit**).
6. Click **Create Employee**.

### Procedure 2.2: Return, Correct, and Revalidate a Disputed Timesheet
1. Open **Time & Attendance** and locate a timesheet in **Submitted** status.
2. Click **Return for Correction**, enter a non-blank business reason in the modal, and click **Return for Correction**. Status changes to **Correction Required**.
3. Click **Edit / Shifts** on that row, enter the missing shift date/hours/notes, and click **Add Shift Record** (or update aggregate hours).
4. Click **Revalidate** on the row to return the corrected timesheet to **Submitted** status for payroll calculation.

### Procedure 2.3: Review, Reject/Recalculate, or Approve a Payroll Run
1. Open **Payroll Run & Pay Stubs** and select the active pay run.
2. **If hours are disputed:** Click **Reject with Reason**, enter the discrepancy note, and click **Confirm Rejection**. After timesheets are fixed in `Time & Attendance`, click **Recalculate Run (Step 1)**, verify revised gross/net totals, and click **Resubmit for Approval (Step 2)**.
3. **If totals are accurate:** Click **Approve Payroll Run** (as **Client Manager** when RBAC is active).
4. Review the **Confirm Payroll Approval & Timesheet Lock** warning modal and click **Confirm & Lock All**. All period timesheets lock permanently.

### Procedure 2.4: Transmit & Retry CRA and Revenu Quebec Remittances
1. Open **Statutory Remittances** after a payroll run is calculated/approved.
2. Review **Card A (CRA: Federal Tax + EI)** and **Card B (Revenu Quebec: Provincial Tax + QPP + QPIP)**.
3. Click **Transmit to CRA/RQ Gateway**. A processing delay banner confirms live transmission.
4. If a gateway timeout occurs (**Failed Timeout**), confirmation codes remain blank (`Pending Transmission`). Uncheck *Simulate Gateway Timeout* (if testing) and click **Retry CRA/RQ Transmission** to complete the idempotent retry.

### Procedure 2.5: Generate Year-End T4 and Releve 1 Tax Slips
1. Open **Payroll Run & Pay Stubs** and scroll to **Year-End Tax Slips (T4 Federal & Releve 1 Quebec)**.
2. Ensure all pay runs in the target tax year are **Approved** (unapproved runs block year-end slip generation).
3. Select the tax year (`2026`) and click **Generate 2026 Tax Slips**.

---

## Part 3: Command & Function Reference (Finest Grain — Single Controls)

| Control / Button | Location | Exact Function Performed |
|---|---|---|
| `? Help` | Top Header | Opens inline quick-reference help across all 5 modules without leaving your current screen. |
| `Role: ... (Switch / Sign In)` | Top Header | Opens the `#0.0` Sign-In & Role Gate to authenticate as Technician, Client Manager, or Employee (or return to Demo Admin). |
| `Client #...` Selector | Top Header | Switches active multi-tenant client context and reloads isolated employees, timesheets, runs, and remittances. |
| `View / Edit` | Employee Directory | Opens the right-hand employee profile drawer with masked banking (`****4567`) and inline profile/bank editing. |
| `Archive` | Time & Attendance | Transitions a **Locked** timesheet to **Archived** once year-end tax slips are finalized. |
| `Commit to Audit Trail` | Compensation & Earnings | Updates an employee's hourly rate atomically and appends an immutable SOX Section 404 audit record. |
| `View Pay Stub` / `Print` | Payroll Register | Opens an itemized bilingual pay advice (`#STUB-N`) ready for browser print or PDF save. |

---

## Part 4: Search & Navigation Index (Commands, Concepts, Tasks & Synonyms)

| Search / Index Term | Category | User Synonyms Supported | Where to Go |
|---|---|---|---|
| **Add Employee** | UI Command | *hire, onboard, new staff, add worker, create profile* | `Employee & Client Management` -> `+ Add Employee` |
| **Direct Deposit** | Domain Concept | *bank account, routing number, transit, EFT, cheque, no bank* | `Employee & Client Management` -> `View / Edit` |
| **SIN Check Digit** | Validation Rule | *social insurance number, Luhn check, 9-digit tax ID* | `+ Add Employee` modal -> `SIN` field |
| **Return for Correction** | Business Task | *send back timesheet, unlock hours, fix shift, dispute hours, edit submitted* | `Time & Attendance` -> `Return for Correction` |
| **Archive Timesheet** | UI Command | *close year, store locked sheet, retention* | `Time & Attendance` -> `Archive` |
| **SOX Audit Trail** | Domain Concept | *raise, pay change, wage history, rate adjustment* | `Compensation & Earnings` -> `Commit to Audit Trail` |
| **Approve Payroll Run** | UI Command | *finalize payroll, sign off run, lock timesheets* | `Payroll Run & Pay Stubs` -> `Approve Payroll Run` |
| **Recalculate Run** | Business Task | *recompute rejected payroll, fix rejected run, rerun stubs* | `Payroll Run & Pay Stubs` -> `Recalculate Run (Step 1)` |
| **Pay Stub** | Output Report | *paycheck, pay advice, releve de paie, earnings slip* | `Payroll Run & Pay Stubs` -> `View Pay Stub` |
| **T4 / Releve 1 (RL-1)** | Output Report | *year-end tax forms, annual slips, CRA slip, Quebec slip* | `Payroll Run & Pay Stubs` -> `Generate Tax Slips` |
| **Retry Transmission** | UI Command | *resend taxes, gateway timeout, failed filing, PD7A, TPZ-1015* | `Statutory Remittances` -> `Retry CRA/RQ Transmission` |

---

## Part 5: Glossary of Payroll & Statutory Terms

| Term | Definition |
|---|---|
| **CPA Standard 005 (3+5 Digits)** | Canadian Payments Association direct-deposit routing format requiring a 3-digit Financial Institution Number (e.g., `001` BMO) and a 5-digit Branch Transit Number. |
| **CRA PD7A** | Statement of Account for Current Source Deductions filed with the Canada Revenue Agency covering Federal Income Tax and Employment Insurance (`EI`). |
| **EI (Employment Insurance)** | Federal statutory payroll deduction remitted to the Canada Revenue Agency alongside federal income tax withholdings. |
| **Mod-10 (Luhn) Check Digit** | Mathematical checksum algorithm used to validate 9-digit Canadian Social Insurance Numbers (`SIN`), catching single-digit typos and adjacent transpositions at data entry. |
| **QPIP (Quebec Parental Insurance Plan)** | Provincial parental leave deduction (`RQAP`) withheld from Quebec employees and remitted to Revenu Quebec. |
| **QPP (Quebec Pension Plan)** | Provincial retirement pension contribution (`RRQ`) withheld from Quebec employees in place of federal CPP and remitted to Revenu Quebec. |
| **Releve 1 (RL-1)** | Annual provincial slip issued to Quebec employees and filed with Revenu Quebec reporting provincial employment income, QPP, QPIP, and Quebec income tax deducted. |
| **SOX Section 404 Audit Trail** | Immutable, append-only history (`pay_change_history`) recording previous rate, new rate, delta, business justification, timestamp, and authorizing user for every wage change. |
| **T4 Statement of Remuneration Paid** | Annual federal slip issued to employees and filed with the CRA summarizing calendar-year employment income, EI premiums, and federal income tax deducted. |
| **TPZ-1015.R.14.1** | Periodic provincial remittance form filed with Revenu Quebec covering Quebec Income Tax, QPP contributions, and QPIP premiums. |


---

## Part 6: System Support, Help Desk Escalation & Problem Report Template

Once the MNP Cloud Payroll Subsystem transitions from the project team to the **Operations Group**, users follow a four-tier support funnel:

1. **On-Demand Online Support (Self-Service):** Check the in-app `? Help` panel, this User Guide, and the Glossary first (lowest cost, instant resolution).
2. **Help Desk Level I (General Support):** Broad technical staff supporting all MNP systems; resolves approximately **80%** of user questions (password resets, browser settings, standard navigation).
3. **Help Desk Level II (Payroll Specialist):** Trained during implementation and testing specifically on the MNP Cloud Payroll Subsystem; handles the remaining **20%** escalated from Level I via a **Problem Report**.
4. **System Maintenance (Change Requests):** Bugs requiring code changes are routed through the **Project Manager** and prioritized by the **Change Committee** before reaching an analyst and programmer.

### Standard Problem Report Template (8 Required Elements)

| # | Field | Example Entry |
|---|---|---|
| 1 | **Time and Date of Report** | `2026-12-03 14:22 EST` |
| 2 | **Support Person Contact (Name, Email, Telephone)** | `Alex Chen, helpdesk@mnp.ca, 514-555-0140` |
| 3 | **Reporter Contact (Name, Email, Telephone)** | `Bolu Olayinka, b.olayinka@mnp.ca, 514-555-0192` |
| 4 | **Software and/or Hardware Causing Problem** | `MNP Cloud Payroll Subsystem v2.0 (Statutory Remittance Module)` |
| 5 | **Location of the Problem** | `Montreal Office — Client #101 (Apex Logistics Inc.), Screen #4.1` |
| 6 | **Description of the Problem** | `Revenu Quebec TPZ-1015 gateway returned HTTP 504 timeout on first transmission attempt.` |
| 7 | **Action Taken** | `Verified CRA receipt stored; verified rq_confirmation_number remained NULL; executed idempotent retry.` |
| 8 | **Disposition** | `Fixed at Level II` or `Forwarded to System Maintenance (Change Request)` |
