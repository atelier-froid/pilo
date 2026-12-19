# Pilo • Dispatch & Field

**Product specification · Brévane Froid & Cuisine · Paris and Lyon · 19 December 2026**

> « Quand est-ce que le technicien arrive ? Et est-ce qu’il a la bonne pièce ? »

Pilo gives the customer, dispatcher, technician and finance team one answer that changes as the day unfolds. A single work order ties the customer's request and approved scope to the assigned technician, reserved parts, arrival estimate, signed service report, invoice and payment follow-up. The office can follow a repair across multiple visits without retyping the job.

**Pilot objective.** Let any customer book a feasible slot for a described problem, give them a reliable arrival window, prevent avoidable trips and turn every signed report into an invoice draft the same day. Finance reviews drafts the same day, issues them within seven days, well before the month-end rule, and never lets work reach the six-week cutoff. Overdue invoices follow an automatic reminder schedule. Use the existing 44 Paris and 18 Lyon technicians, phones and business systems. Screens follow the browser’s preference for French or English, with French as the fallback. Outreach and signed documents remain in French. The following describes the proposed build and its acceptance criteria.

**First action for the customer.** Open *Prendre rendez-vous*, choose the machine and the problem from Brévane's catalog and pick one of the slots Pilo offers. A contact whose booking rights staff have not yet confirmed submits the request instead and receives slots once the office verifies it (see [Customer access](#customer-access)). Pilo derives the priority and deadline internally. The customer never chooses or sees a priority level.

**First action for dispatch.** Open *À traiter* to see which visits cannot go ahead, what Pilo has already protected and the decisions that need a person. A confirmed stock change or a technician delay should update the plan without anyone rebuilding the schedule.

