# Pilo

Brévane’s Paris and Lyon teams lose information as a repair moves from booking to dispatch, field service and billing. Pilo keeps the customer, dispatcher, technician and finance team on one work order, from the first request through payment follow-up.

## Problems Pilo addresses

### Booking and dispatch

- **Urgent jobs wait too long.** Pilo uses symptoms, risk to goods and contract deadlines to offer feasible slots.
- **Visits compete for the same technician.** The dispatch board flags overlaps and shows alternatives while protecting confirmed appointments.
- **Difficult repairs need an experienced technician.** Pilo offers complex jobs to senior technicians in the relevant trade first.
- **Technicians arrive without the right part.** Pilo ranks likely parts from past repairs, checks van and depot stock, and asks the technician to confirm pickup.
- **Customers call for updates.** A tracking link shows the revised arrival window when an earlier visit runs late.

### On site

- **Customers face unexpected charges.** They can check machine coverage, see the minimum price for uncovered work and approve a quote before work begins.
- **Paper reports delay billing.** Technicians record time, parts and both signatures on their phone. Finance receives a draft for billable work.
- **Leak checks get overlooked.** Dispatch can schedule checks included in a contract. The [fleet analysis](business_evidence.py) also identifies overdue machines outside contract coverage.

### Billing and follow-up

- **Completed jobs may go unbilled.** Pilo compares reports with Sage and EBP invoices. Finance verifies possible matches before issuing another bill.
- **Installed parts can be left off invoices.** The Lyon analysis flags parts mentioned in notes when the invoice matches the base price. Staff verify installation and coverage before adding a charge.
- **Customers get billed for covered work.** Pilo checks the specific machine, contract dates and rate card for the day of service.
- **Quotes go unanswered.** Sales can see which quotes need preparation and which customer replies need checking.
- **Warranty deadlines pass unnoticed.** Pilo tracks the 60-day window after replacement, simulates eligible email claims and routes exceptions to Finance.
- **Overdue invoices slip through.** Finance sees which reminders are due. Disputes pause reminders, and an unknown reminder count requires verification.

See the [measured examples](README.md#ten-problems-pilo-helps-brévane-solve) and [product decisions and fixture IDs](SPEC.md).

## Build and runtime workflow

![Parallel development, review and deployment followed by parts prediction and invoice reconciliation](docs/pilo-workflow.png)

[Open the full-size diagram](docs/pilo-workflow.png) · [Editable SVG](docs/pilo-workflow.svg)

## Run and check

- Run `python3 -B evidence.py` from the root. See README for the pinned data export. Run the single-process Flask replay per README. Keep each guest isolated and tick the replay clock under the mutation lock.
- Leave `DATABASE_URL` unset for disposable local sessions. The Vercel demo uses a dedicated PostgreSQL database. Stage only the runtime and synthetic fixtures with `python3 -B stage_demo.py`, then check `/healthz` and follow [the demo guide](DEMO.md). Never commit the staged directory or a database URL.
- Run `pylint --persistent=n evidence.py`, then `mypy --strict --cache-dir=.local/mypy evidence.py`. Run ruff check ., mypy --check-untyped-defs *.py and python -m pytest after changes and compare collections totals against COLLECTIONS.md. No package installation is required to reproduce the figures.
- After UI changes run `python -m pytest -q e2e` with the browser environment from README. This suite is separate from the default Python checks. Use disposable sessions and the synthetic replay.
- Keep audio, transcripts, models, extracts and scratch outputs under ignored `.local/`. Keep the remote private until instructed otherwise.

## Data pitfalls

- Use a Europe/Paris replay clock for 1–5 December 2026 appointments. The historical collections analysis uses the close of 1 December. Distinguish balances including VAT from pricing before VAT.
- Distinguish estimated origins from live locations. Stop tracking on arrival or reassignment. A warehouse snapshot cannot prove a part has been picked up.
- Choose French or English per request from the browser, falling back to French. Add English UI copy to `translations/en.json`. Keep form values, stored data, outreach drafts and PDFs in the original language. Keep source IDs next to each recommendation. Use exact decimal currency or integer cents.
- Lyon's blank reminder count means unknown. Its blank job reference proves nothing about whether work was billed. Technician initials are ambiguous. A shared client name cannot prove equipment coverage.
- A complaint is a reason to pause. Check the service date, the actual machine, the plan and the work before recommending any adjustment. Never infer parts charges from a missing line.
- Use only the synthetic dataset for the demo. No real emails, invoice postings, payments, formal demands or credit notes. Keep demo state isolated per visitor.
