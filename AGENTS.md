# Pilo

Coordinate Paris and Lyon dispatch, customer arrival estimates and signed field reports through one work order. See [the spec](SPEC.md) for product decisions and real fixture IDs.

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
