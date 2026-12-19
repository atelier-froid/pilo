# Pilo • Business case

**Brévane has plenty of work. It loses the money from work it has already done.**

Visits go unbilled, installed parts never reach the invoice, late invoices are never chased and warranty claims expire. Customers who cannot get through on the phone go elsewhere. Pilo makes sure every job is booked, done right the first time, billed and collected, with the same 150 people.

All figures come from the [organizer export](https://github.com/abhinxx/kaoly-hackathon-2026/tree/c15718258f037136489e2aea5a8225390ad3687d/data) over the 12 months to 30 November 2026. `python3 -B business_evidence.py` reproduces every number. Assumptions A1–A8 are listed at the end.

## Impact on Brévane

| | Today | With Pilo |
|---|---:|---:|
| Net income (2026 forecast, [accounts](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/comptes_simplifies_2024-2026.md)) | −€660k | **≈ −€115k** |
| Yearly gain after the subscription | — | **€545k**, about 55% of the €1M safeguard target |
| Cost of one visit, with returns counted once | €92.00 | **€76.84 (−16.5%)** |
| Office time freed | — | **4,641 h a year, 2.9 FTE**, redeployed, no layoff |
| Price | — | **€790 HT a month**, €9,480 a year, about 1/57 of the gain |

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
| Billing assistant | 936 | Reviewing drafts for both branches and sending invoices |
| Service reps | 856 | The Monday 08:00–10:00 peak, when 31% of calls are missed, and customer callbacks |
| Dispatch | 598 | P1 emergencies and leak checks owed under contract |
| Collections | 552 | Disputes, chain accounts and formal notices |
| CFO and Lyon director | 138 | The safeguard plan |
| Buyer | 115 | Warranty claims filed through manufacturer portals |

That is the workload of more than the two hires the administrator refused ([November committee](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/data/context-en/documents/cr_codir_2026-11-19.md)). Hours come from staff interviews and Aircall at loaded salary-band cost (A8).

## Offer

- **Price.** €790 HT a month for both branches, every user and every role. SMS, routing, setup, training and support are included.
- **Terms.** Monthly and cancellable. Twelve months stay under the €10,000 threshold, so the CEO signs without the administrator.
- **Reference.** Lyon never deployed its field app because 18 licenses at €39 a month were not budgeted. Pilo covers 62 technicians, the office and customers for a few euros more.
- **Unit economics.** About €330 gross margin a month, after €310 of SMS, €50 of hosting and €100 of support. Other SMBs pay €290 a month up to 15 technicians and €790 up to 80.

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
