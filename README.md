# Pilo · Atelier Froid

[Product specification](SPEC.md) · [Collections checks](COLLECTIONS.md)

Open the dispatch board to review appointment conflicts and missing parts. The replay uses the synthetic Brévane export, Paris local time and simulated messages. Each guest has a separate in-memory workspace. Share the customer QR link to follow one visit in another browser.

## Rehearse the demo

1. Open **Rendez-vous** and select Premium. Copy the simulated code, select the site and choose EQ-275562. Report “Ne fait plus de glaçons” with goods at risk. Compare the four-hour window with the Maison Morel tariff.
2. Open **À traiter → Conflit E054**. Confirm two units with delivery before 4 December. The P1 visits take the holds. Reset in the simulation menu to compare one unit.
3. Choose Maison Morel. Advance to 4 December at 15:10. Send the tracking link, open it in a second tab, confirm pickup in **Terrain** and add 15 minutes to the preceding stop. Depart and arrive. Location and travel time are simulated.
4. Open the field report, prepare and accept the quote with the buyer code, check installed quantities and sign as technician and customer. Review the handoff in **Finance**. Use **Simulation** to reset to 1 December for the historical queues.
5. In **Finance** distinguish first-reminder candidates from authorized sends. Confirm missing EBP history in the replay for LY-F2026-03641. Open **Suivi financier** to inspect DV26-01695, LY26-5211 and INT-IDF-2026-19110. Open **Pilote** for the measured baseline and proposal.

```mermaid
flowchart LR
  A[Customer verification] --> B[Price or contract]
  B --> C[Feasible slot]
  D[Roster and inventory] --> C
  C --> E[Dispatch and pickup]
  E --> F[Customer ETA]
  F --> G[Signed report]
  G --> H[Branch review]
  H --> I[Simulated issue and collection]
  B --> J[Sales follow-up]
  G --> K[Warranty and missing bills]
```

## Local demo

Use Python 3.13 and the pinned organizer data. Run from this directory.

```sh
mkdir -p .local/event
gh api repos/abhinxx/kaoly-hackathon-2026/tarball/c15718258f037136489e2aea5a8225390ad3687d | tar -xz -C .local/event --strip-components=1
python3.13 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
flask --app app run --port 5055
```

Open http://127.0.0.1:5055 in a browser. Use a second tab for a local QR link. A second device requires a reachable origin. Run a single process. Restarting clears all guest data. The role switcher and SMS inbox simulate staff and customer decisions. This is a demo for synthetic data only.

Run `ruff check . && mypy --check-untyped-defs *.py && python -m pytest -q`. Run `python -B evidence.py` to verify the historical collections baseline.
