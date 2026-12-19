# Pilo · Atelier Froid

[**Live app**](https://pilo-atelier-froid.vercel.app/booking) · [**Three-minute demo**](DEMO.md) · [**Pitch slides (PDF)**](docs/pilo-pitch.pdf) · [Workflow chart (PNG)](docs/pilo-workflow.png) · [Editable SVG](docs/pilo-workflow.svg)

![How Codex worktrees and DeepSeek review helped build Pilo, followed by two runtime examples of parts prediction and invoice reconciliation](docs/pilo-workflow.png)

- **How we built Pilo.** Parallel worktrees covered [booking](https://github.com/atelier-froid/pilo/pull/11), [field service](https://github.com/atelier-froid/pilo/pull/13) and [finance](https://github.com/atelier-froid/pilo/pull/12). Independent review checked the [business rules](SPEC.md). A [four-tab browser test](e2e/test_live_tabs.py) follows a delay through to a signed visit and a €428.66 draft.
- **How Pilo predicts parts.** The [frequency model](predictions.py) ranks parts used on similar past repairs. For [PLAN-2026-0146](https://pilo-atelier-froid.vercel.app/?job=PLAN-2026-0146), the leading part appeared on 10 of 169 comparable visits. Its 5.9% frequency falls below the default 60% threshold for a provisional hold.
- **How Pilo reconciles records.** The [office queue](reconcile.py) uses deterministic checks. When a job ID is missing, eligible repairs are compared with invoices by branch, customer identifier, amount before VAT and date. For [LY26-5211](https://pilo-atelier-froid.vercel.app/office?job=LY26-5211), Finance must verify the €241 candidate before acting.

[Product specification](SPEC.md) · [Business case](BUSINESS.md) · [Collections checks](COLLECTIONS.md)

## What Pilo is

Every repair passes through four people: the customer, the dispatcher, the technician and finance. Each works in a different tool, so information gets lost. Customers call to ask when the technician will come, technicians arrive without the right part, and some repairs are never billed.

Pilo gives all four the same job record, from the request to the payment. It learns from past repairs to set the urgency, predict the part needed and send the technician who can arrive soonest with it. After the repair, it prices the invoice and catches anything left unbilled.

On Brévane's own data, that recovers about **€544k a year with the same staff**. See the [business case](BUSINESS.md).

## Ten problems Pilo helps Brévane solve

[Lire en français](#version-française)

### Before and during the visit

1. **When will the technician arrive?** In one year, the service desk answered **7,739 calls asking for updates** and missed **15%** of all incoming service calls. Pilo recalculates the arrival window at each step using the median duration for that type of job and IGN travel times. Customers can follow the estimate from a link on their phone.

2. **Urgent repairs wait too long.** In Paris, the median wait for a P1 repair is **17 hours**. Drawing on more than **24,000 past repairs**, Pilo estimates urgency from the symptoms the customer describes and whether goods are at risk. It offers only slots that meet the contractual response time.

3. **The right part may be in another van.** In one year, **4,355 visits** ended with a part to order. In **43%** of the recent Paris cases studied, another van carried the part in the November inventory snapshot. Pilo predicts likely parts from the equipment type, brand and symptoms, then checks nearby vans and depots. It reserves confirmed parts and places provisional holds on high-confidence predictions.

4. **Difficult repairs benefit from experience.** In Paris, junior technicians resolved about **64%** of breakdowns on the first visit, compared with **72%** for seniors. Pilo scores each job’s difficulty and offers complex repairs to senior technicians in the relevant trade first.

### From the signed report to payment

5. **Completed work goes unbilled.** Matching work orders against active contracts and Sage and EBP invoices flagged **417 visits in Lyon and 230 in Paris** without a matching invoice, worth an estimated **€133k before VAT**. Pilo prepares a draft invoice from the signed report for billable work.

6. **Parts can disappear from the invoice.** In Lyon, **306 invoices** matched the base price even though the technician’s notes mentioned parts. The potential gap is **€58k before VAT**. Pilo extracts part references from the notes and flags discrepancies for review. Staff check the signed report and contract before adding any charge.

7. **Customers get billed for covered work.** In Lyon, **214 visits** were billed despite full contract coverage. Accounting also received **421 complaints** about Lyon invoices. Pilo checks the specific machine, the contract in force on the service date and the applicable rate card.

8. **Warranty deadlines pass unnoticed.** For **80 replacements**, the filing window closed with no matching claim on record. Pilo checks the installed part, commissioning date and manufacturer’s rules, then counts down the **60 days** from replacement. It automatically emails complete claims where the manufacturer accepts email and routes other cases to finance.

9. **Overdue invoices go unchased.** On 1 December 2026, **623 Paris invoices** worth **€544k including VAT** were at least 13 days overdue with no recorded reminder. In the historical sample, **7%** remained unpaid without a reminder, compared with **0%** after one to three reminders. Pilo follows Brévane’s reminder schedule, applies approval rules and pauses when a customer disputes an invoice.

10. **Equipment outside maintenance contracts misses leak checks.** Brévane’s records show **1,484 machines** outside contract coverage were overdue. Pilo compares the refrigerant charge with the applicable threshold, checks the last inspection date and suggests adding the check to a visit already scheduled at that site.

Figures come from Brévane’s synthetic records. See the [calculations](business_evidence.py), [time periods and assumptions](SPEC.md) and [business case](BUSINESS.md). The demo simulates all outbound messages.

### Version française

<details>
<summary>Dix problèmes que Pilo aide Brévane à résoudre</summary>

### Avant et pendant l’intervention

1. **Quand le technicien arrivera-t-il ?** En un an, le SAV a répondu à **7 739 appels de suivi** et manqué **15 %** de l’ensemble des appels. Pilo recalcule l’heure d’arrivée à chaque étape à partir de la durée médiane du type d’intervention et des temps de trajet IGN. Le client suit l’estimation depuis son lien.

2. **Les urgences attendent.** À Paris, le délai médian avant le début d’un dépannage P1 atteint **17 h**. À partir de plus de **24 000 dépannages** passés, Pilo classe l’urgence selon le symptôme décrit et le risque pour les marchandises. Il propose uniquement les créneaux compatibles avec le délai du contrat.

3. **La bonne pièce est parfois dans le fourgon d’un collègue.** En un an, **4 355 interventions** se sont terminées avec une pièce à commander. Dans **43 %** des cas récents étudiés à Paris, la pièce figurait dans le stock d’un autre fourgon lors de l’inventaire de novembre. Pilo prédit les références probables selon la machine, la marque et le symptôme, puis cherche le stock disponible le plus proche dans les fourgons et les dépôts. Il réserve les pièces confirmées et pose une réservation provisoire si la prédiction est suffisamment fiable.

4. **Les pannes difficiles demandent de l’expérience.** À Paris, les juniors résolvent environ **64 %** des dépannages dès la première visite, contre **72 %** pour les seniors. Pilo évalue la difficulté et propose d’abord les interventions délicates aux seniors du métier concerné.

### De la fin des travaux au règlement

5. **Des interventions restent sans facture.** Le rapprochement des interventions, des contrats en vigueur et des factures Sage et EBP fait ressortir **417 interventions à Lyon et 230 à Paris**, soit environ **133 k€ HT** à vérifier. À partir du rapport signé, Pilo prépare un brouillon de facture pour les travaux facturables.

6. **Des pièces peuvent manquer sur la facture.** À Lyon, **306 factures** correspondent au tarif de base alors que les notes mentionnent des pièces, soit **58 k€ HT potentiels**. Pilo extrait les références des notes, compare le montant facturé au tarif attendu et signale les écarts. Le rapport signé permet de vérifier la pose et la prise en charge avant toute correction.

7. **Des travaux couverts par contrat sont facturés.** À Lyon, **214 interventions couvertes** ont été facturées. La comptabilité a aussi reçu **421 contestations** de factures lyonnaises. Pilo vérifie la machine dans le parc, la validité du contrat à la date de l’intervention et la grille tarifaire applicable.

8. **Les délais de garantie expirent.** Pour **80 remplacements**, le délai a expiré sans demande retrouvée. Pilo rapproche la pièce posée, la date de mise en service et les règles du fabricant. Un compte à rebours suit les **60 jours** après le remplacement. Pilo automatise l’envoi par courriel lorsque le dossier est complet et confie les autres cas à l’équipe financière.

9. **Les retards de paiement s’accumulent.** Au 1er décembre 2026, **623 factures parisiennes** en retard d’au moins 13 jours restaient sans relance enregistrée, soit **544 k€ TTC**. Dans l’historique étudié, **7 %** des factures sans relance restaient impayées, contre **0 %** après une à trois relances. Pilo suit le calendrier de Brévane, applique les validations requises et suspend les relances en cas de contestation.

10. **Les contrôles d’étanchéité sont oubliés hors contrat.** Dans les données de Brévane, **1 484 machines hors contrat** ont dépassé leur échéance. Pilo compare la charge en fluide au seuil applicable et vérifie la date du dernier contrôle. Il propose le contrôle lors d’une visite déjà prévue sur le site.

Les chiffres proviennent des données synthétiques de Brévane. Voir les [calculs](business_evidence.py), les [périodes et hypothèses](SPEC.md) et le [bilan économique](BUSINESS.md). Dans la démo, les envois sont simulés.

</details>

## Using Pilo

Planning opens in **Tableau**. Each visit appears once, with conflicts flagged even when a part is missing. Select a card for the map and actions, or switch to **Liste**. Use **Filtres** to combine priority, technician, visit type, column and blockers with search, branch and date. The two views share the same selection criteria. Workflow actions move the cards. The replay uses the synthetic Brévane export, Paris local time and simulated messages. Each guest has a separate workspace. Share the customer QR link to follow one visit in another browser.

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

## Hosted demo

Run `python3 -B stage_demo.py` from a clean checkout after preparing the pinned data below. The command creates a new ignored staging directory containing the Flask runtime, translations, public assets and only the synthetic fixtures used by the demo. Link that directory to the Vercel project `pilo-atelier-froid`. Keep the repository private.

Connect a dedicated PostgreSQL database through the Vercel runtime variable `DATABASE_URL`. Keep the connection string in the hosting environment. The database holds one versioned snapshot per visitor, the customer link index and the persistent session signing key. Static historical records remain in the pinned export. Set `PILO_TEST_DSN` only for disposable PostgreSQL integration tests. Run browser tests against a disposable database with `DATABASE_URL` set.

Use `vercel deploy --prod --skip-domain` to stage the production build. Check `/healthz` for `postgresql`, exercise the [four-tab demo](DEMO.md), then promote the verified deployment. Use only synthetic inputs.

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

Open http://127.0.0.1:5055 in a browser. Use a second tab for a local QR link. A second device requires a reachable origin. Run a single process. With `DATABASE_URL` unset, guest data stays in memory and clears on restart. The role switcher and SMS inbox simulate staff and customer decisions. This is a demo for synthetic data only.

Run `ruff check . && mypy --check-untyped-defs *.py && python -m pytest -q`. Run `python -B evidence.py` to verify the historical collections baseline.

### Browser journeys

Install `pip install -r requirements-browser.txt` in the same environment. With Chrome installed, run `python -m pytest -q e2e`. Alternatively run `playwright install chromium` and set `PILO_BROWSER=chromium` for the tests. Each run starts a private local server on a free port. Separate desktop and phone contexts share only the links sent through the demo.

The terminal summary counts distinct form action values attempted across those contexts. It includes cancelled and offline submissions. It does not measure successful outcomes, unique button instances or links. The tests check the results separately.

Use **Simulation** for the three reference visits, the clock and a confirmed reset. **Plus** groups customer verification, leak checks, financial follow-up and pilot figures. On phones, **Menu** opens all sections. Open a report from its assigned visit after arrival.
