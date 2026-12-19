# Pilo • Dispatch & Field

**Product specification · Brévane Froid & Cuisine · Paris and Lyon · 19 December 2026**

> « Quand est-ce que le technicien arrive ? Et est-ce qu’il a la bonne pièce ? »

Pilo gives the dispatcher, technician and customer one answer that changes as the day unfolds. A single work order ties the approved scope to the assigned technician, reserved parts, arrival estimate, signed service report and invoice draft. The office can follow a repair across multiple visits without retyping the job.

**Pilot objective.** Give the customer a reliable arrival window, prevent avoidable trips and get completed work to billing the same day. Use the existing 44 Paris and 18 Lyon technicians, phones and business systems. All user-facing copy is in French. The following describes the proposed build and its acceptance criteria.

## What goes wrong today

The [Paris dispatcher](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/06_planificateur_idf.md) estimates 90 minutes a day answering arrival questions and another hour rescheduling visits when parts arrive. The [Lyon dispatcher](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/07_planificatrice_lyon.md) collects paper reports and sometimes cannot see contract coverage. Paris already has a [mobile reporting app](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/deploiement_app_terrain_2025-10.md). Reuse its reports when available.

The [organizer export](https://github.com/abhinxx/kaoly-hackathon-2026/tree/c15718258f037136489e2aea5a8225390ad3687d/data) gives two baselines for Lyon.

- From 1 December 2025 through 30 November 2026, 6,232 distinct completed visits include 1,360 returns. Among the 6,102 with usable entry dates, the median time from visit to office entry is seven calendar days. This measures reporting delay, not payment delay.
- Of 47 Lyon appointments in the 1–5 December schedule, 20 are return visits and six await a part. Some returns require a diagnosis first. Measure preventable trips separately.

## Design and screen flows

Start with the Lyon technician who sometimes [leaves paper reports in the van](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/09_technicien_junior_lyon.md). Give them one large primary action at a time. Follow the [Pilo visual direction](outputs/pilo-design/01-brand.png). Use navy text, orange for the next action and a labeled green check for a completed step. Test at 390 × 844 with touch targets of at least 44 px.

![Technician screens showing departure, time updates and the service report](outputs/pilo-design/02-tech.png)

| Moment | Screen | What changes |
|---|---|---|
| Before booking | [Quote, approval and appointment](outputs/pilo-parcours/01-devis-rendez-vous.png) | The customer sees the itemized price before choosing an available slot. |
| Assignment | [Compare technicians and accept a mission](outputs/pilo-parcours/02-affectation.png) | Include pickup time when explaining why the nearest technician may arrive later. |
| Missing part | [Stock lookup and transfer request](outputs/pilo-parcours/03-piece-manquante.png) | Show depot quantities and keep the visit pending until receipt is confirmed. |
| Delay and departure | [Customer tracking](outputs/pilo-design/03-client.png) | Update the estimate first. Reveal the map only on the final leg. |
| Office coordination | [Dispatcher map and work list](outputs/pilo-design/04-dispatch.png) | Show the delayed visit, outstanding part and signed job awaiting billing together. |
| Closeout | [Two signatures and an invoice draft](outputs/pilo-parcours/04-signatures-facture.png) | Reconcile the installed part, minimum labor and return travel against the approved quote. |

These are illustrative screen states. Travel times, signatures, offers and stock confirmations shown in them are example inputs. The hosted demo must calculate each decision from the selected records and actions.

## One work order, three views

| Who | What they see | What they can do |
|---|---|---|
| Dispatch · desktop | Paris/Lyon board, day map, technician workload, part status, deadlines and exceptions | Review a quote, propose an assignment, confirm stock, handle delays, reassign and review billing |
| Technician · phone | Today’s stops, assigned machine, symptoms, previous diagnosis, pickup and next action | Accept or decline, confirm pickup, start travel, update remaining time, report the outcome and sign |
| Customer · phone | A private link to their quote, appointment, arrival window, last update and report | Accept or decline a quote, request a change, acknowledge the visit and view their own documents |

Use the board for coordination. The technician opens directly on the next action. The customer needs no app install or account. The customer link covers one job and grants no access to the fleet, other customers or internal notes.

## Workflow

```mermaid
flowchart TD
  A[Request or existing job] --> B{Approval required?}
  B -->|Yes| C[Draft quote and collect approval]
  C -->|Accepted| D[Plan visit]
  C -->|Declined| X[Close or revise quote]
  B -->|Covered or authorized| D
  D --> E{Ready for this visit?}
  E -->|Missing required part| F[Reserve, transfer or request purchase]
  F -->|Receipt confirmed| D
  E -->|Yes| G[Offer to eligible technician]
  G -->|Decline or timeout| D
  G -->|Accepted| H[Confirm window and update ETA]
  H --> I[Travel and arrive]
  I --> J[Complete form and collect signatures]
  J -->|Follow-up needed| B
  J -->|Resolved| K[Check coverage and draft invoice]
  K --> L[Finance review and handoff]
```

### 1. Request and quote

Start from an incoming request, existing scheduled visit or accepted quote. Match the branch, customer, equipment, original visit and contract valid on the service date. Show the source of each match. Ask staff to resolve ambiguous machine descriptions or duplicate customers.

For known work, prepare an itemized quote from approved labor, travel and catalog prices. Route quotes above €20,000 to the CEO for review. A customer acceptance creates exactly one planned intervention for that quote version. A decline stops scheduling. A changed scope requires fresh approval. Keep the customer's signature on the service report separate from price approval.

For an emergency or unclear fault, allow an authorized diagnostic visit first. A technician can request a repair or replacement quote from the same work order. Never hold an already authorized urgent visit behind a quote for unknown parts.

### 2. Dispatch and inventory

1. Filter by working hours, availability, confirmed skills, service area and ability to meet the appointment and contract deadline. Require dispatch review when skills or availability are unknown. Account for travel between adjacent jobs.
2. Compare eligible plans by earliest feasible arrival including pickup time, then by part readiness, experience with the machine and disruption to later jobs. Show the top options, time breakdown and reasons for exclusions. Dispatch can override with a recorded reason.
3. Check required parts in the assigned van, nearby vans, local depot and other branch. Verify unreserved quantity and transfer time. Reserve each unit once against a visit. If unavailable, prepare a priced purchase request for approval. Receipt triggers a scheduling review. A reserved unit still needs pickup confirmation before departure. A diagnostic visit can proceed without a speculative part.
4. Notify the selected technician in the app. Proposed acceptance limits are 5 minutes for P1, 30 minutes for P2 and 12 hours for planned P3 visits. Shorten them when needed to preserve the latest feasible departure. Escalate immediately if no plan meets the deadline. Premium P1 has a four-hour response commitment.
5. On rejection or expiry, invalidate the offer and propose the next eligible technician. Revalidate inventory on reassignment. Never let a late acceptance create two assignments. Retain the original deadline.

### 3. Arrival estimates and location sharing

**Before departure.** Show the booked slot and an estimated window once the technician accepts and prerequisites are confirmed. If a part is outstanding, show *En attente de pièce* and the next update instead of a countdown. A technician can tap *Encore 15 min* or *Encore 30 min* on the current job. Recalculate affected stops immediately.

**While driving.** On *Je pars*, request foreground location permission. Use a fresh position when available. Start with the previous scheduled stop or depot as an explicitly estimated origin if necessary. The dispatcher sees the source and timestamp. The customer sees the approaching technician only on the final leg to their site, with an approximate marker and arrival window. Never disclose another stop or its address.

**On arrival.** *Sur place* stops location sharing and removes the customer marker. Also stop on cancellation, reassignment, withdrawal of permission or session expiry. Discard the last fix when tracking ends. Keep status timestamps for performance measurement. No route history or off-duty tracking.

| Signal | Proposed behavior |
|---|---|
| Address | Use [IGN geocoding](https://cartes.gouv.fr/aide/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/geocodage/). Flag uncertain results for confirmation. A district estimate must be labeled approximate. |
| Travel | Use [IGN driving routes](https://cartes.gouv.fr/aide/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/calcul-itineraire/) for each remaining leg. Cache by origin and destination. Treat durations as estimates without live traffic. |
| Location updates | While traveling, refresh at most every 30 seconds. Recalculate after meaningful movement, a changed stop, pickup, delay or reassignment. Ignore out-of-order fixes. |
| No signal | After two minutes without a fresh fix, hide the moving marker and show *Dernière estimation à …*. On routing failure use the last valid window with its timestamp, or show *Horaire à confirmer*. Manual status updates still work. |
| Customer updates | Show confirmation, departure, roughly 15 minutes away, delay, arrival, signed report and invoice availability. Notify once per milestone or material change. Alert dispatch if the promised latest arrival is at risk. |

**Calculation.** Start at the current time. Add remaining work and closeout at the previous stop, any wait for access or pickup, pickup handling and driving time on the remaining legs. Respect the earliest agreed access time. Never count a completed leg twice. Keep the booked slot visible separately. The pilot displays a ten-minute range around the estimate and flags a delay when the range exceeds the slot or moves later by at least ten minutes. These are adjustable product assumptions.

**Worked example.** At 15:10 the previous job has 18 minutes left, plus three minutes to sign and 14 minutes to drive. Show *Arrivée estimée entre 15 h 30 et 15 h 40*. Adding 15 minutes to the current job shifts the window to 15 h 45–15 h 55. Send one delay update. These sample durations are test inputs. The app must compute its own result.

### 4. Mobile report and signatures

Prefill the work order, machine, technician, timestamps and reserved part. Let the technician correct elapsed work time, confirm parts actually used and quantities, add an optional photo or short note, and select an outcome. No dictation required.

| French action | Result |
|---|---|
| Réparé | Confirm work, decrement consumed stock once, release unused reservations and prepare billing after both signatures. |
| Pièce manquante | Record the reference or flag it for identification. Create a supply task and a linked return visit. |
| À revoir | Record the reason and route to a qualified colleague. Keep the work order open. |
| Remplacement nécessaire | Start a replacement quote with the diagnosis attached. |
| Client absent | Record the attempted visit and request rescheduling. Apply the absence rule for finance review. |

The technician signs the visit report. The customer reviews the work, parts and time before signing on the device or private link. Missing or disputed signatures create a follow-up for the office. Keep the signed version immutable. A corrected report requires renewed acknowledgement. Save an offline draft if connectivity drops and retry once connected without duplicating stock consumption or invoices.

### 5. Billing handoff

Apply the [contract terms](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/conditions_contrats_2026.md) and [rate card](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/grille_tarifaire_2026.md) to verified work. Show each calculation and its source. Use integer cents, display HT and TTC separately and check existing invoices before creating a draft.

- On a first breakdown all active plans include travel. Confort and Premium include labor. Premium includes parts. Out-of-contract travel is €79 in Paris or €69 in Lyon. Labor is €92 or €86 per hour respectively, with a one-hour minimum and each started half-hour billed.
- Never bill travel twice. Return labor is chargeable only outside a contract. Verify parts against the approved scope and catalog. Flag possible manufacturer claims separately. A contract customer pays nothing for absence. Review out-of-contract travel charges for an absence.
- Route unknown coverage, ambiguous prior bills, changed prices or a disputed report to finance. A fully covered repair closes with a service record. Flag unsigned or unbilled work before month-end and the six-week cutoff.
- Finance approves the handoff to Sage in Paris or EBP in Lyon. A production invoice appears after the accounting system confirms issuance. In the demo show a labeled draft and a simulated handoff only.

## Data and synchronization

Read the [source dictionary](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/SCHEMA.json). Use branch-qualified source IDs, employee numbers and equipment IDs. Parse Lyon semicolons, comma decimals and mixed dates. Deduplicate Paris visit IDs. Keep uncertain initials, missing job references and free-text equipment names visible for review.

| Source | Purpose |
|---|---|
| CRM, equipment, contracts and quotes | Site, machine, coverage, approved scope and price |
| Planned and historical interventions, staff roster and schedule | Prior stop, work remaining, attendance, priority and linked return visits |
| Parts catalog, vans, depots and usage | Availability snapshot, pickup, cost and consumption |
| Sage and EBP invoice extracts | Detect prior billing and hold uncertain matches |

One work order has many visits. Each visit owns its offers, assignment, reservations, ETA and signed report. Record changes with an actor, time, source and version. Publish accepted updates to all three views within five seconds under normal connectivity. Reject stale actions, reload current state on reconnect and deduplicate retries. Use job-scoped, expiring customer links and revoke tracking access when the assignment changes.

The export contains no live GPS feed, supplier confirmations or actual signature events. Run a labeled replay with a controllable clock in Europe/Paris. Keep imported rows untouched. Isolate each judge’s session and share only its role links. Use a consenting test phone or clearly labeled simulated locations. Show live routing, cached estimates and manual inputs distinctly. Never send messages to dataset contacts, buy parts, post invoices or process payments.

## Three-minute live demo

| Time | Show on the hosted app |
|---|---|
| 0–30 s | Open the 4 December Lyon board. Two 15:30 return jobs require the same controller. One has a receipt and one still needs a part. |
| 30–65 s | Inspect the part and previous stop. Confirm pickup for the ready job, accept on the phone and open the customer link. |
| 65–105 s | Extend the previous visit by 15 minutes. Watch both ETAs change. Start the final trip and show the tracking state and timestamp. |
| 105–150 s | Arrive, confirm the part, sign twice and show the invoice draft. Contrast the Paris contract case. |
| 150–180 s | Show the delayed job still awaiting its own part, the reporting baseline and the pilot offer. |

### Source cases and acceptance tests

| Action | Required result |
|---|---|
| Open Lyon `PLAN-2026-0031` | Maison Morel Nord 54, `EQ-272478`, original `LY26-5545`. Technician `E099` has `PLAN-2026-0048` immediately before this 15:30–17:30 visit. The prior stop is an estimated origin. |
| Compare `PLAN-2026-0001` | Both jobs require `REGUL-KAL-100`. The latter awaits delivery. Depot snapshot shows 0 in Lyon and 3 in Paris. Verify transfer availability and timing. Never reuse the first job’s received unit. |
| Accept a generated quote twice | Only one new visit exists. Pending or declined proposals cannot start ordinary billable work. |
| Expire an offer, then accept it | Only the current offer can win. The old technician cannot update the job or share a position. |
| Delay the preceding visit, then deny location permission | The window changes once across views. Manual departure remains possible. No fabricated live marker appears. |
| Mark arrival, then submit the signed form twice | Tracking ends. One report, one stock movement and at most one draft exist. A missing signature holds billing. |
| Open Paris `PLAN-2026-0008` | Return to `EQ-110282`, active Confort `CT-IDF-0155`. Exclude travel and labor. If one approved `COMP-KAL-114` is installed, its catalog price is €718.11 HT before adjustments. |
| Open a second guest session or an expired link | No other visitor’s changes or coordinates are visible. Reset restores the original schedule and invalidates old links. |

## Delivery and business case

**Hackathon priority.** Ship the Lyon sequence above, the Paris pricing check, one simple quote approval and a working guest reset. Use a single hosted app with three views. Keep external notifications in an in-app outbox. Supplier ordering, accounting writeback, background GPS, traffic feeds, predictive maintenance and payment collection come after the pilot.

**Offer to Marion.** Proposed 30-day pilot for both branches at **€990 HT**, including setup, training and support. Offer continuation at €990 HT per month by explicit agreement, or €11,880 HT over 12 months. Confirm required spending approvals before commitment. No staffing change or guaranteed savings. The earlier €690 Paris-only model does not establish a two-branch return.

Compare similar routes and workdays before and during the pilot. Track arrival inquiries per 100 visits, actual arrivals inside the departure estimate, visits without an estimate, trips blocked by missing parts, median report delay, signed jobs reaching billing the same day and disputed invoice rate. Keep the original estimate for scoring even after later updates. Separate faster invoicing from cash collected.

At €100 incremental contribution per additional paid repair, ten extra repairs per month cover the subscription alone. Include any lost return labor, extra logistics and overtime before claiming net benefit. Renew only if verified incremental contribution and avoided costs cover the full pilot cost without worse service.

### Baseline and first-year forecast

Use the 12 months ending 30 November 2026. Filter service invoices by issue date and match each positive invoice to one completed visit by branch, exact job reference and customer. Exclude duplicate references and invoices dated before the visit. The [billing comparison](outputs/pilo-design/05-business.png) shows a median of 15 calendar days in Lyon (3,518 matches) and two in Paris (13,803). Among 2,897 Lyon records with an entry date between visit and invoice, the median delay from entry to billing alone was nine days. Assign each signed report to a finance reviewer and flag unresolved drafts the following day.

The two service queues logged 4,758 answered calls with notes about arrival or delay (1,950), parts (1,847) or a missing appointment date (961). They took 234.5 hours. Pilot targets are a Lyon median of seven days or less to invoice and 25% fewer such calls per 100 visits, with no increase in disputes. At unchanged volume this would free about 59 hours annually. Count any time converted into paid work only once.

| Scenario | Additional paid repairs per year | Annual net benefit after subscription |
|---|---:|---:|
| Downside | 36 | −€9,880 |
| Base | 230 | €6,300 |
| Upside | 517 | €31,780 |

Each scenario applies €100 contribution per additional repair and the full €11,880 two-branch fee. At €20 less billed labor per avoided visit, preventing 80, 241 or 402 returns reduces billing by €1,600, €4,820 or €8,040 respectively. These are illustrative estimates, subject to demand, logistics costs and staff availability.

The base case models Paris productivity only. Avoiding 15% of 1,606 matched parts returns, reducing other travel by 3% and saving two minutes on 70% of remaining reports would free about 1,036 hours. Converting half into paid work at 2.25 hours per repair yields 230 additional repairs. After the modeled loss of return labor, break-even rises to 167 extra repairs a year, about 14 per month.

Lyon’s matched invoices total €875,215.27 including VAT. Moving each issue date up to seven days earlier, never earlier than two days after service, could release roughly €16,088 in working capital if payment dates shift equally. Sum invoice value times days saved and divide by 365. Exclude this timing benefit from annual profit.

**Submission.** Two teammates, a publicly testable guest URL, public repository, demo link and workflow diagram. Include the team name and links at the top of the README and submit the chart separately. Verify in a signed-out browser before the 17:30 Paris deadline. Follow the [submission rules](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/docs/04-rules-and-submission.md) and [judging criteria](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/docs/05-judging-and-scoring.md).

## Archived concepts

The [billing and collections architecture](pilo-architecture.png) and [invoice dispute walkthrough](pilo-invoice-dispute.png) document the earlier collections proposal. The active demo follows the dispatch and field workflow above.
