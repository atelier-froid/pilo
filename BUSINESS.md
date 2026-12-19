# Pilo • Business case

**What Pilo optimizes at Brévane, what it earns and how we price it · 19 December 2026**

The [product spec](SPEC.md) describes how Pilo works. This document sizes what that workflow is worth to Brévane and sets the commercial offer.

- **Source.** Figures use the [organizer export](https://github.com/abhinxx/kaoly-hackathon-2026/tree/c15718258f037136489e2aea5a8225390ad3687d/data) with a default window of 1 December 2025 to 30 November 2026. Lyon invoice matching covers 20 October 2025 to 19 October 2026 to allow six weeks for billing. Quote acceptance uses offers sent 1 October 2025 to 30 September 2026. Receivables and leak checks use the 1 December 2026 snapshot. Caller links, interview comparisons and historical note counts use all available history.
- **Reproduce.** Run `python3 -B business_evidence.py` with the pinned data described in the README. The script prints the main calculations. The earlier Paris forecast and working capital estimate are reproduced in `pilot.py`.
- **Assumptions.** They are labeled **A1–A11** and listed at the end. Interview durations come from the staff interviews and were not timed.
- **Caveat.** The data is synthetic, so treat every gain as an estimate to verify during the pilot.

## Summary

| | Value |
|---|---|
| Annual volume | **27,533 visits** (20,980 Paris, 6,553 Lyon), including 16,886 breakdowns |
| Cost of a visit today | **€92.00** in technician time, van, office handling and billing gaps, with returns counted once |
| Cost of a visit with Pilo | **€76.84**, or **€15.16 less (−16.5%)** |
| Annual gain after the subscription | **€545k** |
| Office capacity freed | **4,641 hours a year, or 2.9 full-time equivalents**, redeployed with no hiring and no layoff |
| Price | **€790 HT per month, or €9,480 HT a year**, under the €10,000 safeguard threshold |
| Gain relative to fees | About **57×** the subscription |

The [safeguard plan](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/cr_codir_2026-11-19.md) needs about €1M a year of better results. Pilo covers about 55% of that target. It frees the equivalent of 2.9 office positions, more than the two hires the administrator refused, and [no one loses their job](#no-layoffs-where-the-freed-time-goes). See [adjacent levers](#adjacent-levers-on-the-same-data) for other opportunities to evaluate separately.

## What Pilo optimizes

| Area | Today (measured) | What Pilo changes | Value counted |
|---|---|---|---|
| **Arrival questions and call load** | 42,716 service calls a year, 15.1% unanswered (31% on Monday mornings in Paris). 7,739 answered calls tagged *suivi d'intervention* take 384 h. The Paris dispatcher spends 1 h 30 a day on arrival times. | One arrival window shared by dispatch, technician and customer, with an SMS at each milestone | 25% fewer follow-up calls, half the dispatcher's arrival time |
| **Missed calls** | 6,465 service calls a year go unanswered. 1,469 of them lead to no answered call and no request within three days. A quarter of tagged calls report a new breakdown, so about 360 breakdown jobs are lost each year. | Customers book and follow their job online instead of waiting on the phone. Freed service time answers the Monday peak. | 360 jobs captured at €100 contribution each (A11) |
| **Booking and intake** | 16,886 breakdown requests, 72% by phone. Each takes 4 min to create and 1–2 min to check the contract. Aircall records 3,207 customer and mobile number pairs, including 720 Lyon customers. | Verified customers book from the catalog. Priority, deadline and coverage are computed automatically. Known caller numbers are proposed to staff as contacts to confirm. | 30% of requests self-booked, every contract check automatic |
| **Technician routing** | Paris visits average 48 min of travel and 88 min on site. Assignment is done by eye with no written rule. | Only feasible slots are offered. Offers go out in circles, closest and best-placed first, and the first eligible technician to accept wins. | 3% less travel (A5) |
| **Response time** | Paris P1 median of about 17 h against a same-day target. 37% of Premium P1 visits start within the promised 4 h. | Deadline equals the earlier of the priority target and the contract guarantee. Dispatch is alerted when no slot meets it. | Not costed: retention and contract compliance |
| **Parts and returns** | 4,355 visits ended with a part to order. 43% of recent Paris cases had the part in another van. A return costs €63. | Pilo predicts likely parts, finds them in vans and depots and holds them before departure. It also tells the technician where to pick them up. | 30% of these returns avoided (A3) |
| **Field reports** | Paris reports take 5 min in the app. Lyon reports are on paper and take a median 7 days to be re-entered. One full-time assistant re-enters them. | Reports are prefilled and signed on the phone. | 2 min saved on 70% of reports (A6), 90% of Lyon re-entry removed |
| **Automatic invoicing** | 16,590 Paris invoices for one billing assistant, about 5.8 min each. Lyon takes 15 days from visit to invoice. 417 Lyon visits lacked a matching invoice (estimated €85,437 HT), and 63 were invoiced after the six-week cutoff. In Paris, 230 billable visits filed in the app have no Sage invoice (estimated €47,842 HT). | A draft is created at the second signature. Clean drafts are approved in batches. Pilo counts down to month-end and to the six-week cutoff. | Half the preparation time (A7). Lyon and Paris gaps recovered (A4). |
| **Parts mentioned in notes** | 1,111 resolved Lyon visits across the export cite a part without a parts row. In 12 months, 306 invoices matched the estimated base amount. Pricing each first cited part once gives €58,346 HT. `LY25-5656` has a €172 invoice and mentions a €273.46 controller. | Check installation, quantity, coverage, customer authorization and any prior billing before adding a draft line. | Recovered after verification (A4) |
| **Billing errors** | 214 covered Lyon visits invoiced anyway (€39,478 HT). 214 disputes a year. The CFO and the Lyon director spend 4 h a week on them. | Coverage comes from the contract valid on the service date, and every line shows its source. | 75% of dispute time removed. The overcharge is not counted as a gain. |
| **Absences** | 365 out-of-contract absences in Paris. 32 were unbilled and 99 were billed as something other than the travel fee. | One rule: travel fee only out of contract, nothing under contract | €2,528 of unbilled travel. Corrections avoid disputes. |
| **Payment reminders** | €1.94M TTC overdue. 623 Paris invoices (€543,792) are at least 13 days late with no reminder recorded. 219 Lyon invoices (€149,267) have an unknown count. Reminders are sent one by one, 3 h a day. | Automatic reminders on Brévane's current schedule. Disputes pause them. Formal notices are approved by a person. | 80% of reminder time. Of Paris invoices more than 13 days late, 7% stay unpaid when never reminded and none when reminded one to three times. That is €115,161 HT a year collected instead of lost. |
| **Warranty claims** | 53 claims a year bring in €5,381 of credit notes. 80 potential claims worth €17,816 HT expired unfiled across both branches. 7 were refused as late (€1,567), and 15 are pending without a credit (€3,838). 18 can still be filed on 1 December (€4,722.50). | Evidence is collected at closeout. Email channels file automatically. Other channels open a ticket with a 60-day countdown. The 80 manufacturer replies in `achats@` update each claim's status and expected credit. | Expiring credits filed in time (A4), late refusals avoided |
| **Parts arrival** | The buyer spends 30 min a day telling dispatch a part arrived. The Paris dispatcher spends 1 h a day rescheduling returns. A first visit is followed by its return in a median of 4 days (90th percentile 11). `#magasin` reports *rupture fournisseur, 8 jours* 632 times. | Receipt triggers rescheduling and offers new slots to the customer. The buyer confirms the delivery date separately from the historical return delay. | Notification removed, 75% of rescheduling |
| **Leak checks for out-of-contract machines** | 1,484 machines have a dated, overdue check (€212,550 HT at the rate card). Of 3,321 machines flagged including undated cases, 3,107 (94%) belong to customers with a completed visit in the last year. 46 dated cases match customers on the 1–5 December schedule. | Confirm the same site, equipment, technician qualifications and schedule capacity. Obtain buyer approval before adding the check to a planned visit. | Half of the dated cases converted (A10) |
| **Contract obligations** | 537 contract machines are overdue for a leak check. 427 preventive visits owed in Paris were not done. | Pilo proposes due checks and visits to dispatch and counts each plan's allowance. | Not costed: compliance and renewals |
| **Saturday and on-call** | The rate card adds 50% to labor. No Paris breakdown or return was ever done on a Saturday in the history. On Saturday 5 December, 21 visits are planned and all 14 rostered technicians are on call. | The surcharge is shown before booking and on the draft. | Not counted: no history |
| **Quotes** | Quotes sent within 2 days are accepted 44.2% of the time (176 of 398), against 30.8% after 7 days (346 of 1,122). 124 open offers are worth €1.54M HT. | Office queues for quotes to send or follow up | Not counted: face value is not margin |

## Cost of one visit, before and after

All amounts are per visit, averaged over 27,533 visits. Return visits are part of that volume, so they are counted once. Avoided returns lower the technician and van lines.

| Component | Before | With Pilo | How it is computed |
|---|---:|---:|---|
| Technician time | €64.53 | €61.50 | 48.2 min of travel and 88.3 min on site at €28.37/h (salary bands). 30% of part returns avoided (A3) and 3% less travel (A5). |
| Van | €14.00 | €12.92 | 40 km per visit (A1) at €0.35/km (A2), with the same avoided returns and shorter routes |
| Office handling | €5.86 | €2.07 | €161,255 → €56,974 a year (table below) |
| Billing gaps | €7.61 | €0.00 | Unmatched Lyon and Paris visits, Lyon parts mentioned in notes and expired warranty credits, recovered (A4) |
| Pilo subscription | — | €0.34 | €9,480 a year, SMS included |
| **Total** | **€92.00** | **€76.84** | **−€15.16 per visit (−16.5%)** |

This excludes the cost of parts, overheads and the margin on billed work.

### Office time per year

| Task | Source | Hours before | After | Cost before | After |
|---|---|---:|---:|---:|---:|
| Create a breakdown request (4 min) | Service rep interview | 1,126 | 788 | €23,818 | €16,672 |
| Check the contract (1.5 min) | Service rep interview | 422 | 0 | €8,932 | €0 |
| Answer follow-up calls (179 s each) | Aircall | 384 | 288 | €8,124 | €6,093 |
| Paris dispatch: arrival questions (1 h 30 a day) | Dispatcher interview | 345 | 172 | €8,158 | €4,079 |
| Paris dispatch: reschedule returns (1 h a day) | Dispatcher interview | 230 | 58 | €5,439 | €1,360 |
| Purchasing: tell dispatch a part arrived (30 min a day) | Buyer interview | 115 | 0 | €2,862 | €0 |
| Lyon: re-enter paper reports (one full-time assistant) | Org chart | 1,607 | 161 | €32,000 | €3,200 |
| Lyon: collect paper reports (3 h a week) | Lyon dispatcher interview | 138 | 0 | €3,263 | €0 |
| Lyon: look up contracts (30 min a day) | Lyon dispatcher interview | 115 | 0 | €2,719 | €0 |
| Lyon billing disputes (CFO and director, 2 h a week each) | Interviews | 184 | 46 | €10,019 | €2,505 |
| Payment reminders one by one (3 h a day) | Collections interview | 690 | 138 | €16,316 | €3,263 |
| Prepare intervention invoices (5.8 min each) | One billing assistant for 16,590 invoices | 1,872 | 936 | €39,605 | €19,803 |
| **Total** | | **7,228** | **2,587** | **€161,255** | **€56,974** |

Hourly costs are the midpoint of each role's band in [`salaries.csv`](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/rh/salaries.csv) over 1,607 hours a year:

| Role | Hourly cost |
|---|---:|
| Service rep | €21.16 |
| Dispatcher | €23.65 |
| Lyon assistant | €19.91 |
| Billing assistant | €21.16 |
| Collections | €23.65 |
| Buyer | €24.89 |
| CFO | €59.12 |
| Lyon director | €49.78 |

Pilo's share of each task is A9.

## What Brévane gains in a year

Freed time is **capacity, not savings**, because no one is laid off. It becomes cash only when it turns into billed work or avoided spending.

| Gain | Per year | Type |
|---|---:|---|
| Lyon work invoiced instead of lost (A4) | €85,437 | Revenue |
| Paris work invoiced instead of lost (A4) | €47,842 | Revenue |
| Lyon parts invoiced at closeout (A4) | €58,346 | Revenue |
| Late invoices collected thanks to reminders | €115,161 | Bad debt avoided |
| Breakdown jobs captured instead of lost on missed calls (A11) | €36,011 | Contribution |
| Warranty credit notes filed in time (A4), including the €1,567 refused as late | €19,383 | Supplier credits |
| Extra paid repairs, net of lost return labor | €53,415 | Contribution |
| Van running costs (avoided returns and shorter routes) | €29,855 | Cost |
| Absences billed at the travel fee | €2,528 | Revenue |
| Leak checks accepted and completed during a planned visit (A10) | €106,275 | Revenue |
| Pilo subscription | −€9,480 | Cost |
| **Gain after subscription** | **€544,773** | |
| Office capacity freed | 4,641 h, or 2.9 FTE (€104,280) | Capacity, no layoff |
| Overdue invoices reminded on schedule | €543,792 in Paris, plus €149,267 in Lyon once the history is checked | Cash timing |
| Lyon invoices issued up to 7 days earlier | About €16,088 of working capital ([earlier spec analysis](SPEC.md)) | Cash timing |
| Warranty claims still fileable on 1 December | 18 claims, €4,722.50 | One-off credit |
| Pending warranty claims followed up | 15 claims, €3,838 | Cash timing if accepted |

**Extra repairs.** Technician hours freed:

| Source | Hours |
|---|---:|
| Avoided returns | 2,274 h |
| 3% shorter routes | 663 h |
| Prefilled reports | 642 h |
| **Total** | **3,580 h** |

The hours are used as follows:

| Use | Hours |
|---|---:|
| 795 extra paid repairs, at 2.25 h each and €100 contribution per repair, following the earlier spec method | 1,790 h |
| 742 accepted leak checks, 47 min each with no extra trip | 581 h |
| 360 breakdown jobs recovered from missed calls, at 2.25 h each | 810 h |
| **Total** | **3,181 h** |

That is less than the 3,580 hours freed. Each avoided out-of-contract return loses about €20 of billed labor. Confirm feasibility per technician and route.

The capacity row answers the CEO's question in the [November committee](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/cr_codir_2026-11-19.md): can the workflow absorb the customer service and sales administration workload she cannot hire for?

### No layoffs: where the freed time goes

Pilo removes tasks, not people. Every freed hour goes to work Brévane currently leaves undone, in line with the CEO's commitment and the court's no-hiring, no-firing constraint.

| Team | Hours freed a year | Redeployed to |
|---|---:|---|
| Service reps, Paris and Lyon | 856 | Answering the Monday 08:00–10:00 peak, where 31% of calls are missed, and calling back customers who hung up |
| Lyon operations assistant | 1,446 | Lyon customer service and booking support, which today relies on one rep and the dispatcher, plus reviewing parts flagged in Lyon notes |
| Billing assistant | 936 | The finance review queue for both branches: approving drafts, resolving flagged lines, sending invoices |
| Collections specialist | 552 | Disputes, chain accounts and formal notices that need a person |
| Dispatch, Paris and Lyon | 598 | P1 emergencies and leak checks owed under contract |
| CFO and Lyon director | 138 | The safeguard plan |
| Buyer | 115 | Warranty claims that need a manufacturer portal |

Technicians keep their full schedule. The 3,580 hours they gain go to extra repairs, leak checks and recovered breakdown jobs.

### Earlier Paris productivity scenarios

The spec's first scenarios model Paris productivity only. They avoid 15% of 1,606 matched part returns, cut other travel by 3% and save two minutes on 70% of remaining reports. That frees about 1,036 hours. Converting half into paid work gives 230 extra repairs in the base case. At €20 less billed labor per avoided visit, preventing 80, 241 or 402 returns reduces billing by €1,600, €4,820 or €8,040.

| Scenario | Additional paid repairs per year | Annual net benefit after the €9,480 subscription |
|---|---:|---:|
| Downside | 36 | −€7,480 |
| Base | 230 | €8,700 |
| Upside | 517 | €34,180 |

Before lost return labor, eight extra paid repairs a month cover the subscription. After it, break-even is 143 extra repairs a year, about 12 a month. These scenarios count the same freed hours as the extra repairs above, so never add the two.

## Adjacent levers on the same data

These levers are not included in the gain above. They reuse the same records and modules, and they need a sales decision, not new data.

| Lever | Brévane rule or source | Measured |
|---|---|---|
| **Contract renewals** | Contracts signed since 2023 end unless the customer signs the renewal. The contract manager must send the proposal a month before expiry ([contract terms](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/conditions_contrats_2026.md)). | 223 express contracts expired without renewal, worth €306,260 HT a year |
| **Leak checks beyond planned visits** | The pilot screens from 5 t CO2e after 365 days and from 50 t after 182 days, including machines with no recorded check. A sale for customers without a contract. The QHSE manager says they are never offered ([memo](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/memo_fluides_frigorigenes_2026.md)). | €476,115 HT at the rate card includes all overdue and undated candidates, including the dated cases in A10. Verify missing dates. Never add this ceiling to the annual scenario. 2,794 machines have an unknown charge. |
| **Contract prospects** | A field sales rep: customers with three breakdowns a year and no contract are the best prospects. | 1,990 customers without an active contract had three or more breakdowns in 12 months. They paid a median €1,282 HT in repairs. |
| **Van kit** | The 2019 kit was never revised. | Only 7 of the 20 most-installed parts are in the kit. 65% of kit lines in vans are below target. |
| **Faster quotes** | Sales admin delay rose from 2 days to about a week (September committee). | 44.2% acceptance when sent within 2 days against 30.8% after 7 days |

## Business model

**Offer to Brévane.** €790 HT a month for both branches, every user and every role.

- **Included:** SMS, routing, hosting, setup, training and support.
- **Terms:** monthly and cancellable, with no setup fee and no annual commitment.
- **Approval:** twelve months cost **€9,480 HT**. That is under the €10,000 threshold above which the [safeguard procedure](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/procedure_sauvegarde_2026-10.md) requires the administrator's approval for investments. Confirm budget and signing authority before commitment.
- **Pilot:** 30 days on both branches at the same price.
- **No guarantees:** no staffing change and no guaranteed savings.

**Reference prices at Brévane.**

- **Lyon field app.** It was never deployed because its licenses were not budgeted: 18 technicians at €39 a month, or €8,424 a year ([rollout note](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/deploiement_app_terrain_2025-10.md)). For €9,480, Pilo covers 62 technicians, the office and customers.
- **Paris field app.** If Paris pays the same per-technician price, Pilo could later replace that app: 44 × €39 × 12 = €20,592 a year. That price is not in the export, so this is not counted.

**Unit economics, estimates.**

| Item | Per month for Brévane |
|---|---:|
| Revenue | €790 |
| SMS: 3 per visit × 2,294 visits × €0.045 (A8) | about €310 |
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

Starter and Pro stay under €10,000 HT a year. Review each Multi-site quote separately. Customer and office users are unlimited. Three SMS per visit is a cost assumption. Each additional SMS per visit on average costs about €103 a month at this volume. At seven SMS per visit the modeled margin turns negative. Measure actual milestone traffic before renewal.

## Pilot measurement and renewal

Compare similar routes and workdays before and during the pilot. Target a median of seven days or less from visit to invoice in Lyon and 25% fewer follow-up calls per 100 visits without increasing disputes. Track the following measures.

- arrival inquiries per 100 visits;
- actual arrivals inside the departure estimate, and visits without an estimate;
- travel minutes per visit;
- trips blocked by missing parts;
- median report delay, and signed jobs reaching billing the same day;
- disputed invoice rate;
- warranty claims filed within 60 days;
- overdue invoices reminded on schedule.

Keep the original estimate for scoring even after later updates. Separate faster invoicing from cash collected. Before claiming net benefit, include any lost return labor, extra logistics and overtime. Renew only if verified incremental contribution and avoided costs cover the full subscription without worse service.

## Assumptions and limits

| ID | Assumption | Why |
|---|---|---|
| A1 | 40 km per visit | Senior technician interview: 120 km a day for about three visits |
| A2 | €0.35 per km for a van | Running-cost estimate. Vehicles are not split out in the accounts. |
| A3 | 30% of part returns avoided | 43% of recent cases had the part in another van |
| A4 | Lyon and Paris billing gaps, Lyon parts flagged in notes and expiring warranties recovered in full | Every signed job gets a draft that prices installed parts, and each claim gets a 60-day countdown. The first part cited in a note is priced once at catalog after verification. |
| A5 | 3% less travel per visit | Spec base case for routing the nearest eligible technician |
| A6 | 2 minutes saved on 70% of reports | Spec base case for prefilled reports |
| A7 | 50% of invoice preparation removed | Batch approval of clean drafts. Time per invoice assumes the billing assistant works only on invoices. |
| A8 | 3 SMS per visit at €0.045 | Illustrative average across all visits, including customers reached by email. The workflow sends one SMS per milestone or material change to confirmed mobile recipients. |
| A9 | Share of each office task removed | 30% of requests self-booked, 25% fewer follow-up calls (spec target), 50% of arrival questions, 75–100% of lookups and notifications, 90% of Lyon re-entry, 75% of dispute time, 80% of reminder time |
| A10 | Half of the 1,484 dated cases convert to paid checks during planned visits | Assumes the same share of fee value. Measure site matches, schedule capacity and buyer acceptance separately. The 46 customer matches cover only the five-day replay. |
| A11 | The 360 breakdown jobs lost on missed calls are captured by self-booking and the job link | Missed calls with no callback and no request within three days, times the 25% share of new breakdowns among tagged calls |

- **Unmatched Lyon work.** It is rebuilt from the rate card and the contract valid on the visit date. The rebuilt amount matches 90% of referenced EBP invoices exactly ([spec](SPEC.md#invoicing-sending-and-collections)).
- **Lyon reminders.** A blank Lyon reminder count means unknown, not zero, so the reminder gain uses Paris only.
- **Reminders.** The cohort is Paris invoices due by 3 August 2026 that were more than 13 days late. €219,426 TTC stayed unpaid without a reminder over 19.1 months of due dates. That is €115,161 HT a year at the 20% VAT seen on every invoice.
- **Unmatched Paris work.** It is rebuilt with the same rules from visit IDs linked in Sage. Absences are excluded because they have their own line.
- **Travel times.** Lyon visits use Paris travel times because Lyon records only a single duration.
- **Not costed.** Saturday surcharges and preventive visits beyond the allowance are new billing rules. The estimates do not assume past underbilling from a Saturday date or an uncertain allowance.
- **Archived research.** The earlier collections proposal is in [COLLECTIONS.md](COLLECTIONS.md).