**First action for the office.** Open [*À traiter → Suivi financier*](#financial-follow-up) to find a quote awaiting action, a completed repair missing a verified invoice or a part replacement nearing its warranty deadline. Each task stays attached to its original quote or visit.

**First action for finance.** Open [*Finance*](#invoicing-and-collections) to approve the day's invoice drafts, hand them to Sage or EBP and see what is overdue and due for a reminder, in euros.

## What goes wrong today

The [Paris dispatcher](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/06_planificateur_idf.md) estimates 90 minutes a day answering arrival questions and another hour rescheduling visits when parts arrive. The [Lyon dispatcher](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/07_planificatrice_lyon.md) collects paper reports and sometimes cannot see contract coverage. Paris already has a [mobile reporting app](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/deploiement_app_terrain_2025-10.md). Reuse its reports when available.

The [organizer export](https://github.com/abhinxx/kaoly-hackathon-2026/tree/c15718258f037136489e2aea5a8225390ad3687d/data) gives two baselines for Lyon.

- From 1 December 2025 through 30 November 2026, 6,232 distinct completed visits include 1,360 returns. Among the 6,102 with usable entry dates, the median time from visit to office entry is seven calendar days. This measures reporting delay, not payment delay.
- Of 47 Lyon appointments in the 1–5 December schedule, 20 are return visits and six await a part. Some returns require a diagnosis first. Measure preventable trips separately.

The customer side shows the same gap. Over the 24-month [Aircall export](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/telephonie/appels_aircall.csv), the two service queues tagged 17,527 calls as *suivi d'intervention*, more than the 14,862 tagged as new breakdowns. About 15% of service calls went unanswered, and 31% in Paris on Mondays from 08:00 to 10:00. In Paris a P1 breakdown waits a median of about 17 hours from request to start, against a same-day target. Only 37% of Premium P1 visits started within the four hours the contract promises.

Billing and collection leak money after the work is done. All figures below are recomputed from the export and detailed in [Invoicing, sending and collections](#invoicing-and-collections).

- **Lyon work without a matching invoice.** For visits from 20 October 2025 through 19 October 2026, whose six-week cutoff has passed, 417 billable visits have neither an invoice reference nor a plausible unreferenced invoice. At the rate card they total about €85,400 HT.
- **Covered work invoiced anyway.** Over the same period, 214 Lyon visits fully covered by a contract were invoiced, totaling €39,478 HT. The `compta@` mailbox received 421 complaints titled *Facture LY-F… — erreur*, all about Lyon invoices.
- **Receivables.** On 1 December 2026, €1.94M TTC of invoices are overdue. Of these, 623 Paris invoices worth €543,792 TTC are at least 13 days late with no reminder recorded. Another 219 Lyon invoices (€149,267 TTC) are as late, but their reminder count is blank, which means unknown.
- **Lyon parts to verify.** In the last 12 months, 306 resolved visits cite parts in notes and have an invoice matching the estimated base amount. Pricing the first reference once per visit gives a €58,346 HT scenario. Confirm installation and billing eligibility with the signed report before considering a charge.

### What interviews claim and what the data shows

| Claim | Data |
|---|---|
| Paris dispatcher: « On the first visit we fix 9 breakdowns out of 10 ». Operations director: « I'd say 80% » | First-visit resolution is 69% in Paris and 68% in Lyon |
| Lyon director: « We have half as many return visits as Paris » | Returns are 20.9% of Lyon visits and 20.5% of Paris visits |
| Customer service manager: « Half of the calls are to find out when the technician is coming » | 21% of answered service calls, 30% of those with a reason tagged |
| CEO: « I'm sure we bill everything we do » | 417 Lyon visits lack a matching invoice. Another review covers 306 invoiced visits with a part mentioned in notes |
| Collections: « The small invoices, I never get to them » | Overdue invoices with and without reminders have the same median amount, €260 |
| Field sales: « Our quotes go out in 48 hours. Well, that used to be the case » | Median of 6 days from request to sending |
| Service rep: « One request out of five arrives by email or WhatsApp » | Confirmed: 24% of Paris breakdowns |
| Lyon dispatcher: « two pairs of technicians with the same initials » | Four initials are shared at Vénissieux: MFR (2), LMA (3), DDE (2) and LDU (2) |

## Design and screen flows

Start with the Lyon technician who sometimes [leaves paper reports in the van](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/09_technicien_junior_lyon.md). Give them one large primary action at a time. Follow the [Pilo visual direction](outputs/pilo-design/01-brand.png). Use navy text, orange for the next action and a labeled green check for a completed step. Test at 390 × 844 with touch targets of at least 44 px.

![Technician screens showing departure, time updates and the service report](outputs/pilo-design/02-tech.png)

| Moment | Screen | What changes |
|---|---|---|
| Booking | Screen to design | The customer picks a machine and a symptom from the catalog, answers one factual question for a blocking fault and chooses among slots that meet the derived deadline. |
| Before booking | [Quote, approval and appointment](outputs/pilo-parcours/01-devis-rendez-vous.png) | The customer sees the itemized price before choosing an available slot. |
| Assignment | [Compare technicians and accept a mission](outputs/pilo-parcours/02-affectation.png) | Include pickup time when explaining why the nearest technician may arrive later. |
| Missing part | [Stock lookup and transfer request](outputs/pilo-parcours/03-piece-manquante.png) | Show depot quantities and keep the visit pending until receipt is confirmed. |
| Delay and departure | [Customer tracking](outputs/pilo-design/03-client.png) | Update the estimate first. Reveal the map only on the final leg. |
| Office coordination | [Dispatcher map and work list](outputs/pilo-design/04-dispatch.png) | Show the delayed visit, outstanding part and signed job awaiting billing together. |
| Closeout | [Two signatures and an invoice draft](outputs/pilo-parcours/04-signatures-facture.png) | Reconcile the installed part, minimum labor and return travel against the approved quote. |
| Finance | Screen to design | Approve clean drafts in one batch, review flagged drafts one by one, hand approved drafts to Sage or EBP and follow overdue amounts and reminders due today. |

These are illustrative screen states. Travel times, signatures, offers and stock confirmations shown in them are example inputs. The hosted demo must calculate each decision from the selected records and actions. In particular, the two technicians in the assignment mockup already have 15:30 slots. Replay their actual visits. To explore a reassignment, explicitly release the original slot in a labeled scenario and recheck all constraints.

## One work order, four views

| Who | What they see | What they can do |
|---|---|---|
| Customer · phone | Their sites, machines and coverage, offered slots, quote, appointment, arrival window, last update, report and invoices | Book a slot for a described problem, accept or decline a quote or an out-of-contract price, request a change, acknowledge the visit and view their own documents |
| Dispatch · desktop | Paris/Lyon board, day map, technician workload, part status, deadlines and exceptions | Review a quote, propose an assignment, confirm stock, handle delays, reassign and review billing |
| Technician · phone | Today’s stops, assigned machine, symptoms, previous diagnosis, pickup and next action | Accept or decline, confirm pickup, start travel, update remaining time, report the outcome and sign |
| Finance · desktop | Invoice drafts, issued invoices, receivables by age, reminders due, disputes and payments | Approve or correct drafts, hand them to Sage or EBP, approve formal notices, pause reminders and record a verified payment |

Use the board for coordination. The technician opens directly on the next action. The customer needs no app install. The customer identifies themselves as described in [Customer access](#customer-access). Each customer sees only their own sites and jobs. Their access never reaches the fleet, other customers or internal notes.

## Customer access

The [service representative](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/05_charge_clientele_sav.md) estimates 20 calls to scheduling each day just to check arrival times. Give the caller the same arrival window dispatch sees, even when they cannot open a link.

**Pilot proposal.** Dispatch and technicians sign in with their staff roles. Customers use a mobile browser without creating an account. Offer the same job link on every plan and for one-off repairs. Persistent access to equipment and history across jobs belongs in the [Premium portal](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/conditions_contrats_2026.md), which requires a separate sign-in and falls outside the pilot.

### Identifying the site before booking

For *Prendre rendez-vous*, verify a mobile number or email with a single-use code before showing saved sites. Staff can start from caller history. Aircall records 3,207 customer and mobile number pairs, covering 720 Lyon customers. Show these to staff as candidates to confirm, never as proof of authority. 434 distinct numbers are shared across customers. Offer a site picker only for sites where staff have confirmed this contact’s booking rights. Show machines and coverage only for the selected site. A shared mailbox, customer code or SIRET can help staff find a record but cannot establish authority. For an unknown or ambiguous match, collect the request without revealing records and route it to the office for verification. Once booked, open *Mon intervention* for that work order alone.

### Getting the link

1. **New request.** Anyone can open *Demander un devis* without a customer number. Collect a name, callback number or email, site, machine, description and optional photo. Return a reference immediately and offer a private status link. Until staff confirm the match and the contact’s authority, the link shows only *Demande reçue*. Never reveal existing customer records through the form.
2. **Call, email or existing booking.** Staff open or create the work order, confirm who should receive updates and record the preferred channel. Distinguish the on-site contact from the person authorized to approve prices or receive invoices. One person can have both roles.
3. **Delivery.** Choose *Envoyer le lien de suivi* to send a separate private link per recipient by SMS or email. Show the masked destination and delivery state to staff. If delivery fails or only a landline is available, offer a callback and record a follow-up for dispatch. Keep the booking and allow signing on the technician’s device.

Lyon accounts for 47 of the 190 [scheduled visits](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/interventions/interventions_planifiees.csv). For 17 of those visits, the [Lyon CRM](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/crm/clients_lyon_ebp.csv) lists only a phone number starting with `01`. The export has no email field. Match Vénissieux visits by `client_ref` → `Code` and confirm the recipient before delivery.

### Mon intervention

| What the customer sees | Next action |
|---|---|
| *Devis disponible* | The authorized buyer reviews the current itemized version, accepts, declines or requests a revision. |
| *Choisir un créneau* | After authorization, select an available slot for the planned visit. Recheck availability on confirmation. Keep any existing booking until a replacement is approved. |
| *Intervention confirmée* | Show the booked slot, latest estimate and update time. Offer *Demander un changement*. If a part blocks departure, show *Horaire à confirmer*. |
| *Technicien en route* | Show an approximate marker only during the final leg of the current assignment. Remove it on arrival or reassignment. Keep the work order available for a return visit. |
| *Compte rendu à signer* | The on-site contact reviews the work, time and parts and can sign or flag a disagreement. Keep price approval separate. |
| *Mes documents* | Allow authorized recipients to retrieve signed reports. Invoices stay with Sage and EBP, which send them. Keep billing drafts, internal notes, other stops and fleet data private. |

### Expiry and recovery

Limit each link to one recipient, their permitted actions and one work order. Check that scope on every page, update and download. For remote quote or out-of-contract price decisions, booking changes, signatures and document access, require a fresh single-use code sent to the confirmed contact. Bind the code to the action and current version. Opening a link alone never confirms anything.

For the pilot, expire links seven days after issue. On expiry, revocation or replacement, stop updates and invalidate sessions and codes associated with the old link. Show *Lien indisponible* with *Recevoir un nouveau lien* and a phone option, without revealing job details.

Send replacements only to a still-authorized contact at their confirmed destination. A revoked recipient cannot renew access. Staff must verify a new destination or recipient and withdraw the old access before reissuing. Log issuance, verification and revocation without recording usable links or codes in the activity history.

## Workflow

```mermaid
flowchart TD
  CB[Customer describes machine and problem] --> CE{Active contract or signed quote?}
  CE -->|Contract or quote| CP[Derive priority and deadline]
  CE -->|Neither| CO[Show out-of-contract price and collect acceptance]
  CO --> CP
  CP --> CS[Offer only slots that meet the deadline]
  CS -->|Slot chosen| A
  CS -->|No feasible slot| CA[Alert dispatch immediately]
  CA --> D
  A[Request or existing job] --> B{Approval required?}
  M[Schedule, stock or delay event] --> N[Recheck affected visits and competing claims]
  N --> O{Plan still feasible?}
  O -->|No| D
  O -->|Yes| P[Refresh arrival windows and outbox]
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
  C -->|Overdue or unanswered| Q[Sales review]
  J -->|Part installed| R[Check manufacturer warranty]
  R -->|Potential claim| S[Send automatically or open a claim ticket]
  L -->|No invoice confirmation| T[Reconcile with Sage or EBP]
  L -->|Issued and sent by Sage or EBP| U[Track due date and payment]
  U --> V{Paid by due date?}
  V -->|Yes| W[Close work order]
  V -->|No| Y[Reminder schedule, paused on dispute]
  Y -->|Formal notice due| Z[Finance approves or holds]
  Y -->|Payment recorded| W
```

### 1. Request, booking and quote

#### Customer booking

Pilo reads Brévane's external register of maintenance contracts and signed quotes. Today that means the contracts register and the Sellsy and EBP quotes. In the demo, read the exported [contracts](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/contrats/contrats_maintenance.csv) and [quotes](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/commerce/devis.csv). Treat a contract as valid only on dates between `date_debut` and `date_fin`, when the latter is set. Do not trust the installed base link alone. For example, the machines of `411LY2090` still point to Confort `CT-LY-1398`, which expired on 28 February 2025.

Every customer can request a visit. A verified contact whose booking rights staff have confirmed for the site picks a slot at once. An unknown or unconfirmed contact submits the same described request without seeing any records. Once the office verifies the site and the contact's authority, Pilo sends the slots through the job link. What a customer can book depends on their situation.

| Customer situation | What they can book | Price shown before booking |
|---|---|---|
| Active contract | Breakdowns, preventive visits and leak checks for machines linked to that contract. Essentiel includes one preventive visit per contract year. Confort and Premium include two. | Show the plan coverage and remaining allowance for the service date. Beyond the allowance, show the travel and labor rates and require acceptance before booking. Parts follow the plan. |
| Signed quote | Execution of that quote version. One accepted version creates exactly one visit. | The accepted amount HT |
| Neither | An out-of-contract breakdown or leak check | Travel €79 in Paris or €69 in Lyon, labor €92 or €86 per hour per started half hour with a one-hour minimum, parts at catalog price, leak check €145 or €135. The customer must accept before booking. That acceptance becomes the basis for the invoice draft. |

Over the last 12 months, in both Paris and Lyon, only 47% of breakdowns came from customers who currently hold an active contract or any accepted quote. The other 53% are fully billable out-of-contract work.

**Describing the need.** The customer taps choices instead of typing.

1. *Pourquoi venez-vous ?* Options are *Une machine est en panne*, *Entretien préventif* (contract only), *Contrôle d'étanchéité* and *Réaliser mon devis signé* (signed quote only).
2. *Quelle machine ?* List the customer's machines from the [installed base](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/parc/parc_equipements.csv) with a readable name, location and coverage badge. *Autre machine* asks for the type and brand and flags the request for review. This covers Lyon's free-text machines.
3. *Que se passe-t-il ?* Show the six most frequent symptoms for that machine family. These are drawn from customer wording in the [Paris visits](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/interventions/interventions_idf.csv), for example *Ne fait plus de glaçons*, *Glaçons creux ou petits*, *Fuite ou flaque au sol*, *Bruit ou vibration* or *Ne s'allume plus, disjoncte*. An optional photo and short note follow.
4. For a blocking symptom only, ask one factual yes/no question: *Avez-vous de la marchandise dans la machine, ou êtes-vous en plein service ?*

**Deriving the priority.** Apply the [2019 breakdown procedure](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/procedure_depannage_2019.md) internally.

| Derived priority | Rule | Target |
|---|---|---|
| P1 | Blocking symptom and yes to goods at risk or service stopped | Same day |
| P2 | Blocking symptom without that context, or a disruptive symptom | Within 24 hours |
| P3 | Preventive visit, leak check or execution of a signed quote | Next feasible slot |
| Inherited | Return visit after a part is received | Same priority as the original visit |

The Paris history supports this split, measured on about 24,800 non-cancelled breakdowns. Machine type, segment and channel barely change the P1 rate, which stays around 27%. The symptom does. Blocking wording such as *ne refroidit plus*, *plus de glaçons*, *ne s'allume plus* or *ne chauffe plus* was P1 about 62% of the time. Leaks, doors and noise were P1 1–2% of the time and P2 about 70%. Fault codes follow the same line. `ELEC-01`, `FROID-01`, `FROID-02`, `GLACE-01` and `CHAUD-01` are blocking. `FROID-03` to `FROID-05`, `GLACE-02`, `EAU-*` and `MECA-*` are disruptive. The yes/no question captures the procedure's goods-or-service criterion that separates the remaining cases.

**Deadline and slots.** Set the deadline to the earlier of the priority target and the [contract guarantee](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/conditions_contrats_2026.md). The guarantee is 48 business hours for Essentiel, 24 for Confort and four hours for a Premium P1. The guarantee applies to every breakdown covered by a contract, whatever its priority. Business hours are not defined in the export. The pilot assumes Monday to Friday, 08:00 to 17:30, for the guarantee clock and keeps this adjustable. Saturday is still a working day. The schedule holds 21 visits on Saturday 5 December 2026, including the E054 conflict.

Offer only the standard slots (08:00–10:00, 10:00–12:00, 13:30–15:30, 15:30–17:30) that end before the deadline. Each offered slot needs an eligible technician who is working that day on the [roster](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/rh/planning_techniciens.csv), has capacity in the planned schedule and can travel from the adjacent stop. A P1 sees same-day slots only. Saturday slots follow the Saturday roster. Outside these slots use the on-call technician (`astreinte`). Before booking, show the [50% labor surcharge](#6-billing-handoff) for Saturday or on-call work whenever labor is billable. Recheck the selected slot and require fresh approval if its price changes. If no slot meets the deadline, show no grid. Tell the customer the request has gone to dispatch and alert dispatch immediately. The chosen slot becomes a planned visit and follows the dispatch rules below.

#### Quotes

Follow [customer access](#customer-access) for intake and delivery. Start the sales clock at receipt, including requests entered by staff. Keep one history across revisions.

Start from an incoming request, existing scheduled visit or accepted quote. Match the branch, customer, equipment, original visit and contract valid on the service date. Show the source of each match. Ask staff to resolve ambiguous machine descriptions or duplicate customers.

For known work, prepare an itemized quote from approved labor, travel and catalog prices. Route quotes above €20,000 to the CEO for review. A customer acceptance creates exactly one planned intervention for that quote version. A decline stops scheduling. A changed scope requires fresh approval. Keep the customer's signature on the service report separate from price approval.

For an emergency or unclear fault, allow an authorized diagnostic visit first. A technician can request a repair or replacement quote from the same work order. Never hold an already authorized urgent visit behind a quote for unknown parts.

### 2. Dispatch and inventory

1. On Saturday the roster lists on-call technicians only. On 5 December all 14 are `astreinte`, so apply the Saturday surcharge once to billable labor only. Filter technicians by branch, the day's [roster](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/rh/planning_techniciens.csv) (`conge`, `maladie` and `formation` exclude them) and whether they can reach the slot in time. Estimate when a technician is free from their current and planned jobs. Use the median on-site time by visit type from Paris reports: 73 minutes for a breakdown, 52 for a return, 136 for a preventive visit and 47 for a leak check. Add routed travel between stops, with a 44-minute median as a fallback. The technician's *Encore 15 min* overrides the estimate. Require dispatch review when availability is unknown.
2. **Do not exclude anyone by trade or level.** The export defines no skill rule. On 22,700 completed Paris breakdowns, a refrigeration technician on an oven or a kitchen technician on a cold room resolved only 0–3 points less often than on their own trade. Seniority matters more: seniors resolved 72% at first visit, juniors 63–64%. Juniors also left an incomplete diagnosis four times as often (2.3% against 0.5%). Use trade and level to order the offer, never to remove an eligible technician.
3. **Flag difficult jobs.** Score each job from what is known at booking: machine type, symptom family and brand. Ice machines fail the first visit 41% of the time, dishwashers 37%, blocking symptoms 36% and disruptive symptoms 28%. Tested on September–November 2026, the 20% of jobs scored easiest failed 21% of the time and the hardest 20% failed 40%. The AUC is 0.59, so treat the score as a tie-breaker. Show it to dispatch and technicians only as an *Intervention délicate* badge, never as a percentage. Duration did not improve over the visit-type median (about 32 minutes of error either way), so keep the median.
4. **Offer in circles; the first to accept wins.** This mirrors today's practice: *je prends* appears 434 times in `#dispatch-idf` and 141 times in `#dispatch-lyon`.
   - For a difficult job or a blocking fault, the first circle holds seniors in the matching trade (refrigeration or kitchen). A blocking fault is never offered first to a junior.
   - Otherwise the first circle holds every eligible technician.
   - Open the second circle to the remaining eligible technicians after 2 minutes for P1, 10 for P2 and 2 hours for P3. These are adjustable values that stay inside the acceptance limits of 5 minutes for P1, 30 minutes for P2 and 12 hours for P3.
   - Acceptance is atomic. The offer disappears for everyone else, and a later tap shows *Mission déjà prise*.
   - Escalate immediately if no plan meets the deadline. Premium P1 has a four-hour response commitment.
5. **Accepting is not departing.** *Accepter* takes the mission. *Je pars* starts travel, tracking and the live arrival estimate (see section 4). A technician often accepts a 15:30 visit while still on site elsewhere at 13:30.
6. **Parts.** Pilo proposes the parts each job is likely to need from history (same machine type, brand and symptom family). It tells the technician where to pick each one up: their own van, a colleague's van, the local depot or the other branch. Vans belong to technicians in the [van inventory](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/stock/stock_vehicules.csv), so Pilo names a pickup location and never asks a technician to swap vehicles. Since September, 328 of 766 Paris visits that ended with a part to order (43%) needed a part present in another technician's van in the November snapshot. Reserve stock as follows.

   | Case | Reservation |
   |---|---|
   | Part known: `piece_attendue` on a return, or a reference cited in the previous report | Firm and automatic, after acceptance, under the accepting technician |
   | Predicted part in a group (machine type × brand × symptom family) whose top suggestion was historically right at least 60% of the time (adjustable) | Provisional and automatic. It yields to any firm reservation, never takes a depot's last unit and is released when the visit ends without installing the part. |
   | Other predictions | Suggestion only: the three likely parts and where they are |

   Predictions stay modest. Only 34% of breakdowns needed a part. When one was needed, the top suggestion was right 33% of the time and the top three included a correct part 57% of the time, rising to 65% once the fault code is known. Reserving the top suggestion on every breakdown would be right for only about one in nine breakdowns, so the threshold matters.
7. Reserve each unit once against a visit. Verify unreserved quantity and transfer time. A reserved unit still needs pickup confirmation before departure. A prediction never triggers a supplier order. If no unit exists anywhere, prepare a priced purchase request at catalog cost, which the buyer approves in one action. The export holds no supplier contacts. For planning, show the historical delay to a return visit (median 4 days, 90th percentile 11) separately from the supplier delivery estimate. When the warehouse reports *rupture fournisseur, 8 jours*, which appears 632 times in `#magasin`, use 8 days. The buyer confirms or corrects the date. Receipt triggers a scheduling review. A diagnostic visit can proceed without a speculative part.
8. On expiry with no acceptance, escalate to dispatch. Revalidate inventory on reassignment. Never let a late acceptance create two assignments. Retain the original deadline.

### 3. Autonomous operations

Run a full check at import and at the start of each shift. On a new request, stock receipt, delay, refusal, cancellation or roster change, recheck the affected technician’s route, all visits competing for that part and any displaced appointments. Show the previous plan, proposed change, reason, source records and latest safe decision time. Sort unresolved cases by deadline risk, priority and promised start time.

#### What the first scan should find

Replay [the 1–5 December schedule](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/interventions/interventions_planifiees.csv) with the [employee roster](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/rh/salaries.csv), [depot inventory](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/stock/stock_magasins.csv) and [van inventory](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/stock/stock_vehicules.csv). Recompute counts from these records for each replay.

- **190 appointments, 20 overlapping slots, 42 visits involved.** Group by employee ID, day and identical time window. Eighteen groups contain two visits and two contain three. Flag them for review because a slot can include a tentative visit. For new bookings also check partial overlaps and travel time.
- **43 visits await a part.** Match the exact reference to positive quantities and assign each visit to the first matching row below. Identify a van’s branch from its employee ID. The 31 matches are leads to check. Several visits may claim the same unit.

| First potential source | Visits | Next action |
|---|---:|---|
| Local depot | 15 | Verify free quantity and pickup time. |
| Local van | 8 | Check the donor’s later jobs and propose a handoff. |
| Other branch’s depot | 7 | Compare transfer time and cost with the service deadline. |
| Other branch’s van | 1 | Ask the owning branch to verify availability. |
| No recorded stock | 12 | Prepare a purchase request and flag missing supplier lead times. |

#### Decision boundaries

| Trigger | Pilo acts immediately | Who decides the exception |
|---|---|---|
| Two visits compete for one technician | Protect confirmed commitments, block new conflicting offers and calculate alternatives including pickup time. | Dispatch approves a reassignment or change to a promised slot. The technician accepts the offer. |
| A required part is missing | Suppress the departure prompt and ETA, compare sources and open one supply task per visit and reference. | The depot confirms free stock. Purchasing authorizes transfers or spending. |
| A unit becomes available | Reserve confirmed free stock atomically for the highest-ranked feasible visit. Recompute the other claims and appointment options. | The technician confirms physical pickup. Dispatch resolves overdue or equally urgent claims. |
| Work overruns or an offer expires | Recalculate later windows, invalidate obsolete offers and queue one update per affected customer. | Dispatch intervenes if no feasible option remains or a commitment must move. |
| A signed report arrives | Reconcile actual usage, check coverage and existing invoices, then prepare a draft or an exception. | Finance checks disputed, incomplete or unusual charges and approves issuance. |

#### Leak checks due under contract

Brévane commits to perform the regulatory leak check for every contract customer ([refrigerant memo](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/memo_fluides_frigorigenes_2026.md)), and every plan includes it. Do not wait for the customer to book it.

- Compute tonnes CO2 equivalent as charge in kg × GWP ÷ 1,000, with the memo's values: R404A 3,922, R134a 1,430, R452A 2,140, R449A 1,397, R290 3, R744 1.
- A machine at 5 t or more needs a check every 12 months. At 50 t or more it needs one every 6 months.
- For each machine linked to an active contract, compare `dernier_controle_etancheite` with that period. Propose a P3 visit to dispatch before it falls due.
- Of machines with a known charge, 537 under contract are overdue or show no recorded check: 449 in Paris and 88 in Lyon. A blank date may also mean an unrecorded check, so confirm before booking.
- When the charge is unknown (2,794 machines, 1,854 of them in Lyon), ask the technician to record charge and refrigerant at the next visit on that machine.
- Record each completed check on the report and in the refrigerant register, as the memo requires for a DREAL inspection.

#### Leak checks offered to out-of-contract customers

The same scan also covers machines without a contract. For those machines the check is a sale at the rate card's flat fee, €145 HT in Paris or €135 HT in Lyon. The [QHSE manager](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/14_responsable_qhse.md) says these checks are never offered today. The legal obligation rests on the customer.

- **When to offer.** Brévane makes the offer when a visit is already planned at the site, so the check adds no extra trip. Today 1,484 out-of-contract machines at 5 t CO2e or more have a dated, overdue check (€212,550 HT at the rate card). Of 3,321 flagged machines including missing dates, 3,107 (94%) belong to customers with a completed visit in the last 12 months. 46 dated cases match customers on the 1–5 December schedule. Confirm the machine is at the same site, check the technician’s qualifications and recheck capacity for the extra 47 minutes before offering the work and again at acceptance.
- **Acceptance.** Nothing is done or billed without the authorized buyer's acceptance, because the check is a priced sale. Pilo sends the offer on the job link before the visit, with the machine, refrigerant, charge, tonnes CO2e, last check date and price. On site, the technician can also propose it. A person authorized to approve prices then accepts on the technician's device with a single-use code. Otherwise the offer stays on the link.
- **Missing date.** When the last check date is blank, Pilo makes no claim to the customer. The technician first checks the label or the register on site.
- **After the check.** Record the accepted check on the same visit. Only after completion and signature, the draft bills the flat fee and never a second travel fee. The check is recorded on the report and in the refrigerant register.

Apply actions only to the current plan version. Keep an audit entry for the trigger, inputs, outcome and any override. Replaying an event must leave one reservation, offer or notification per intended action. Release obsolete holds on cancellation or reassignment. Without verified quantity, travel time or qualifications, show *À confirmer* and identify the missing fact.

#### A decision a judge can verify in 60 seconds

1. **Open the conflict.** On 5 December from 08:00 to 10:00, employee `E054` has confirmed P1 visit `PLAN-2026-0173` and P2 return `PLAN-2026-0009`, which awaits `REGUL-GLA-100`. Keep the P1 slot and mark the return *À replanifier*. Preserve the original appointment until a replacement is approved.
2. **Inspect competing demand.** Paris lists zero units and Lyon two. The same part is pending for `PLAN-2026-0024` and `PLAN-2026-0089` (both P1) and `PLAN-2026-0040` (P2) on 4 December. Evaluate from the export date, before those appointments. Do not promise a transfer from a stock count alone.
3. **Change one input.** In the replay, confirm two free units, one per repair, and a transfer that can reach both P1 jobs in time. Hold the units for those two jobs. Show both P2 visits still waiting and prepare alternatives. Reset and confirm only one unit. Show one unresolved P1 decision, escalate the shortage and never allocate more than one unit. No supplier order or customer message leaves the demo.

### 4. Arrival estimates and location sharing

**Before departure.** Show the booked slot and an estimated window once the technician accepts and prerequisites are confirmed. If a part is outstanding, show *En attente de pièce* and the next update instead of a countdown. A technician can tap *Encore 15 min* or *Encore 30 min* on the current job. Recalculate affected stops immediately.

**While driving.** On *Je pars*, request foreground location permission. Use a fresh position when available. Start with the previous scheduled stop or depot as an explicitly estimated origin if necessary. The dispatcher sees the source and timestamp. The customer sees the approaching technician only on the final leg to their site, with an approximate marker and arrival window. Never disclose another stop or its address.

**On arrival.** *Sur place* stops location sharing and removes the customer marker. Also stop on cancellation, reassignment, withdrawal of permission or session expiry. Discard the last fix when tracking ends. Keep status timestamps for performance measurement. No route history or off-duty tracking.

| Signal | Proposed behavior |
|---|---|
| Address | Use [IGN geocoding](https://cartes.gouv.fr/aide/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/geocodage/). Flag uncertain results for confirmation. A district estimate must be labeled approximate. |
| Travel | Use [IGN driving routes](https://cartes.gouv.fr/aide/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/calcul-itineraire/) for each remaining leg. Cache by origin and destination. Treat durations as estimates without live traffic. |
| Location updates | While traveling, refresh at most every 30 seconds. Recalculate after meaningful movement, a changed stop, pickup, delay or reassignment. Ignore out-of-order fixes. |
| No signal | After two minutes without a fresh fix, hide the moving marker and show *Dernière estimation à …*. On routing failure use the last valid window with its timestamp, or show *Horaire à confirmer*. Manual status updates still work. |
| Customer updates | Update the customer view at every step: booking confirmed, technician assigned, departure, roughly 15 minutes away, delay, arrival, work started, work finished with its outcome, report to sign, then the case-specific step. That step is a part ordered, received and a return slot to choose; new slots after an absence; or a quote to approve. Send an SMS with the job link at the two moments that trigger calls today: booking confirmed and technician on the way. Also send one for a material change, such as a delay or a new slot to choose. Other milestones update the job link. Recipients are those confirmed in [Customer access](#customer-access). Use a confirmed email address if no mobile is available. If delivery fails or only a landline is known, queue a callback for dispatch. Only 725 of 1,229 Lyon customers have a mobile number in EBP. Keep outgoing milestone messages in the demo outbox and verification codes in the simulated inbox. Never show the priority, purchase costs, warranty claims or internal notes. Alert dispatch if the promised latest arrival is at risk. |

**Calculation.** Start at the current time. Add remaining work and closeout at the previous stop, any wait for access or pickup, pickup handling and driving time on the remaining legs. Respect the earliest agreed access time. Never count a completed leg twice. Keep the booked slot visible separately. While the previous job is open, use the booked slot or a wider range based on observed uncertainty. Narrow it with a technician update or fresh final-leg routing. Flag a delay when the range exceeds the slot or moves later by at least ten minutes. The ten-minute example below assumes a technician update. Measure actual arrival coverage before adopting that width in production.

**Worked example.** At 15:10 the previous job has 18 minutes left, plus three minutes to sign and 14 minutes to drive. Show *Arrivée estimée entre 15 h 30 et 15 h 40*. Adding 15 minutes to the current job shifts the window to 15 h 45–15 h 55. Send one delay update. These sample durations are test inputs. The app must compute its own result.

### 5. Mobile report and signatures

**Labor clock.** On arrival the technician taps *Sur place*, then *Début d'intervention* to start the labor clock, and *Fin d'intervention* to stop it. Billable labor is that on-site time charged per started half hour, with a one-hour minimum ([rate card](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/grille_tarifaire_2026.md)). It is never rounded to the nearest half hour: 1 h 05 bills 1 h 30, and 25 minutes bill one hour. Travel is a flat fee and never counts as labor. Recomputing Paris out-of-contract breakdown invoices from on-site minutes alone reproduces 16,722 of 17,060 to the cent. Adding travel time does not. The technician can correct the time before signing.

Prefill the work order, machine, technician, timestamps and reserved part. Let the technician confirm parts actually used and quantities, add an optional photo or short note, and select one of three outcomes. No dictation required.

| French action | Result |
|---|---|
| Résolu | Confirm installed parts. Decrement consumed stock once and release unused firm or provisional reservations. Check manufacturer warranty (below). Prepare the invoice draft after both signatures. |
| Contre-visite · *Pièce manquante* | Record the reference or flag it for identification. Draft the invoice for this first visit now: travel and labor out of contract, labor only under Essentiel, nothing under Confort or Premium. Paris already invoices 94% of out-of-contract first visits ending in a part to order this way. Search vans, depots and the other branch, then create a purchase request if needed. On confirmed receipt, offer the customer new slots with the original priority. Today the median gap to the return is four days (90th percentile: 11). |
| Contre-visite · *Besoin d'un technicien confirmé* | Record the reason. Offer the return to a senior in the matching trade first. Keep the work order open. |
| Contre-visite · *Remplacement nécessaire* | Start a replacement quote with the diagnosis attached. Bill this visit as a breakdown according to the plan. Only a scheduled pre-quote visit (`visite_devis`) is free under the rate card. In Paris, all 484 completed pre-quote visits were free, while 291 of 302 out-of-contract breakdowns ending in a quote were invoiced. |
| Client absent | Record the attempted visit and offer the customer new slots at once. Draft travel only (€79 Paris, €69 Lyon) out of contract. Draft nothing under a contract. Today 20% of out-of-contract absences in Paris were billed as labor instead of travel, and 11% were not billed at all. |

A return visit never bills travel. Return labor is billed only out of contract, and parts follow the plan.

**Manufacturer warranty at closeout.** When an installed part may still be under warranty, ask the technician for the evidence before they can sign. A part may be under warranty when the machine's brand matches and the replacement falls within 24 months of commissioning for Polarys, Glacéo and Vulcane, or 12 months for Frigonord, Thermaline, Inoxa and Kalda. Consumables are excluded. The rules come from the [manufacturer memo](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/garanties_fabricants.md).

| Brand or case | Evidence required from the technician | Claim |
|---|---|---|
| Glacéo | Nameplate photo | Sent automatically by email with the PDF form |
| Frigonord, Thermaline | Serial number, prefilled from the installed base, or a nameplate photo when missing (2,074 machines lack one) | Sent automatically by email to the distributor |
| Kalda | None beyond the report | Sent automatically with the PDF form |
| Vulcane | *Pièce défectueuse conservée*, plus a task to bring it back to the depot | Finance ticket until the part is returned |
| Polarys, Inoxa | None | Finance ticket. Their portals cannot be automated, and the Inoxa login belonged to an employee who left in 2024. |
| Unknown commissioning date (856 machines) | Nameplate photo | Finance ticket to confirm eligibility |

Every claim must leave within 60 days of the replacement. Each ticket shows the countdown. In the demo, claims go to the outbox. The customer invoice is unchanged: the installed part is billed according to the plan, as Brévane does today. In 57 of 58 out-of-contract claims with a matched invoice, the customer was billed for the part. This is current practice, not a documented rule, so ask the CFO or a lawyer to validate it. Count only credit notes actually received as gains.

The technician signs the visit report. The customer reviews the work, parts and time before signing on the device or private link. Missing or disputed signatures create a follow-up for the office. Keep the signed version immutable. A corrected report requires renewed acknowledgement. Save an offline draft if connectivity drops and retry once connected without duplicating stock consumption or invoices.

### 6. Billing handoff

Apply the [contract terms](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/conditions_contrats_2026.md) and [rate card](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/grille_tarifaire_2026.md) to verified work. Show each calculation and its source. Use integer cents, display HT and TTC separately and check existing invoices before creating a draft.

- On a first breakdown all active plans include travel. Confort and Premium include labor. Premium includes parts. Out-of-contract travel is €79 in Paris or €69 in Lyon. Labor is €92 or €86 per hour respectively, with a one-hour minimum and each started half-hour billed.
- **Saturday and on-call surcharge.** For new work on Saturday or on call (`astreinte`), apply the rate card’s 50% surcharge once, even when both conditions apply. Calculate it on billable labor after the minimum and rounding rules, including chargeable Essentiel labor. Show the amount and source on a separate line. Exclude covered labor, travel, parts and flat fees. The exports do not track this surcharge. Keep the historical invoice comparisons and revenue estimates at base rates and never infer an undercharge from a Saturday date alone.
- **Preventive visits.** Count visits against the contract year starting at the latest renewal (`dernier_renouvellement`) or the contract start (`date_debut`). Include one visit for Essentiel and two for Confort or Premium. A visit within the allowance creates no draft. Regulatory leak checks are included separately and never consume the allowance. The rate card lists no preventive flat fee. For additional visits the pilot uses out-of-contract travel and labor rates, including any applicable surcharge, and keeps parts coverage under the plan. Base the draft on the rates accepted before booking and the signed report.
- Never bill travel twice. Return labor is chargeable only outside a contract. Verify parts against the approved scope and catalog. Flag possible manufacturer claims separately. A contract customer pays nothing for absence. Review out-of-contract travel charges for an absence.
- Route unknown coverage, ambiguous prior bills, changed prices or a disputed report to finance. A fully covered repair closes with a service record. Flag unsigned or unbilled work before month-end and the six-week cutoff.
- Finance approves the handoff to Sage in Paris or EBP in Lyon. A production invoice appears after the accounting system confirms issuance. In the demo show a labeled draft and a simulated handoff only.

**Draft at closeout, review the same day.** Generate the draft automatically when the second signature is recorded. Put it in the [Finance view](#invoicing-and-collections) the same day. Split the queue in two.

| Queue | Conditions | Finance action |
|---|---|---|
| *Prêt à valider* | Contract resolved from the machine's equipment ID and valid on the service date, or an accepted quote or out-of-contract price. Both signatures present. No existing invoice for the job reference. Parts within the approved scope and catalog. | Approve the batch in one action |
| *À vérifier* | Free-text machine, duplicate or ambiguous customer, stale contract link, disputed or missing signature, uncertain prior invoice, price change or an amount that differs from the accepted price | Review one by one. Approve, correct with a reason or send back to the office. |

Show the deadlines on each draft: the target of seven days after the visit, the [contractual](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/conditions_contrats_2026.md) end of the month and the six-week cutoff. Today Paris reports filed in the app reach an invoice in a median of two days. Lyon paper reports take 15 days, seven for re-entry and nine more to billing.

## Financial follow-up

Use the existing office view. Sales owns *Devis*. Finance owns *Facturation* and *Garanties*, which appear in the [Finance view](#invoicing-and-collections) under *Factures* and *Réclamations pièces*. Show the customer, branch, source ID, reason, evidence, amount HT when supported, owner, deadline and one next action. Sort by time left, with urgent and overdue cases first. Keep purchasing costs and internal decisions off the customer link.

Recheck on import, each morning and whenever a quote, reply, report, invoice, part or claim changes. Update the existing task by branch, workflow and source ID. Include the quote version or installed part reference where relevant. Recheck the latest evidence before approval. An operator can assign, defer with a next review date or dismiss with a reason. Keep a dated decision history. A matching reply, invoice or claim cancels any obsolete draft.

At the close of **1 December 2026 in Paris**, the pinned export yields **152 review tasks** across 125 quotes, nine visits and 18 potential claims. Recheck for duplicates and newer evidence before acting. The 3, 7, 21 and 30-day thresholds are adjustable pilot choices. The six-week billing cutoff and 60-day claim deadline come from Brévane’s policies.

### Devis · Sales

Scan [quotes](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/commerce/devis.csv) with no recorded response. Use elapsed calendar days. Show request age separately from time since sending.

| Trigger | Initial cases | Face value HT | Action |
|---|---:|---:|---|
| Unsent, `a_envoyer`, at least 3 days since request | 26 | €395,244.01 | *Préparer le devis*. Identify missing pricing or approval. Never remind a customer about an unsent quote. |
| Pending, `en_attente`, at least 7 days since sending | 47 | €426,247.37 | *Préparer une relance*. Show the last exchange and draft a short French follow-up. |
| No response, `sans_reponse`, 7–30 days since sending inclusive | 51 | €717,113.09 | *Vérifier l’intérêt*. Confirm the offer is current and the need remains open before drafting. |

The 124 age-based cases represent €1,538,604.47 HT in offers. Of the 98 marked sent, 45 have an outgoing message from the quotes mailbox with the exact reference in the subject. For the other 53, require sales to verify delivery history before drafting a reminder. Missing mail in the export leaves delivery unknown.

Check linked threads for customer deadlines or competing bids even before day seven. When the reference is absent, suggest a match only if the sender matches a known contact and the original request matches the date and subject. Require manual confirmation. Three threads mention competition. Prioritize existing tasks `DV26-01623` and `DV26-01663` and add one early review for `DV26-01695` (€18,261.44 HT). Its warning predates the recorded send date. Check whether the customer received the offer and still needs it.

Hold conflicting evidence, complaints, superseded offers and prior follow-ups for review. Respect the €20,000 approval rule. Acceptance hands off to scheduling once. Refusal ends follow-up. Keep older unanswered offers in historical analysis.

Of 2,455 quotes sent from 1 October 2025 through 30 September 2026, 176 of 398 sent within two calendar days of the request were accepted (44.2%), versus 346 of 1,122 sent after at least seven days (30.8%). Quote complexity may affect both speed and acceptance. Compare similar work by branch, type and price band during the pilot and measure incremental margin on accepted work.

### Facturation · Finance

At closeout, check for a signed report and confirmed invoice reference. Track missing confirmations from the following day. Escalate unresolved cases at month-end or day 21, whichever comes first. Show days remaining before the six-week cutoff. At day 42 block new drafts and retain the record for loss analysis under the [billing policy](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/conditions_contrats_2026.md).

For the historical scan, take unique, completed and resolved initial breakdowns with a verified customer–machine match, no contract on the customer, machine or visit, and no structured part usage. Look for an exact job reference in the branch’s entire invoice export, including paid invoices. Keep ambiguous links separate from confirmed billing gaps.

For invoices without a job reference, look for a service bill for the same customer issued from the visit date through day 42 with the exact expected amount HT. Include alternative customer IDs sharing a normalized 14-digit SIRET for manual review. For Lyon use €69 plus €43 per started half hour, with a two-unit minimum.

- **Nine Lyon visits aged 21–41 days** lack a direct invoice match. Six have plausible EBP matches totaling €1,274 HT. Show *Rapprocher les factures* and block new drafts until finance resolves each match.
- **Three of the nine** remain unmatched. Check `LY26-5251` (€327), `LY26-5231` (€155) and `LY26-5307` (€155). The €637 HT estimate remains unverified.
- **235 visits aged 42–365 days** lack a direct link, including 33 in Paris and 202 in Lyon. Of these, 137 have plausible matches. Keep the entire historical cohort out of collectible totals.

Finance checks alternative customer IDs, service dates, rate calculations, existing drafts, bundled bills, free work and disputes. *Associer une facture* records the verified reference. *Confirmer l’absence de facture* requires an operator, a reason and proof of billable work before opening the existing draft workflow. Missing signatures go back to the office. Track confirmed invoices and subsequent payments separately.

### Garanties · Finance

On installation, join [parts used](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/interventions/pieces_utilisees.csv) with the visit, machine, catalog and [filed claims](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/stock/garanties_constructeur.csv). Check the [manufacturer memo](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/garanties_fabricants.md) independently of the customer’s maintenance plan.

1. Require a unique completed, resolved visit, exact customer and equipment match, a recorded replacement and matching manufacturer. Verify commissioning on or before replacement and replacement before the warranty anniversary. Allow 24 months for Polarys, Glacéo and Vulcane, 12 for Frigonord, Thermaline, Inoxa and Kalda. Exclude consumables. Route missing dates, uncertain compatibility or unclear ownership to verification.
2. Suppress a new filing for any existing claim on the same visit and part, including pending and rejected claims. Check machine identity and prior claims before proceeding. Show the replacement date plus 60 calendar days as the deadline. Highlight the last seven days, flag day 60 as due today and archive expired opportunities.
3. *Préparer la demande* assembles proof of installation, purchase cost and machine details. Require a nameplate photo for Glacéo, defective-part return for Vulcane and serial number for Frigonord or Thermaline. Show the manufacturer’s filing channel and any missing evidence. When the channel is email and the evidence is complete (Glacéo, Frigonord, Thermaline, Kalda), Pilo sends the claim automatically. It asks for that evidence at closeout (see [section 5](#5-mobile-report-and-signatures)). Otherwise it opens a *Réclamations pièces* ticket for finance: Polarys and Inoxa portals, a Vulcane part not yet returned, or missing evidence or dates. Read the manufacturers' replies in `achats@`, for example *acceptée. Un avoir de 179,40 € sera émis*. There are 80 in the export. Use them to update each claim's status and expected credit. Finance reconciles every credit note. Seven claims worth €1,567 were refused as late in the last 12 months, so track late refusals during the pilot.

The initial scan finds **18 potential claims** across 16 Paris and two Lyon visits. For these single-part cases the catalog purchase cost plus €65 labor per case totals **€4,722.50 HT** before evidence checks. Four worth €1,085.65 have seven days or less left. Review Kalda `INT-IDF-2026-19110` and Polarys `INT-IDF-2026-18971` first. Both are due on 1 December (€274.11 combined).

Among replacements from 1 December 2025 through 30 November 2026, 80 potential claims worth €17,816.04 HT had already expired without a matching filing by the replay date. Use these to measure missed deadlines. Count only verified credit notes as realized value.

### Invoicing and collections

The Finance view has two sections.

- **Factures** receives every invoice draft (see [Billing handoff](#6-billing-handoff)). It hands approved drafts to Sage or EBP, tracks receivables and runs payment reminders. Amounts are TTC, the figures customers actually owe, with HT on each line.
- **Réclamations pièces** lists claims sent automatically and awaiting a credit note, with the expected amount (purchase cost plus €65). It also lists tickets still to file, each with its 60-day countdown, and the credit notes received and matched to their report and part (see [Garanties](#garanties--finance)).

**Issuing and sending.** Pilo never sends invoices. Sage in Paris and EBP in Lyon issue and send them to customers as they do today. Pilo records the invoice number and due date they confirm, which starts the reminder schedule.

**Receivables on 1 December 2026.** Pilo recomputes these figures from [Sage](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/finance/factures_idf_sage.csv) and [EBP](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/finance/factures_lyon_ebp.csv) invoices dated on or before the replay date and unpaid on it.

| Measure | Paris | Lyon | Total |
|---|---:|---:|---:|
| Open invoices | €2,460,698 | €676,807 | €3,137,505 (3,759) |
| Not yet due | €945,476 | €256,107 | €1,201,583 |
| Overdue | €1,515,222 | €420,700 | €1,935,922 (2,339) |
| Overdue more than 180 days | €526,844 | €187,979 | €714,823 (761) |

The CFO's balance sheet shows €3.47M of trade receivables on 30 November. Explain the gap before presenting either figure as final.

**Reminder schedule.** Payment terms are 30 days on 38,422 invoices and 45 days on 2,902. Today `compta@` sends reminders by hand, one invoice at a time. The median timings after the due date are 13 days for the first reminder (9,066 sent), 33 for the second (4,685), 53 for the last reminder before formal notice (2,045) and 73 for the formal notice (1,068). 63% of paid invoices were paid without any reminder, so sending quickly matters most. Pilo keeps the same steps and sends them automatically.

| Step on 1 December 2026 | Invoices | Amount TTC | Who acts |
|---|---:|---:|---|
| First reminder candidates, 13+ days overdue, zero reminders recorded (Paris) | 623 | €543,792 | Apply holds and approvals before sending |
| 13+ days overdue, blank reminder count (Lyon) | 219 | €149,267 | Finance checks `compta@` history, then Pilo continues the schedule |
| Second or last reminder due | 0 | €0 | Pilo sends |
| Formal notice due | 3 | €865 | Finance approves, never automatic |
| Already past formal notice | 636 | €552,923 | Finance, collections |
| Overdue, next step not yet due | 858 | €689,075 | — |

**Guardrails.**

- A disputed invoice pauses its reminders until finance resolves it. Today 27 disputed invoices are still open (€6,845), and nine of them were reminded anyway.
- Chains and key accounts need a person's approval before each reminder. The [collections specialist](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/entretiens/11_chargee_recouvrement.md) reports that chains threaten to leave when pushed. In Paris, €176,690 is overdue across 21 chain brands.
- An invoice without a customer ID, 51 overdue invoices worth €35,046 in Sage, goes to finance for identification before any reminder.
- Payment status comes only from Sage or EBP (`date_reglement` or `Réglée le`). A recorded payment stops the sequence. Pilo never processes payments. In the demo, replay payment dates on the controllable clock.
- A blank Lyon reminder count means unknown, not zero. Check the `compta@` history before the first automatic reminder.
- Rerunning the schedule must never send a step twice.

**Lyon revenue at risk.** To size the leak, rebuild what each completed Lyon breakdown, return visit, leak check or absence should have cost. Use the rate card and the contract valid on the visit date: from the machine's equipment ID, or from the customer for free-text machines. Then compare with EBP. Of 6,902 invoices with a job reference, 90% match the rebuilt amount exactly. Most of the rest are covered visits that were overcharged. For visits from 20 October 2025 through 19 October 2026:

| Outcome | Visits | Amount HT |
|---|---:|---:|
| Billable | 4,591 | — |
| Invoiced with the job reference | 3,360 | — |
| Of which invoiced after the six-week cutoff | 63 | €11,237 |
| Plausibly invoiced without a reference (same customer, within 60 days) | 814 | €158,869 |
| No invoice found | 417 | €85,437 |
| Covered by a contract but invoiced anyway | 214 | €39,478 |
| Parts mentioned in notes with invoice matching estimated base (Dec 2025 to Nov 2026) | 306 | €58,346 |

416 of the 417 unmatched visits have an entry date in Excel. Check the handoff from re-entry to EBP. This estimate assumes Lyon's single `Durée` is billable on-site time. It is broader than the [Facturation](#facturation--finance) scan, which keeps only unambiguous out-of-contract breakdowns. Use the scan as the actionable queue and this table as sizing only, never as collectible value.

### Measuring recovery

Keep quote face value, possible billing gaps and potential warranty credits separate. Exclude them from the dispatch scenarios in [BUSINESS.md](BUSINESS.md). Report incremental margin on won work, verified additional billings, cash received and posted supplier credits in separate columns. Reconcile by work order and cost line before attributing any gain. Never count the same repair as both additional dispatch capacity and a recovered sale.

## Data and synchronization

Read the [source dictionary](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/SCHEMA.json). Use branch-qualified source IDs, employee numbers and equipment IDs. Parse Lyon semicolons, comma decimals and mixed dates. Deduplicate Paris visit IDs. Keep uncertain initials, missing job references and free-text equipment names visible for review.

- **Parts in Lyon notes.** Extract part references such as `REGUL-FRI-100` from Lyon `Observations`. Across the export, 1,111 resolved Lyon visits cite a part without a parts row. Use the reference as a prompt for review only. Before including it in a draft, verify installation, quantity, the machine and coverage on the service date, customer agreement and any existing invoice or credit.
- **Shared initials.** Four initials are shared at Vénissieux, including `DDE`, the initials of `E101` on `PLAN-2026-0001`, so that technician's Lyon history needs review.

| Source | Purpose |
|---|---|
| CRM, equipment, contracts and quotes | Site, machine, coverage, approved scope and price |
| Planned and historical interventions, staff roster and schedule | Prior stop, work remaining, attendance, priority and linked return visits |
| Parts catalog, vans, depots and usage | Availability snapshot, pickup, cost and consumption |
| Sage and EBP invoice extracts | Detect prior billing and hold uncertain matches |
| Quote versions, inbox threads, installed parts and manufacturer claims | Check prior responses, evidence requirements, deadlines and duplicate filings |
| External register of contracts and signed quotes | Decide what a customer can book, coverage shown before booking and the accepted price |
| Customer symptoms and fault codes from past visits | Symptom catalog per machine family and priority rules |
| Payment dates, due dates and reminder counts in Sage and EBP | Receivables, reminder steps and the stop on payment |

One work order has many visits. Each visit owns its offers, assignment, reservations, ETA and signed report. Record changes with an actor, time, source and version. Publish accepted updates to all four views within five seconds under normal connectivity. Reject stale actions, reload current state on reconnect and deduplicate retries. Use job-scoped, expiring customer links and revoke tracking access when the assignment changes.

The export contains no live GPS feed, supplier confirmations or actual signature events. Run a labeled replay with a controllable clock in Europe/Paris. Keep imported rows untouched. Isolate each judge’s session and share only its role links. Use a consenting test phone or clearly labeled simulated locations. Show live routing, cached estimates and manual inputs distinctly. Never send messages to dataset contacts, buy parts, post invoices or process payments.

## Prediction benchmarks and rollout

Start with visit-type medians and deterministic scheduling. On [Paris service reports](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/interventions/interventions_idf.csv), keep one row per visit ID, completed visits and numeric on-site minutes. Fit on 33,773 visits before 1 September 2026 and evaluate on 4,987 visits from September through November. For groups with fewer than 20 training visits, use the overall training median.

| Estimate of total time on site | Mean absolute error |
|---|---:|
| Overall median | 45.15 min |
| Median by visit type | 30.32 min |
| Median by visit type and technician | 30.10 min |

Visit type reduces error by about 33%. The technician split adds little. This test measures total visit duration. Evaluate time remaining during a job and actual arrival accuracy separately. Give the technician’s latest explicit estimate precedence. Validate Lyon independently before using Paris estimates there.

| Experiment | Inputs available at decision time | Test before release |
|---|---|---|
| Duration | Visit type, machine, reported symptoms, previous repairs and available schedule context | Compare a small tabular model with the type median on later visits. Track absolute error and the share of arrivals inside the displayed range. |
| Part shortlist | Customer’s original French description, machine model and earlier fault history | The frequency baseline ships in the MVP under the reservation rules in [section 2](#2-dispatch-and-inventory): 33% top-1 and 57% top-3 at booking. Compare richer models against it on future repairs. Raise the provisional-reservation threshold if false holds block firm demand. |
| First-visit resolution | Initial fault, equipment, technician experience and verified inventory at dispatch | The *Intervention délicate* score ships in the MVP as a tie-breaker (AUC 0.59 at booking). Check predicted probabilities against actual first-visit outcomes. Collect historical stock snapshots before testing inventory effects. |

Use completion notes, installed parts and repair outcomes as labels only for the visit being predicted. Keep linked visits from the same repair together across evaluation splits. Publish a candidate only if it improves on the baseline without increasing missed commitments. Record model version and fall back to rules when predictions are unavailable.

**Optional infrastructure.** Run tabular experiments on CPU. The Spark can evaluate French text features offline. The 128 GB VM can host the database, scheduling service and validated models. Keep training and private network access outside the judge’s path. The public guest experience must keep working with the baseline if the Spark is offline.

## Three-minute live demo

| Time | Show on the hosted app |
|---|---|
| 0–25 s | As Premium customer `411LY1886`, whose contact was verified through the simulated inbox before the demo, report that ice machine `EQ-275562` makes no ice, with goods at risk. Only same-day slots appear. Switch to out-of-contract `411LY1704` and show the price to accept before booking. |
| 25–55 s | Open the E054 conflict. Change available stock and show which visits Pilo protects, which remain blocked and why. |
| 55–75 s | Switch to the Lyon replay on 4 December. Compare two 15:30 jobs requiring the same controller. Confirm pickup for Maison Morel and open the customer view. |
| 75–95 s | Extend the preceding visit by 15 minutes. Watch the office and customer windows update. Start the final trip and show the location source and timestamp. |
| 95–125 s | Arrive, tap *Début d'intervention* then *Fin d'intervention*, confirm the part and sign twice. The labor is billed per started half hour, and the draft lands in *Prêt à valider*. Contrast the Paris contract case. |
| 125–160 s | Open Finance. Approve the batch and hand it to Sage and EBP, simulated in the demo. Show €1.94M overdue, the 623 first reminder candidates in Paris and a disputed invoice whose reminders are paused. |
| 160–180 s | Show the Lyon revenue at risk, the reporting baseline and the pilot offer. |

For Maison Morel, select *Envoyer le lien de suivi*. The QR code and *Suivre mon intervention* in the simulated SMS open the same customer view on a second phone or in a new tab. Keep verification codes in the judge’s simulated inbox. Share only the selected customer’s access within that replay. Never send real messages.

### Source cases and acceptance tests

Unless a case specifies Saturday or on-call work, use a regular weekday slot for the new billing examples.

| Action | Required result |
|---|---|
| Reset the schedule and run the scan twice | 190 appointments, 20 overlapping slots involving 42 visits, 43 awaiting parts. No duplicate tasks. |
| Open the E054 conflict and confirm two transferable units | The confirmed P1 stays assigned. Only two feasible priority jobs receive holds. Neither P2 return gets an unsupported ETA. |
| Retry a receipt event or use a stale offer | No second allocation. The newest plan wins. A superseded action explains why it cannot run. |
| Disconnect the prediction service | Scheduling, manual time updates, customer tracking and billing still work. Dispatch can see the fallback source. |
| Open Lyon `PLAN-2026-0031` | Maison Morel Nord 54, `EQ-272478`, original `LY26-5545`. Technician `E099` has `PLAN-2026-0048` immediately before this 15:30–17:30 visit. The prior stop is an estimated origin. |
| Scan the Maison Morel QR code and delay `PLAN-2026-0048` by 15 minutes | The customer sees the revised window within five seconds under normal connectivity. Show one delay notification and no prior address. Reassignment removes the old marker on the open phone. |
| Open Lyon `PLAN-2026-0081` (`411LY0450`) with no added contact | Offer a callback, preserve the appointment and queue no SMS. Confirm a mobile number to enable delivery. |
| Verify a shared email with booking rights for only one of two sites | Only the authorized site and its machines appear. The resulting job link cannot reopen the site picker. |
| Open a tracking-only link, then request the invoice or approve a quote | Neither action is available. The authorized buyer must verify the action. A used code or an earlier quote version cannot authorize a new decision. |
| Advance seven days, then request a new link | The old page stops receiving updates. Only the replacement opens the job. A new destination requires staff verification. |
| Compare `PLAN-2026-0001` | Both jobs require `REGUL-KAL-100`. The latter awaits delivery. Depot snapshot shows 0 in Lyon and 3 in Paris. Verify transfer availability and timing. Never reuse the first job’s received unit. |
| Accept a generated quote twice | Only one new visit exists. Pending or declined proposals cannot start ordinary billable work. |
| Expire an offer, then accept it | Only the current offer can win. The old technician cannot update the job or share a position. |
| Delay the preceding visit, then deny location permission | The window changes once across views. Manual departure remains possible. No fabricated live marker appears. |
| Mark arrival, then submit the signed form twice | Tracking ends. One report, one stock movement and at most one draft exist. A missing signature holds billing. |
| Open Paris `PLAN-2026-0008` | Return to `EQ-110282`, active Confort `CT-IDF-0155`. Exclude travel and labor. If one approved `COMP-KAL-114` is installed, its catalog price is €718.11 HT before adjustments. |
| Open `DV26-01439` and `DV26-01278` | The first needs preparation. The second needs a response check. Simulating a reply invalidates any pending reminder. |
| Replay `M036742` and `M036743` twice | Show one sales review for `DV26-01695` just three days after recorded sending. Require confirmation of the thread and delivery before outreach. |
| Compare `LY26-5211` and `LY26-5231` | Suggest `LY-F2026-04025` (€241 HT) for the first and block duplicate billing. The second requires proof before drafting. Linking a verified invoice closes the task. |
| Open `INT-IDF-2026-19110` on 1 December | Kalda part `RESIS-KAL-100` was replaced on 2 October. Show €28.24 + €65 = €93.24 HT due for filing today. Advancing one day disables filing. |
| Import a pending claim twice and run all checks again | No new warranty draft or duplicate task. The pending claim contributes zero realized credit. |
| Book as `411LY1886`, Premium `CT-LY-1501`, for `EQ-275562`: *Ne fait plus de glaçons*, goods at risk | Derived P1 with a four-hour deadline. Only same-day slots meeting it appear. The customer never sees the priority. |
| Same customer and machine, *Fuite ou flaque au sol* | Derived P2. No yes/no question. Slots within 24 hours. |
| Book as `411LY1704`, no contract and no accepted quote | Out-of-contract price shown: €69 travel and €86 per hour per started half hour with a one-hour minimum, plus parts. No slot can be booked without acceptance. The accepted price is stored on the work order. |
| Book a breakdown on `EQ-279388` for `411LY2090` | The installed base links `CT-LY-1398`, but that contract expired on 28 February 2025. Treat it as out of contract and flag the stale link for review. |
| Book the execution of signed quote `DLY-260388` twice | One visit for that quote version. The second attempt shows the existing appointment. |
| No technician can meet a P1 deadline | No slot grid. The customer sees that dispatch has the request, and dispatch receives an immediate alert. |
| Sign a clean contract repair, then a repair on a free-text machine | The first draft lands in *Prêt à valider*, the second in *À vérifier* with its reason. Approving the batch twice issues each draft once. |
| Review Lyon return `LY25-5656` (`411LY2378`, out of contract) | The notes say *CHANGÉ (REGUL-FRI-100)*. EBP invoice `LY-F2025-04099` bills €172.00 HT, matching two hours of return labor with no travel. Flag the €273.46 HT controller for verification. The note alone adds no draft line. A new Lyon closeout includes it only after confirmation and coverage checks. |
| Open `FA2026-011415` on 1 December | Due on 14 November, €315.60 TTC, zero reminders recorded. This customer belongs to a chain. Hold the first reminder until finance approves it, then put it in the outbox once. Rerunning the schedule adds none. |
| Open `LY-F2026-03641` on 1 December | Due on 18 November, €237.60 TTC, blank reminder count. No automatic reminder. Finance confirms the history first. |
| Open disputed `LY-F2025-00340` | The customer claims contract coverage, and the invoice is still unpaid after four reminders. Pilo pauses reminders and routes it to finance. |
| Advance the clock to a formal notice step | Pilo prepares the notice for finance approval. Nothing is sent automatically. |
| Replay a payment date for a reminded invoice | The sequence stops. No later reminder is queued. |
| Open Paris `PLAN-2026-0041` (`CLI-13286`, 4 December 10:00–12:00) | Out-of-contract `EQ-142913` holds 5.18 kg R404A (20.3 t CO2e), last checked 4 September 2025. After site and schedule confirmation, Pilo offers the check at €145 HT on the job link. If the buyer accepts, reserve 47 minutes. After the signed check, add €145 with no second travel fee. If the customer declines or does not answer, nothing is added. |
| Open Paris `PLAN-2026-0078` (`CLI-11759`), which awaits a part | `EQ-125470` holds 19.7 kg R404A (77.3 t CO2e), so it needs a check every 6 months. Its last check was 6 February 2026. Recheck the site and capacity before making the offer when the visit is rescheduled. |
| *Début d'intervention* 10:00, *Fin d'intervention* 11:05 on Saturday 5 December, first breakdown in Paris, no parts | Out of contract, €138 labor for 1 h 30, €69 surcharge and €79 travel total €286 HT. Essentiel covers travel, leaving €207 HT. Confort covers the visit and creates no draft. An on-call assignment that Saturday adds no second surcharge. |
| Book a second preventive visit in the same contract year for an Essentiel customer, then for a Confort customer | Essentiel requires acceptance of out-of-contract travel and labor rates before booking. Confort includes the second visit with no draft. The third Confort visit requires acceptance of out-of-contract travel and labor rates. Parts follow each plan. |
| Run the leak-check scan on 1 December | `EQ-100009` (Premium `CT-IDF-1491`, 21.87 kg R404A = 85.8 t CO2e, last check 5 September 2025) needs a check every 6 months and is proposed now. `EQ-106807` (Confort `CT-LY-0096`, 37.6 t, last check 10 July 2025) is overdue on the 12-month rule. Neither creates a draft, because every plan includes the check. |
| An unverified contact books in Lyon | The request is saved without revealing records. No slot grid appears until the office confirms the site and the contact's authority, then the slots arrive through the job link. |
| *Contre-visite · Remplacement nécessaire* out of contract in Paris, 45 minutes on site | The visit is billed as a breakdown: €79 travel plus one hour of labor (€92). The replacement quote follows separately. |
| Two eligible technicians tap *Accepter* on the same offer | The first wins. The second sees *Mission déjà prise*. One assignment, one reservation. |
| Offer a blocking ice-machine fault in Lyon | The first circle holds seniors in the matching trade only and shows the *Intervention délicate* badge. Without acceptance, the second circle opens after the P1 delay. No junior receives it first. |
| A provisional predicted part competes with a return's `piece_attendue` | The firm reservation wins. The provisional hold moves or drops. A depot's last unit is never held provisionally. |
| *Début d'intervention* at 10:00, *Fin d'intervention* at 11:05, Paris, out of contract | Labor 1 h 30 = €138 HT plus €79 travel. At 10:25 it would be one hour (€92). |
| *Contre-visite · Pièce manquante* out of contract in Lyon, then the return | The first draft holds €69 travel plus labor. The return draft holds labor and parts, without travel. Receipt of the part offers the customer slots with the original priority. |
| *Client absent* for `411LY1704`, then for Premium `411LY1886` | A €69 travel-only draft for the first. No draft for the second. Both customers are offered new slots. |
| Close `INT-IDF-2026-19110` (Kalda `RESIS-KAL-100`) and `INT-IDF-2026-18971` (Polarys) | The Kalda claim goes to the outbox automatically. Polarys opens a *Réclamations pièces* ticket with its countdown. Each customer invoice still bills the part according to the plan. |
| Close a Glacéo replacement under warranty without a nameplate photo | Signing is blocked until the photo is added. The claim is then sent once. |
| Open a second guest session or an expired link | No other visitor’s changes or coordinates are visible. Reset restores the original schedule and invalidates old links. |

## Open decisions

| Decision | Options | Notes |
|---|---|---|
| What to simplify to ship everything by 17:30 | Recommended: simulate the moving technician marker with a clearly labeled position. Keep *Encore 15 min* and ETA recalculation. | Live foreground location on a test phone is the hardest part to make reliable. |
| Who reviews drafts | Each branch's own accountant (billing assistant in Paris, branch accountant in Lyon), or one shared queue owned by the Paris billing assistant | Under the hiring freeze, a shared queue adds Lyon volume to one person in Paris. |
| Who files warranty claims | The spec gives the claims to Finance. Today the parts and warranties buyer (`E140`) files them. | The buyer entered 72 of the 84 claims in the export and knows the manufacturer portals. The CFO says he has no visibility on credit notes. Under one option, Purchasing files the claims and Finance reconciles credit notes. |
| Billing a part that the manufacturer reimburses | Decided for the pilot: keep current practice and bill the part according to the plan | To validate with the CFO or a lawyer. The warranty runs from the machine's commissioning, and Brévane sold 71 of the 84 machines with filed claims. |

## Delivery

**Build order.** The whole scope below ships in the hackathon MVP.

1. Ship the conflict scan, inventory reconciliation, feasible assignments and ETA updates.
2. Add customer booking with eligibility, the symptom catalog, derived priority and feasible slots.
3. Connect the Lyon form and signatures, Paris pricing check, one quote approval and guest reset in the same hosted app.
4. Add the Finance view with automatic drafts, batch approval, sending, receivables and the reminder schedule.
5. Add the three office queues with one verifiable example each.

Keep outbound actions in the demo outbox. Next evaluate duration and parts predictions, then first-visit resolution. Supplier ordering, accounting writeback, background GPS, traffic feeds, predictive maintenance and payment processing come after the pilot.

**Business case and offer.** See [BUSINESS.md](BUSINESS.md) for modeled savings, annual scenarios, the €790 HT monthly offer and pilot measures.

**Submission.** Two teammates, a publicly testable guest URL, public repository, demo link and workflow diagram. Include the team name and links at the top of the README and submit the chart separately. Verify in a signed-out browser before the 17:30 Paris deadline. Follow the [submission rules](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/docs/04-rules-and-submission.md) and [judging criteria](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/docs/05-judging-and-scoring.md).
