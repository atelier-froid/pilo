# Pilo • Business case

**Brévane has plenty of work. It loses the money from work it has already done.**

Visits go unbilled, installed parts never reach the invoice, late invoices are never chased and warranty claims expire. Customers who cannot get through on the phone go elsewhere. Pilo makes sure every job is booked, done right the first time, billed and collected, with the same 150 people.

All figures come from the [organizer export](https://github.com/abhinxx/kaoly-hackathon-2026/tree/c15718258f037136489e2aea5a8225390ad3687d/data) over the 12 months to 30 November 2026. `python3 -B business_evidence.py` reproduces every number. Assumptions A1–A8 are listed at the end.

## Impact on Brévane

| | Today | With Pilo |
|---|---:|---:|
| Net income (2026 forecast, [accounts](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/comptes_simplifies_2024-2026.md)) | −€660k | **≈ −€116k** |
| Yearly gain after Pilo's cost | — | **€544k**, about 55% of the €1M safeguard target |
| Cost of one visit, with returns counted once | €92.00 | **€76.84 (−16.5%)** |
| Office time freed | — | **4,641 h a year, 2.9 FTE**, redeployed, no layoff |
| Price | — | **€790 HT a month** plus €500 setup, €9,980 the first year, about 1/55 of the gain |

## Where the money comes from

**1. Work already done but never billed: €213,536.** This is measured visit by visit.

| Leak | Evidence | Per year |
|---|---|---:|
| Lyon visits never invoiced | 417 billable visits with no EBP invoice. The rebuilt price matches 90% of referenced invoices. | €85,437 |
| Lyon parts left off the invoice | 306 invoices exclude a part the technician wrote in the notes, for example `LY25-5656`. | €58,346 |
| Paris visits never invoiced | 230 billable visits filed in the app with no Sage invoice | €47,842 |
| Warranty credits lost | 80 claims expired unfiled, and 7 were refused as late | €19,383 |
| Absences not charged | 32 out-of-contract absences with no travel fee | €2,528 |

Pilo closes these leaks by creating a priced draft at the second signature, listing the installed parts and starting a 60-day warranty countdown (A1).

**2. Invoices issued but never collected: €115,161.** Among Paris invoices more than 13 days late, 7% stay unpaid when nobody sends a reminder. None stay unpaid after one to three reminders. Today 623 late invoices (€543,792 TTC) have no reminder recorded. Pilo sends every reminder on Brévane's schedule. Disputes pause the sequence, and a person approves each formal notice.

**3. Time turned into paid work: €225,556.**

| Source | How | Per year |
|---|---|---:|
| Leak checks never offered | 1,484 out-of-contract machines are overdue. The check is offered with a visit already planned, and half of the dated cases accept (A2). | €106,275 |
| Extra repairs | 3,580 technician hours are freed by 30% fewer part returns (A3), 3% shorter routes (A4) and prefilled reports (A5). Half become paid repairs. | €53,415 |
| Lost phone demand | 1,469 missed calls a year get no callback or request. That is 360 breakdown jobs, captured through booking and the job link (A6). | €36,011 |
| Van running costs | 52,260 km fewer from avoided returns, plus shorter routes (A7) | €29,855 |

These jobs need 3,181 technician hours, within the 3,580 hours freed.

## Same people, more output

No one is laid off. Every freed hour goes to work Brévane leaves undone today.

| Team | Hours freed | Redeployed to |
|---|---:|---|
| Lyon operations assistant | 1,446 | Lyon customer service and booking, and reviewing parts flagged in Lyon notes |
| Billing assistant | 936 | Reviewing drafts for both branches and issuing them in Sage and EBP |
| Service reps | 856 | The Monday 08:00–10:00 peak, when 31% of calls are missed, and customer callbacks |
| Dispatch | 598 | P1 emergencies and leak checks owed under contract |
| Collections | 552 | Disputes, chain accounts and formal notices |
| CFO and Lyon director | 138 | The safeguard plan |
| Buyer | 115 | Warranty claims filed through manufacturer portals |

That is the workload of more than the two hires the administrator refused ([November committee](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/cr_codir_2026-11-19.md)). Hours come from staff interviews and Aircall at loaded salary-band cost (A8).

## Pilo's business model

**Offer to Brévane.**

- **Price.** €790 HT a month for both branches, every user and every role, plus a one-time €500 for connecting Sage, EBP, Sellsy, Aircall and the installed base. The first year costs €9,980, under the €10,000 safeguard threshold, so the CEO signs without the administrator. It is monthly and cancellable after that.
- **Scope.** Pilo prepares and checks invoices. Sage and EBP keep issuing and sending them, so accounting does not change.
- **Reference.** Lyon never deployed its field app because 18 licenses at €39 a month were not budgeted. For a few euros more, Pilo covers 62 technicians, the office and customers.

**Unit economics, per Pro customer, estimates.**

| Per month | Amount |
|---|---:|
| Subscription | €790 |
| SMS: about 2 per visit × 2,294 visits × €0.045 (booking confirmed and technician on the way, plus material changes) | −€206 |
| Hosting, database and public IGN routing | −€50 |
| Support, 2 h | −€100 |
| **Gross margin** | **€434 (55%)** |

Extra SMS beyond two per visit are billed at cost, so the margin does not erode with volume.

**Market.** Our first vertical is French refrigeration, professional kitchen and air-conditioning contractors. There are about 2,600 companies, with 33,900 employees and €6.87bn of revenue ([SNEFCCA / Xerfi survey, 2026](https://refindustry.com/fr/news/le-chiffre-daffaires-du-froid-et-du-cvc-recule-de-15-en-france-en-2025/)). 91.5% employ fewer than 20 people.

| Plan | Who | Price | Companies | Annual revenue if all subscribe |
|---|---|---:|---:|---:|
| Pro | 20 to 80 technicians, like Brévane | €790 a month | about 220 | €2.1M |
| Starter | Fewer than 20 employees, excluding the 670 with none | €290 a month | about 1,710 | €6.0M |
| **This vertical alone** | | | **about 1,930** | **≈ €8M** |

The same workflow fits any trade that sends technicians to customer machines: HVAC, lifts, laundry, catering equipment. That is the path beyond the first vertical.

**Go-to-market.** The Kaoly audit is the sales pitch. We load a prospect's own exports and show their unbilled visits, missing parts and unchased invoices, as we did for Brévane, before they pay anything. Sage and EBP are the common accounting tools of French SMBs, so each new connector is reused. The SNEFCCA federates about 1,300 member companies, which makes it a natural channel.

**Growth.**

| Step | Revenue logic |
|---|---|
| Year 1 | Pro and Starter subscriptions. Target 20 Pro and 40 Starter customers, about €330k of annual recurring revenue. |
| Year 2 modules | Contract renewals, leak-check compliance and contract prospects, using the same data. €190 a month each, sold when the customer's approval rules allow. |
| Results-based option | For customers without a spending threshold, 10% of verified recovered billing instead of modules. At Brévane that would be about €21k a year on the €214k of measured leaks. |

**Risks.**

| Risk | Mitigation |
|---|---|
| Technicians do not adopt the app | One large action per screen, French only, no typing |
| Each accounting tool needs a connector | Sage and EBP cover most French SMBs |
| SMS costs grow with volume | Capped at two per visit, extra at cost |
| Gains are not proven | The 30-day pilot measures them before renewal |

## What the 30-day pilot must prove

Track these measures and renew only if they hold:

- every signed job has a draft the same day;
- the Lyon visit-to-invoice median drops from 15 to 7 days or less;
- every late invoice is reminded on schedule;
- arrival calls per 100 visits fall by 25%;
- part returns fall;
- warranty claims leave within 60 days;
- no increase in disputes.

## Not counted

These levers use the same data and need a sales decision:

- 223 express contracts lapsed, worth €306k a year. In 163 cases the renewal proposal was never sent or was sent less than a month before expiry.
- 1,990 out-of-contract customers had three or more breakdowns a year;
- the 2019 van kit misses 13 of the 20 most-installed parts.

## Assumptions

| | Assumption |
|---|---|
| A1 | Billing gaps and expiring warranties are fully recovered once every signed job gets a draft and every claim a countdown |
| A2 | Half of the 1,484 dated, overdue out-of-contract machines accept a check during a planned visit |
| A3 | 30% of part returns avoided. 43% of recent cases had the part in another van. |
| A4 | 3% less travel per visit by routing the nearest eligible technician |
| A5 | Prefilled reports save 2 minutes on 70% of reports. Half of the freed hours become repairs at 2.25 h and €100 contribution each. |
| A6 | 25% of the 1,469 unrecovered missed calls are new breakdowns, the share among tagged calls, valued at €100 contribution |
| A7 | 40 km per visit and €0.35 per km |
| A8 | Office time from interviews and Aircall, valued at the midpoint of each role's salary band over 1,607 hours |

**Limits.** The data is synthetic and interview durations were not timed. The reminder gain is observed in history, not proven causal. A blank Lyon reminder count means unknown, so the reminder gain uses Paris only. The first Paris-only forecast stays reproducible in `pilot.py`.
