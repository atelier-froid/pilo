# Pilo · Atelier Froid

[Product specification](SPEC.md) · [Business case](BUSINESS.md) · [Collections checks](COLLECTIONS.md)

Planning opens in **Tableau**. Each visit appears once, with conflicts flagged even when a part is missing. Select a card for the map and actions, or switch to **Liste**. Use **Filtres** to combine priority, technician, visit type, column and blockers with search, branch and date. The two views share the same selection criteria. Workflow actions move the cards. The replay uses the synthetic Brévane export, Paris local time and simulated messages. Each guest has a separate in-memory workspace. Share the customer QR link to follow one visit in another browser.

## Language

Pilo reads the browser’s ordered language preferences on each request. French and English regional variants are supported. If neither language is requested, Pilo uses French. Change your browser’s preferred language and reload to switch. A customer following a shared link uses their own browser settings.

The examples below use French. Times stay on the Paris replay clock and dates use day/month order. Source records, notes, simulated messages and PDF documents keep their original wording.

Use `{{ _('Prendre rendez-vous') }}` for interface text and add the English wording to [the catalog](translations/en.json). Keep form values and replay keys stable. Pass variable values as named placeholders, for example `{{ _('Échéance sous {days} jours', days=window) }}`.

## Rehearse the demo

1. Open **Rendez-vous → Choisir un profil de démonstration** and select Premium. Copy the simulated code, select the site and choose EQ-275562. Report “Ne fait plus de glaçons” with goods at risk. Compare the four-hour window with the Maison Morel tariff.
2. Open **Simulation → Conflit E054**. Confirm two units with delivery before 4 December. The P1 visits take the holds. Reset in the simulation menu to compare one unit.
3. In **Simulation**, select **Passer au 4 déc. à 15 h 10** to open Maison Morel. Send the tracking link, open it in a second tab, confirm pickup in **Terrain** and add 15 minutes to the preceding stop. Depart and arrive. Location is simulated. The route and travel time are cached IGN estimates.
4. Open the field report, prepare and accept the quote with the buyer code, then choose **Début d’intervention**. Advance **Simulation** to 16:05 and choose **Fin d’intervention**. Confirm the installed part and both signatures. In **Finance**, select **Lyon · EBP** before batch approval and sending. Reset to 1 December for the historical queues.
5. In **Finance** distinguish first-reminder candidates from authorized sends. Confirm missing EBP history in the replay for LY-F2026-03641. Open **Plus → Suivi financier** to inspect DV26-01695, LY26-5211 and INT-IDF-2026-19110. Open **Plus → Pilote** for the measured baseline and proposal.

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

## Replay assumptions

- A booking holds capacity until a technician accepts. For a blocking Lyon ice-machine fault, open **Terrain** with the correct work order. Matching senior technicians have the first two minutes. Advance the clock before the five-minute expiry to see the expanded offer.
- Arrival slots bound the arrival time. The replay propagates estimated work and travel to later stops. The map uses cached IGN driving times between town or arrondissement centres. Maison Morel uses 20 minutes for the 6 km leg between Lyon 7e and Lyon 6e. Its estimate moves from 15:36–15:46 to 15:51–16:01 after the 15-minute delay. The 14-minute spec input remains a separate test. Where the route is unknown, the fallback is 44 minutes. Assignment comparisons still use conservative scheduling assumptions.
- The part suggestions use frequencies from completed Paris breakdowns before September 2026. A provisional hold gives way to confirmed demand. The source inventory is a snapshot. Confirm transfers and pickup separately.
- A tracking link lets the contact request changes and sign a report. A separate buyer link handles quotes and PDFs. Use the simulated inbox for a fresh code per decision. Typed names, warranty photos, supplier approvals and outbound communications are simulated.
- Keep the 219 blank Lyon reminder histories separate from the 623 explicit zeros in the 842 candidate invoices. Verify the blank field before enabling a first reminder.

### Offline map

The synthetic addresses do not reliably match real streets. The origin is the previous stop's district or the agency town. The destination is also approximate. Confirm both endpoints before using a route operationally. Identical areas and missing pairs show no route. The customer sees only the last portion while simulated sharing is active. The app makes no mapping requests during the replay.

Map data © IGN, 18–19 December 2026, [Licence Ouverte 2.0](https://www.etalab.gouv.fr/licence-ouverte-open-licence/). The 119 cached legs use [Géoplateforme geocoding](https://cartes.gouv.fr/aide/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/geocodage/) and [BD TOPO driving routes](https://cartes.gouv.fr/aide/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/calcul-itineraire/) for the fastest car journey without traffic. Distances are rounded to metres and durations up to whole minutes. No names, street addresses or job references are needed to obtain them.

The offline backgrounds use [Plan IGN](https://data.geopf.fr/tms/1.0.0/PLAN.IGN/metadata.json) road, rail, water, built area and vegetation layers at zoom 12. Lines in `roads.json` are simplified in Web Mercator pixel coordinates at 896 pixels per tile, starting at tile (2070, 1405) for Paris and (2101, 1459) for Lyon.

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

### Browser journeys

Install `pip install -r requirements-browser.txt` in the same environment. With Chrome installed, run `python -m pytest -q e2e`. Alternatively run `playwright install chromium` and set `PILO_BROWSER=chromium` for the tests. Each run starts a private local server on a free port. Separate desktop and phone contexts share only the links sent through the demo.

The terminal summary counts distinct form action values attempted across those contexts. It includes cancelled and offline submissions. It does not measure successful outcomes, unique button instances or links. The tests check the results separately.

Use **Simulation** for the three reference visits, the clock and a confirmed reset. **Plus** groups customer verification, leak checks, financial follow-up and pilot figures. On phones, **Menu** opens all sections. Open a report from its assigned visit after arrival.
