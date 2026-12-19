# Archived research • Should we send this reminder?

**Earlier collections proposal** · Brévane Froid & Cuisine · 19 December 2026

The [current product spec](SPEC.md) supersedes this proposal and its prices. Keep these records as billing regression cases for the new workflow.

One person handles collections for Paris and Lyon. Every morning Pilo shows that person which overdue invoices need a billing check and which could receive a first reminder. Each decision comes with the service report, contract terms and correspondence that justify it.

> **French pitch**
> Un client conteste une facture. La compta promet de vérifier, puis le relance quand même. Pilo relit le bon d’intervention, le contrat et les échanges avant chaque relance. En un clic, la comptable peut demander une vérification à Lyon ou préparer un rappel justifié.

## Why these two functions belong together

The customer sees one bill. Brévane’s employee has to reconstruct it across an accounting system, an inbox and a technician's report. Pilo brings the billing evidence to the point where collections decides what to do. The same check could later run before an invoice is issued.

The [collections specialist](.local/event/data/context-en/entretiens/11_chargee_recouvrement.md) estimates that individual reminder emails take three hours daily. The [Lyon scheduler](.local/event/data/context-en/entretiens/07_planificatrice_lyon.md) describes billing covered travel because contracts are managed in Paris. These are interview estimates. The pilot measures actual review time. Headcount stays fixed.

## The two cases to put on screen

### 1 · Stop and verify in Lyon

**Pizzeria Fratelli Lyon-2e · LY-F2026-03499 · €237.60 TTC**

| Date in 2026 | Evidence | What the employee sees |
|---|---|---|
| 11 September | Job LY26-4475, customer 411LY0218 | Technician tightened connections on refrigerated display EQ-110465 in 64 minutes. No replacement part appears in the notes or parts table. |
| 11 September | EQ-110465 → CT-LY-0161, Confort, renewed 1 February | This machine's plan covers travel and labor. Parts could still be chargeable. |
| 30 September | EBP invoice, €198 HT | The amount equals €69 travel plus 1.5 hours at €86. The export only has a total, so the charge breakdown is inferred. |
| 28 and 30 October | M033126 and M033127 | Customer requests a credit. Accounting promises to investigate. |
| 14 and 28 November | Due date and M033128 | The bill falls due. Accounting sends a reminder referencing the same invoice. |

Choose **Suspendre la relance**. Create a review task for the Lyon office. Show the sources and ask **« Le déplacement et la main-d’œuvre sont couverts. Y a-t-il une pièce ou un supplément justifiant les 198 € HT ? »** Keep the balance outstanding. Only finance can resolve the dispute. No automatic credit.

### 2 · Prepare a justified reminder in Paris

**Snack Kebab Istanbul Gare 59 · FA2026-012376 · €205.20 TTC**

Job INT-IDF-2026-16245 records 37 minutes on 19 October, equipment EQ-155590 and client CLI-14385. The technician fixed a leak. The report and machine agree on the customer. No contract or structured part is linked. The one-hour minimum yields €79 travel + €92 labor = €171 HT. The invoice shows €34.20 VAT, was due 19 November and has zero recorded reminders. At the replay date it is 12 days overdue.

Choose **Préparer la relance**. Show an editable draft with the invoice and source links alongside it.

> Bonjour, sauf erreur de notre part, la facture FA2026-012376 de 205,20 € TTC, échue le 19 novembre, reste ouverte. Pouvez-vous nous confirmer la date de règlement prévue ou nous signaler tout problème avec cette facture ? Si votre règlement vient de partir, merci de ne pas tenir compte de ce message.

**Valider le brouillon** records an internal decision. A payment or new complaint invalidates the draft. The demo never sends mail.

## What the data establishes

