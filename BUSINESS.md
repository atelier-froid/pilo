# Pilo • Business case

**What Pilo optimizes at Brévane, what it earns and how we price it · 19 December 2026**

The [product spec](SPEC.md) describes how Pilo works. This document sizes what that workflow is worth to Brévane and sets the commercial offer. Every measured figure comes from the [organizer export](https://github.com/abhinxx/kaoly-hackathon-2026/tree/c15718258f037136489e2aea5a8225390ad3687d/data) for the 12 months from 1 December 2025 to 30 November 2026. Assumptions are labeled **A1–A6** and listed at the end. The data is synthetic, so treat every gain as an estimate to verify during the pilot.

## Summary

| | Value |
|---|---|
| Annual volume | **27,533 visits** (20,980 Paris, 6,553 Lyon), 16,886 of them breakdowns |
| Cost of a visit today | **€96.55** in technician time, van, office handling, part-related returns and lost revenue |
| Cost of a visit with Pilo | **€89.35**, or **€7.20 less (−7.5%)** |
| Economic value per year | **€198k**: office time, returns, recovered revenue, minus the subscription |
| Of which cash in the P&L, year one | **€94k** in the conservative case, **€136k** in the upper case |
| Office capacity freed | **3,705 hours a year, or 2.3 full-time equivalents**, with no hiring or layoffs |
| Price | **€790 HT per month, or €9,480 HT a year**, under the €10,000 safeguard threshold |
| Payback | About **10×** the subscription in cash, year one |

The [safeguard plan](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/cr_codir_2026-11-19.md) needs about €1M a year of better results. The core workflow covers roughly a tenth of that in cash and absorbs the office work of the two hires the administrator refused. The [adjacent levers](#adjacent-levers-on-the-same-data) below draw on the same data and are larger.

## What Pilo optimizes

| Area | Today (measured) | What Pilo changes | Pilot target |
|---|---|---|---|
| **Arrival questions** | 7,739 answered service calls tagged *suivi d'intervention*, 385 h a year. 15.1% of service calls go unanswered, 31% on Monday mornings in Paris. The Paris dispatcher spends 1 h 30 a day on arrival times. | One arrival window shared by dispatch, technician and customer. SMS at each milestone. | 25% fewer arrival calls per 100 visits. Half the dispatcher's arrival time. |
| **Booking and intake** | 16,886 breakdown requests. Each takes 4 min to create and 1–2 min to check the contract. 72% arrive by phone. | Verified customers book from the catalog. Priority, deadline and coverage are computed automatically. | 30% of requests self-booked. Contract checks fully automatic. |
| **Response time** | Paris P1 median about 17 h against a same-day target. Only 37% of Premium P1 visits start within the promised 4 h. | Only slots that meet the deadline are offered. Offers go out in circles and the first eligible technician to accept wins. | Track P1 same-day rate and Premium 4 h compliance. |
| **Returns for missing parts** | 4,355 visits ended with a part to order (3,298 Paris, 1,057 Lyon). 43% of recent Paris cases had the part in another van. | Pilo predicts likely parts, finds them in vans and depots and holds them before departure. | 15–30% of these returns avoided. |
| **Lyon paper reports** | Median 7 days to re-entry and 15 days to invoice. One full-time assistant re-enters reports. 407 emails of photographed reports a year. | Reports are filed on the phone and signed on site. A draft invoice is created at the second signature. | Report delay 0 days. Invoice within 7 days. |
| **Unbilled work** | 417 Lyon visits with no invoice found, about €85,400 HT a year. 63 invoiced after the six-week cutoff. | No signed job can leave without a draft. A countdown runs to month-end and to the six-week cutoff. | No visit reaches the cutoff unbilled. |
| **Billing errors** | 214 covered Lyon visits invoiced anyway (€39,478 HT). 214 disputes a year in `compta@`. The CFO and Lyon director spend 4 h a week on disputes. | Coverage is computed from the contract valid on the service date, and each line shows its source. | Disputes down 75%. |
| **Warranty claims** | 53 claims a year and only €5,381 of credit notes. 80 potential claims worth €17,816 HT expired unfiled. | Evidence is collected at closeout. Email channels file automatically, and other channels open a ticket with a 60-day countdown. | 75% of eligible claims filed in time. |
| **Collections** | €1.94M TTC overdue on 1 December. 842 invoices (€693k) are more than 13 days late with no reminder. Reminders are sent one by one, 3 h a day. | Automatic reminders on Brévane's own schedule. Disputes pause the sequence. Formal notices are always approved by a person. | 80% of reminder time removed. Every overdue invoice reminded on schedule. |
| **Contract obligations** | 537 contract machines are overdue for a leak check. 425 owed preventive visits are missing in Paris. | Pilo proposes due leak checks to dispatch and counts each plan's preventive allowance. | Zero overdue checks under contract. |

## Cost of one visit, before and after

All amounts are per visit, averaged over 27,533 visits.

| Component | Before | With Pilo | How it is computed |
|---|---:|---:|---|
| Technician time | €64.38 | €64.38 | 48 min of travel and 88 min on site (Paris means) at €28.30/h loaded (A1). Unchanged per visit. Fewer visits are needed overall. |
| Van | €14.00 | €14.00 | 40 km per visit (A2) at €0.35/km (A3) |
| Office handling | €4.42 | €1.35 | €121,659 → €37,212 a year (see below) |
| Returns for missing parts | €10.00 | €8.50 | 4,355 returns at €63.24 each, with 15% avoided (A4) |
| Lost revenue | €3.75 | €0.78 | Lyon unbilled work and expired warranties, with 80% and 75% recovered (A5) |
| Pilo subscription | — | €0.34 | €9,480 a year, SMS included |
| **Total** | **€96.55** | **€89.35** | **−€7.20 per visit (−7.5%)** |

This excludes parts, overheads and the margin on billed work. It only measures what a visit costs Brévane to deliver and collect.

### Office time per year

| Task | Source | Hours before | Hours after | Cost before | Cost after |
|---|---|---:|---:|---:|---:|
| Create a breakdown request (4 min) | Service rep interview | 1,126 | 788 | €23,866 | €16,706 |
| Check the contract (1.5 min) | Service rep interview | 422 | 0 | €8,950 | €0 |
| Answer arrival follow-up calls (179 s) | Aircall | 385 | 289 | €8,158 | €6,118 |
| Paris dispatch: arrival questions (1 h 30 a day) | Dispatcher interview | 345 | 172 | €8,142 | €4,071 |
| Paris dispatch: reschedule returns (1 h a day) | Dispatcher interview | 230 | 58 | €5,428 | €1,357 |
| Purchasing: tell dispatch a part arrived (30 min a day) | Buyer interview | 115 | 0 | €2,864 | €0 |
| Lyon: re-enter paper reports (one full-time assistant) | Org chart | 1,607 | 161 | €31,979 | €3,198 |
| Lyon: collect reports (3 h a week) | Lyon dispatcher interview | 138 | 0 | €3,257 | €0 |
| Lyon: look up contracts (30 min a day) | Lyon dispatcher interview | 115 | 0 | €2,714 | €0 |
| Lyon billing disputes (CFO 2 h + director 2 h a week) | CFO and director interviews | 184 | 46 | €10,019 | €2,505 |
| Payment reminders one by one (3 h a day) | Collections interview | 690 | 138 | €16,284 | €3,257 |
| **Total** | | **5,357** | **1,651** | **€121,659** | **€37,212** |

Hourly costs use the midpoint of each role's band in [`salaries.csv`](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/rh/salaries.csv) over 1,607 hours a year. Service rep €21.20, dispatcher €23.60, Lyon assistant €19.90, collections €23.60, buyer €24.90, technician €28.30. The CFO costs €59.10 and the Lyon director €49.80 an hour, from their bands. The share removed by Pilo for each task is A6.

## What Brévane gains in a year

Freed time is **capacity, not savings**, because there is no layoff. It becomes cash only when it turns into billed work or avoided spending.

| Gain | Conservative | Upper | Type |
|---|---:|---:|---|
| Lyon work invoiced instead of lost | €68,350 | €85,437 | Revenue (80% → 100% recovered) |
| Warranty credit notes filed in time | €13,362 | €17,816 | Credit notes (75% → 100%) |
| Extra paid repairs from avoided returns, net of lost return labor | €12,194 | €24,388 | Contribution (15% → 30% of returns avoided) |
| Van running costs on avoided returns | €9,146 | €18,291 | Cost (26,130 → 52,260 km) |
| Pilo subscription | −€9,480 | −€9,480 | Cost |
| **Cash in the P&L** | **€93,572** | **€136,452** | |
| Office capacity freed | 3,705 h (2.3 FTE, about €84k) | | Capacity, no layoff |
| Collections started on schedule | 842 invoices, €693k TTC | | Cash timing, not profit |
| Lyon invoices issued up to 7 days earlier | About €16,088 of working capital | | Cash timing, not profit |

Extra repairs follow the spec's earlier method: half of the freed technician hours become paid work, at 2.25 h and €100 contribution per repair. Each avoided out-of-contract return loses about €20 of billed labor. The capacity row answers the CEO's question in the [November committee](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/cr_codir_2026-11-19.md): can AI absorb the customer service and sales administration workload she cannot hire for?

### Paris productivity scenarios

These earlier spec scenarios model Paris productivity only. Avoiding 15% of 1,606 matched part returns, cutting other travel by 3% and saving two minutes on 70% of remaining reports frees about 1,036 hours. Converting half into paid work at 2.25 hours per repair yields 230 extra repairs in the base case. At €20 less billed labor per avoided visit, preventing 80, 241 or 402 returns reduces billing by €1,600, €4,820 or €8,040.

| Scenario | Additional paid repairs per year | Annual net benefit after the €9,480 subscription |
|---|---:|---:|
| Downside | 36 | −€7,480 |
| Base | 230 | €8,700 |
| Upside | 517 | €34,180 |

Before lost return labor, eight extra paid repairs a month cover the subscription. After it, break-even is 143 extra repairs a year, about 12 a month. Do not add these scenarios to the table above: both count the same freed hours.

## Adjacent levers on the same data

These are not part of the gain above. They use the same records and modules and need a sales decision, not new data.

| Lever | Brévane rule or source | Measured |
|---|---|---|
| **Contract renewals** | Contracts signed since 2023 end unless the customer signs the renewal. The contract manager must send the proposal a month before expiry ([contract terms](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/conditions_contrats_2026.md)). | 223 express contracts expired unrenewed, €306,260 HT a year. 37 more reach their anniversary within 60 days (€47,030 a year). |
| **Leak checks for out-of-contract customers** | Mandatory every 12 months from 5 t CO2e. A sale for customers without a contract. The QHSE manager says they are never offered ([memo](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/memo_fluides_frigorigenes_2026.md)). | 3,321 out-of-contract machines overdue or never checked, up to €476,115 HT at the rate card |
| **Contract prospects** | A field sales rep: customers with three breakdowns a year and no contract are the best prospects. | 1,990 customers without an active contract had three or more breakdowns in 12 months. They paid a median €1,282 HT in repairs. |
| **Van kit** | The 2019 kit was never revised. | Only 7 of the 20 most-installed parts are in the kit. 65% of kit lines in vans are below target. |

## Business model

**Offer to Brévane.** €790 HT a month for both branches, all users and every role. The price includes SMS, routing, hosting, setup and support. It is monthly and cancellable, with no setup fee and no annual commitment.

- Twelve months cost **€9,480 HT**, under the €10,000 threshold above which the [safeguard procedure](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/procedure_sauvegarde_2026-10.md) requires the administrator's approval. The CEO can sign it herself.
- The 30-day pilot runs at the same price on both branches.
- No staffing change, no guaranteed savings.

**Reference prices at Brévane.** Lyon never deployed the field app because its licenses were not budgeted: 18 technicians at €39 a month, or €8,424 a year ([rollout note](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/deploiement_app_terrain_2025-10.md)). Pilo covers 62 technicians, the office and customers for €9,480. If Paris pays the same per-technician price for its field app, Pilo could later replace it (44 × €39 × 12 = €20,592 a year). That price is not in the export, so this saving is not counted.

**Unit economics, estimates.**

| Item | Per month for Brévane |
|---|---:|
| Revenue | €790 |
| SMS: 3 per visit × 2,294 visits × €0.045 | about €310 |
| Hosting and database | about €50 |
| IGN geocoding and routing | €0 (public service) |
| Support, 2 h | about €100 |
| **Gross margin** | **about €330 (42%)** |

**Pricing for other field-service SMBs.** Brévane is one of thousands of 50–500-person companies that buy below their own approval thresholds.

| Plan | Active technicians | Price HT a month | Price HT a year |
|---|---|---:|---:|
| Starter | Up to 15 | €290 | €3,480 |
| Pro | 16 to 80 | €790 | €9,480 |
| Multi-site | More than 80 | Quote | — |

Every plan stays under €10,000 a year. Customer and office users are unlimited. SMS volume is included up to three messages per visit.

## Pilot measurement and renewal

Compare similar routes and workdays before and during the pilot. Track:

- arrival inquiries per 100 visits;
- actual arrivals inside the departure estimate, and visits without an estimate;
- trips blocked by missing parts;
- median report delay, and signed jobs reaching billing the same day;
- disputed invoice rate;
- warranty claims filed within 60 days;
- overdue invoices reminded on schedule.

Keep the original estimate for scoring even after later updates. Separate faster invoicing from cash collected. Include lost return labor, extra logistics and overtime before claiming net benefit. Renew only if verified incremental contribution and avoided costs cover the full subscription without worse service.

## Assumptions and limits

| ID | Assumption | Why |
|---|---|---|
| A1 | Technician loaded cost €28.30/h | Midpoint of technician bands (about €45.5k) over 1,607 h |
| A2 | 40 km per visit | Senior technician interview: 120 km a day for about three visits |
| A3 | €0.35 per km for a van | Running cost estimate. Vehicles are not split out in the accounts. |
| A4 | 15% (up to 30%) of part returns avoided | Spec base case. 43% of recent cases had the part in another van. |
| A5 | 80% of Lyon unbilled work and 75% of expired warranties recovered | Some visits are ambiguous or legitimately free. Some claims will be refused. |
| A6 | Share of each office task removed by Pilo | Listed in the office table: 30% of requests self-booked, 25% fewer arrival calls (spec target), 90% of Lyon re-entry, 75–100% of manual lookups |

- **Synthetic data.** Interview durations are not timed. Blank leak-check dates may be unrecorded checks.
- **Lyon visits.** Lyon visits use Paris travel times because Lyon records a single duration.
- **Not costed.** The Saturday surcharge and preventive visits beyond the allowance are new billing rules that may add revenue. The export cannot size them.
- **Lyon unbilled work.** It is rebuilt from the rate card and contracts and matches 90% of referenced EBP invoices exactly ([spec](SPEC.md#invoicing-sending-and-collections)).
- **Archived research.** The earlier collections proposal is in [COLLECTIONS.md](COLLECTIONS.md).
