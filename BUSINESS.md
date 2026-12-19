# Pilo • Business case

> **Brévane has plenty of work. It loses the money from work it has already done.**
> Pilo makes sure every job is booked, done right the first time, billed and collected, with the same 150 people.

| **€544k** | **−16.5%** | **2.9 FTE** | **€9,980** |
|:---:|:---:|:---:|:---:|
| gain a year for Brévane | cost per visit (€92 → €77) | office time freed, no layoff | Pilo's first-year cost, under the €10k threshold |

Net income moves from **−€660k to about −€116k**. That covers **55% of the €1M** safeguard target.

Every figure comes from the [organizer export](https://github.com/abhinxx/kaoly-hackathon-2026/tree/c15718258f037136489e2aea5a8225390ad3687d/data) (12 months to 30 November 2026) and is reproduced by `python3 -B business_evidence.py`.

## Where the €544k comes from

| | | Per year |
|---|---|---:|
| **1. Work done, never billed** | Lyon visits never invoiced (417) | €85,437 |
| *Measured visit by visit* | Lyon parts left off the invoice (306) | €58,346 |
| | Paris visits never invoiced (230) | €47,842 |
| | Warranty credits lost (80 expired, 7 refused as late) | €19,383 |
| | Absences not charged (32) | €2,528 |
| **2. Billed, never collected** | Late invoices nobody chased: 7% stay unpaid without a reminder, 0% after one | €115,161 |
| **3. Freed time, paid work** | Leak checks offered during planned visits (1,484 overdue machines) | €106,275 |
| *Estimated* | Extra repairs from 3,580 freed technician hours | €53,415 |
| | Breakdown jobs recovered from missed calls (360) | €36,011 |
| | Van costs: fewer returns, shorter routes (52,260 km) | €29,855 |
| | Pilo subscription and setup | −€9,980 |
| | **Total** | **€544,273** |

## Same people, more output

| Freed per year | Redeployed to |
|---|---|
| **1,446 h** Lyon operations assistant | Lyon customer service and booking |
| **936 h** billing assistant | Reviewing drafts for both branches |
| **856 h** service reps | The Monday morning peak (31% of calls missed) |
| **1,403 h** dispatch, collections, buyer and management | P1 emergencies, disputes, warranty portals, the safeguard plan |

Total: **4,641 h**, more than the two hires the administrator refused.

## Pilo's business model

| | |
|---|---|
| **Price** | **€790 HT a month** plus **€500** setup. Monthly and cancellable. Every user and role included. |
| **Scope** | Pilo prepares and checks invoices. Sage and EBP keep issuing and sending them. |
| **Gross margin** | **€434 a month (55%)** after SMS (€206), hosting (€50) and support (€100) |
| **Plans** | Starter €290 a month up to 15 technicians. Pro €790 a month up to 80. Both stay under €10k a year. |
| **Market** | **~2,600** French refrigeration, kitchen and air-conditioning contractors (€6.87bn revenue). **~1,930** are reachable, worth **≈ €8M** a year ([SNEFCCA / Xerfi](https://refindustry.com/fr/news/le-chiffre-daffaires-du-froid-et-du-cvc-recule-de-15-en-france-en-2025/)). |
| **Acquisition** | The Kaoly audit is the pitch: a prospect sees its own unbilled work before paying |
| **Year 1 target** | 20 Pro and 40 Starter customers, **≈ €330k** of recurring revenue |
| **Year 2** | €190-a-month modules (renewals, leak-check compliance) or **10%** of verified recovered billing |

## What the 30-day pilot must prove

- Every signed job has a draft the same day.
- The Lyon visit-to-invoice median drops from **15 to 7 days or less**.
- Every late invoice is reminded on schedule.
- Arrival calls per 100 visits fall by **25%**.
- Part returns fall and warranty claims leave within **60 days**.
- Disputes do not increase.

## Assumptions

| Assumption | Basis |
|---|---|
| Billing gaps and expiring warranties fully recovered | Every signed job gets a priced draft, and every claim a 60-day countdown |
| Half of the overdue machines accept a leak check | Legal obligation, no extra trip |
| 30% fewer part returns, 3% shorter routes, 2 min saved per report | 43% of recent returns had the part in another van |
| 25% of unrecovered missed calls are new breakdowns, at €100 contribution | Share among tagged calls |
| 40 km per visit at €0.35/km. Office time at salary-band cost. | Interviews, salary bands |

**Not counted:** 223 lapsed express contracts (€306k a year) and 1,990 out-of-contract customers with three or more breakdowns a year. **Limits:** synthetic data. Interview durations were not timed. The reminder effect is observed, not proven causal.