Replay through **1 December 2026**, using the export calendar in Paris. Amounts below include VAT. [Run the evidence checks](README.md#reproduce-the-numbers) against the [pinned source](https://github.com/abhinxx/kaoly-hackathon-2026/tree/c15718258f037136489e2aea5a8225390ad3687d/data).

| Population | Distinct invoices | Face value |
|---|---:|---:|
| Unpaid with due date before 1 December, both branches | 2,339 | €1,935,921.89 |
| Overdue with a complaint signal | 18 | €4,941.80 |
| Overdue, complaint followed by collection mail | 7 | €2,286.17 |
| Conservative first-reminder candidates | 40 | €11,188.80 |
| Across all payment states, complaint signal | 421 | €107,420.06 |
| Of those, later collection mail | 113 | €29,388.60 |

Rows overlap. Count each invoice once. The historical 113 show a sequence of messages, with no reliable field for dispute resolution. Some reminders may have been appropriate. The outstanding amounts measure workload and exposure. Report money collected only against observed payments.

**Why this matters.** A demo that only stops disputed invoices covers 18 of 2,339 overdue bills. The larger daily benefit is preparing the next defensible action for the rest. The first release handles a narrow subset with strong evidence and directs the remainder to review.

## Decision rules in order

1. **Exclude** settled or current bills from today's work. Keep historical correspondence accessible. A due date equal to the replay day is current.
2. **Hold** if a customer message to accounting has the exact invoice token and “erreur” in its subject. Link replies by thread and all follow-ups by invoice token. An acknowledgement does not close a complaint. Show unverified body-only matches for review.
3. **Verify coverage** by branch, unambiguous job key, matching client, exact equipment and contract valid on the service date. Check for a renewal covering that date. On a first breakdown all plans cover travel, Confort and Premium cover labor, and Premium covers parts. Return travel is always excluded. Contract customers pay no return labor. Unclear scope goes to manual review.
4. **Prepare a first reminder** only for the conservative cohort below. Recheck payment, complaint, contact and prior actions before approval. An operator must confirm identity and balance.
5. **Review everything else.** Explain the first missing or conflicting fact. For example, LY-F2026-00167 has no job reference. Lyon has 1,721 such service invoices. Never create a second bill merely because an exact match is missing.

The initial cohort uses an IDF service invoice with an explicit zero reminder count, no accounting email subject mentioning its ID and only one overdue invoice for that customer reference. Require a unique completed, resolved weekday breakdown in 2026 with no contract on the client, invoice, visit or matching machine, no structured part used and a matching HT total. Round labor up to 30-minute blocks with a one-hour minimum. Validate cross-branch duplicates by normalized SIRET and inspect free text before approval. Blank Lyon reminder counts are unknown.

## What to build today

**One French work queue.** Tabs *À vérifier*, *Relances à préparer* and *Traitées*. Show count and TTC total for each current filter. Sort holds by age, then first reminders by days late and balance. Search by customer or invoice. One click opens the evidence and highlights any conflict. Provide a one-click reset for judges.

**One case view.** Show invoice, job, coverage, dated messages, and a single recommended action. Every amount links to a field or shows its calculation. Let staff request clarification on a phone with one tap. Preserve original values and append corrections with a time, actor, reason and source.

**One controlled action.** Record a hold, request clarification, or approve an editable draft. A hold disables reminders. Resolving a hold requires a recorded reason and a fresh check. Approval is idempotent per invoice and data version. A separate demo visitor starts with a clean copy.

**Data flow.** Precompute indexed records from the pinned CSV and JSONL exports. Use integer cents, French date parsing and branch-specific identifiers. Serve the resulting dataset with a small hosted web app. Run the decision rules on the selected case, persist changes in the visitor’s demo session and recalculate counts. A deterministic French template works even if optional text summarization is unavailable. Raw exports, email addresses and the pitch audio stay off the public site.

**Out of scope today.** Issuing invoices, moving funds, sending emails, legal escalation, replacing the ERP and guessing missing job links. After the pilot, apply the same coverage check when a Lyon technician closes a visit.

## Acceptance checks

| Test | Expected outcome |
|---|---|
| Open LY-F2026-03499 | Contract, visit and all three emails visible. Reminder blocked. Only a review task can be created. |
| Open FA2026-012376 | €171 HT and €205.20 TTC reconcile. Editable French draft. Two clicks on approval create one decision. |
| Choose LY-F2026-00167 | Missing job reference explained. No inferred new invoice. |
| Record a simulated payment or complaint on the Paris case | Draft becomes unavailable, queue totals update once. Reset restores initial state. |
| Load the URL in a fresh private browser | No login, installation or shared mutations. Both scenarios work on mobile and desktop. |

## Three-minute demo and offer

| Time | Show |
|---|---|
| 0–25 s | The restaurant complaint, the promise to check and the later reminder. |
| 25–85 s | Trace the bill back to the technician and contract. Pause the reminder and ask Lyon to verify the charge. |
| 85–130 s | Open the Paris case. Show the arithmetic, edit the draft and approve it. |
| 130–155 s | Show the queue change, then inject a payment to demonstrate the safety check. |
| 155–180 s | Show the 40 candidates and propose the pilot. Explain what will be measured. |

**Proposed commercial terms for the CEO.** A 30-day pilot for both branches at **€900 HT fixed**, covering import, rule setup, one training session and a closeout report. Brévane supplies the exports and designates one finance reviewer. All decisions stay with Brévane. No automatic renewal. Offer **€450 HT per month** afterward only if the team elects to continue. These are proposed prices, with no guaranteed recovery.

Compare median minutes per reviewed invoice against a timed manual sample of similar cases. Track verified holds, false holds, approved drafts and actual payments separately. Target at least 30% less review time and zero approved reminders on known unresolved disputes. At an illustrative €30 per staff hour, the recurring fee needs 15 hours saved monthly. Validate the labor assumption and actual volume before claiming a return.

## Two-person build plan

- **First hour** — one person publishes the empty app shell with a guest session. The other loads invoices and messages and reproduces the evidence table.
- **Next two hours** — build the case view alongside the joins and rules. Connect both fixtures and the missing-reference case.
- **Then** — wire holds, draft approval, reset and the payment scenario. Check signed-out access and trace an unseen invoice.
- **By 16:15** — freeze features, test the hosted link, capture the demo, finish the diagram and review repository visibility with the owner. Target submission at 17:15 Paris time.

Sources include the [2026 plan terms](.local/event/data/context-en/documents/conditions_contrats_2026.md), [rate card](.local/event/data/context-en/documents/grille_tarifaire_2026.md), [CFO memo](.local/event/data/context-en/documents/note_daf_tresorerie_2026-10.md) and [event rules](https://github.com/abhinxx/kaoly-hackathon-2026/blob/main/docs/04-rules-and-submission.md).
