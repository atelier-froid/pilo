"""Recompute the cost and revenue scenarios in BUSINESS.md from the pinned organizer export.

Usage: python3 -B business_evidence.py [data_dir]   (default: .local/event/data)
Default window: 1 December 2025 to 30 November 2026. See BUSINESS.md for assumptions A1-A8.
"""

from __future__ import annotations

import csv
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

DATA = Path(sys.argv[1] if len(sys.argv) > 1 else ".local/event/data")
START, END = date(2025, 12, 1), date(2026, 11, 30)
REPLAY = date(2026, 12, 1)
HOURS = 1607  # legal annual hours in France
DAYS = 230  # working days
WEEKS = 46

# Assumptions (see BUSINESS.md)
KM_PER_VISIT = 40  # A7 senior technician interview: 120 km a day, about three visits
EUR_PER_KM = 0.35  # A7 van running cost
RETURNS_AVOIDED = (0.30,)  # A3
RECOVERY_LYON = (Decimal(1),)  # A1 unbilled Lyon and Paris work and Lyon parts
RECOVERY_WARRANTY = (Decimal(1),)  # A1
TRAVEL_CUT = 0.03  # A4 better assignment of the nearest eligible technician
REPORT_MIN_SAVED, REPORT_SHARE = 2, 0.70  # A5 prefilled report
DRAFT_CUT = 0.50  # A8 share of invoice preparation removed by automatic drafts
SMS_PER_VISIT, EUR_PER_SMS = 2, 0.045  # unit economics: booking confirmed and technician on the way
LEAK_ACCEPT = (Decimal('0.50'),)  # A2 share of dated cases converted during planned visits
LOST_CALLS_RECOVERED = Decimal(1)  # A6 lost breakdown calls captured by self-booking and the job link
VAT = Decimal('1.2')  # rate observed on every Sage and EBP invoice
PRICE_MONTH = 790
SETUP_FEE = 500  # one-time connection of Sage, EBP, Sellsy, Aircall and the installed base
CUT = {  # A8 share of each office task removed
    "create_request": 0.30,
    "contract_check": 1.0,
    "followup_calls": 0.25,
    "dispatch_arrival": 0.50,
    "dispatch_reschedule": 0.75,
    "buyer_notify": 1.0,
    "lyon_reentry": 0.90,
    "lyon_collect": 1.0,
    "lyon_contract": 1.0,
    "disputes": 0.75,
    "reminders": 0.80,
    "invoice_drafts": DRAFT_CUT,
}
GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397, "R290": 3, "R744": 1}
WARRANTY_MONTHS = {"Polarys": 24, "Glacéo": 24, "Vulcane": 24, "Frigonord": 12, "Thermaline": 12, "Inoxa": 12, "Kalda": 12}
CONSUMABLES = ("FLUID", "FILTR", "JOINT", "SONDE", "THERM", "CONTA", "CONDO")
LYON_FILES = {"crm/clients_lyon_ebp.csv", "finance/factures_lyon_ebp.csv", "interventions/interventions_lyon.csv"}


def rows(rel: str) -> list[dict[str, str]]:
    with open(DATA / rel, encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";" if rel in LYON_FILES else ","))


def jsonl(rel: str) -> list[dict[str, object]]:
    with open(DATA / rel, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def day(text: str) -> date | None:
    text = (text or "").strip().split(" ")[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def fr_number(text: str) -> Decimal:
    return Decimal(text.replace(" ", "").replace(" ", "").replace(",", "."))


def minutes(text: str) -> int:
    text = text.strip().lower()
    if "h" in text:
        hours, mins = text.split("h")
        return int(hours) * 60 + (int(mins) if mins else 0)
    return int(float(text))


def labor(mins: int, rate: int) -> Decimal:
    return Decimal(max(2, math.ceil(mins / 30)) * rate) / 2


def band_mid(text: str) -> float:
    nums = [float(n) for n in re.findall(r"\d+", text)]
    return (nums[0] + nums[1]) / 2 * 1000 if len(nums) == 2 else nums[0] * 1000


def in_window(d: date | None) -> bool:
    return d is not None and START <= d <= END


def euro(x: float | Decimal) -> str:
    return f"€{x:,.0f}"


def main() -> None:
    staff = rows("rh/salaries.csv")
    cost: dict[str, list[float]] = defaultdict(list)
    for s in staff:
        if not s["date_sortie"]:
            cost[s["poste"]].append(band_mid(s["cout_annuel_charge_tranche"]) / HOURS)
    rate = {k: statistics.mean(v) for k, v in cost.items()}
    tech_rate = statistics.mean([rate["Technicien frigoriste"], rate["Technicien cuisine professionnelle"]])
    sav_rate = rate["Chargé(e) de clientèle SAV"]
    disp_rate = rate["Planificateur / dispatch"]
    print("== Hourly loaded cost ==")
    for k in ("Technicien frigoriste", "Chargé(e) de clientèle SAV", "Planificateur / dispatch", "Assistante d'exploitation (saisie des rapports)",
              "Assistante facturation", "Comptable (agence Lyon)", "Chargée de recouvrement", "Acheteuse pièces et garanties",
              "Directeur administratif et financier", "Directeur d'agence Lyon"):
        print(f"   {k}: €{rate[k]:.2f}/h")

    # ---- visits ----
    seen: set[str] = set()
    paris: list[dict[str, str]] = []
    paris_source = rows("interventions/interventions_idf.csv")
    paris_counts = Counter(r["intervention_id"] for r in paris_source)
    for r in paris_source:
        if r["intervention_id"] in seen:
            continue
        seen.add(r["intervention_id"])
        if in_window(day(r["debut_intervention"])):
            paris.append(r)
    ly_all = rows("interventions/interventions_lyon.csv")
    lyon_counts = Counter(r["N° bon"] for r in ly_all)
    lyon = [r for r in ly_all if in_window(day(r["Date interv"]))]
    visits = len(paris) + len(lyon)
    breakdowns = sum(r["type"] == "depannage" for r in paris) + sum(r["Type"] == "DEP" for r in lyon)
    part_returns = sum(r["resultat"] == "piece_a_commander" for r in paris) + sum(r["Résultat"] == "piece a commander" for r in lyon)
    done = [r for r in paris if r["statut"] == "terminee"]
    travel = statistics.mean(int(r["trajet_min"]) for r in done)
    onsite = statistics.mean(int(r["duree_sur_site_min"]) for r in done)
    ret = [r for r in done if r["type"] == "revisite"]
    ret_min = statistics.mean(int(r["trajet_min"]) for r in ret) + statistics.mean(int(r["duree_sur_site_min"]) for r in ret)
    print("\n== Volumes ==")
    print(f"   visits {visits:,} (Paris {len(paris):,}, Lyon {len(lyon):,}); breakdowns {breakdowns:,}; part-to-order {part_returns:,}")
    print(f"   Paris mean travel {travel:.1f} min, on site {onsite:.1f} min; return visit {ret_min:.1f} min")
    phone = sum(r["canal"] == "telephone" for r in paris if r["type"] == "depannage") + sum(r["Canal"] == "TEL" for r in lyon if r["Type"] == "DEP")
    print(f"   breakdowns by phone {phone / breakdowns:.0%}")

    # ---- calls ----
    calls = [r for r in rows("telephonie/appels_aircall.csv") if in_window(day(r["date_heure"])) and r["file"].startswith("SAV")]
    answered = [r for r in calls if r["decroche"] == "oui"]
    follow = [r for r in answered if r["motif"] == "suivi_intervention"]
    follow_s = statistics.mean(int(r["duree_s"]) for r in follow)
    missed = len(calls) - len(answered)
    print("\n== Service calls ==")
    print(f"   {len(calls):,} calls, {missed:,} missed ({missed / len(calls):.1%}); follow-up {len(follow):,} at {follow_s:.0f} s = {len(follow) * follow_s / 3600:,.0f} h")

    # ---- office model ----
    office = {
        "create_request": (breakdowns * 4 / 60, sav_rate),
        "contract_check": (breakdowns * 1.5 / 60, sav_rate),
        "followup_calls": (len(follow) * follow_s / 3600, sav_rate),
        "dispatch_arrival": (1.5 * DAYS, disp_rate),
        "dispatch_reschedule": (1.0 * DAYS, disp_rate),
        "buyer_notify": (0.5 * DAYS, rate["Acheteuse pièces et garanties"]),
        "lyon_reentry": (HOURS, rate["Assistante d'exploitation (saisie des rapports)"]),
        "lyon_collect": (3 * WEEKS, rate["Planificatrice / dispatch"]),
        "lyon_contract": (0.5 * DAYS, rate["Planificatrice / dispatch"]),
        "disputes": (4 * WEEKS, (rate["Directeur administratif et financier"] + rate["Directeur d'agence Lyon"]) / 2),
        "reminders": (3 * DAYS, rate["Chargée de recouvrement"]),
        "invoice_drafts": (0.0, rate["Assistante facturation"]),
    }
    sage = [r for r in rows("finance/factures_idf_sage.csv") if in_window(day(r["date_facture"]))]
    ebp = [r for r in rows("finance/factures_lyon_ebp.csv") if in_window(day(r["Date"]))]
    paris_inv = sum(r["nature"] == "intervention" for r in sage)
    lyon_inv = sum(r["Nature"] == "INTERVENTION" for r in ebp)
    bill_min = HOURS * 60 / len(sage)
    office["invoice_drafts"] = ((paris_inv + lyon_inv) * bill_min / 60, rate["Assistante facturation"])
    print(f"   invoice preparation: {len(sage):,} Paris invoices for one billing assistant = {bill_min:.1f} min each;"
          f" {paris_inv + lyon_inv:,} intervention invoices")
    hb = ha = eb = ea = 0.0
    print("\n== Office time (h before -> after, € before -> after) ==")
    for key, (h, r_) in office.items():
        hours_after = h * (1 - CUT[key])
        hb, ha, eb, ea = hb + h, ha + hours_after, eb + h * r_, ea + hours_after * r_
        print(f"   {key:<20} {h:7,.0f} -> {hours_after:7,.0f} h   {euro(h * r_):>9} -> {euro(hours_after * r_):>9}")
    print(f"   TOTAL {hb:,.0f} -> {ha:,.0f} h, freed {hb - ha:,.0f} h = {(hb - ha) / HOURS:.1f} FTE; {euro(eb)} -> {euro(ea)} (value {euro(eb - ea)})")

    # ---- technician time ----
    tech_visit = (travel + onsite) / 60 * tech_rate
    van_visit = KM_PER_VISIT * EUR_PER_KM
    ret_cost = ret_min / 60 * tech_rate + van_visit
    route_h = visits * travel * TRAVEL_CUT / 60
    route_km = visits * KM_PER_VISIT * TRAVEL_CUT
    report_h = visits * REPORT_SHARE * REPORT_MIN_SAVED / 60
    print("\n== Technicians ==")
    print(f"   per visit: technician {euro(tech_visit)} ({travel + onsite:.0f} min at €{tech_rate:.2f}), van {euro(van_visit)}; return {euro(ret_cost)}")
    for share in RETURNS_AVOIDED:
        n = part_returns * share
        print(f"   returns avoided {share:.0%}: {n:,.0f} visits, {n * ret_min / 60:,.0f} h, {n * KM_PER_VISIT:,.0f} km, {euro(n * ret_cost)}")
    print(f"   routing {TRAVEL_CUT:.0%} less travel: {route_h:,.0f} h, {route_km:,.0f} km = {euro(route_km * EUR_PER_KM)} van")
    print(f"   prefilled reports: {report_h:,.0f} h")

    # ---- Lyon rebuild ----
    parc = {r["equipement_id"]: r for r in rows("parc/parc_equipements.csv")}
    contracts = {r["contrat_id"]: r for r in rows("contrats/contrats_maintenance.csv")}
    by_client: dict[str, list[dict[str, str]]] = defaultdict(list)
    for c in contracts.values():
        by_client[c["client_ref"]].append(c)
    catalog = {r["ref"]: r for r in rows("stock/catalogue_pieces.csv")}
    parts: dict[str, list[dict[str, str]]] = defaultdict(list)
    for p in rows("interventions/pieces_utilisees.csv"):
        parts[p["intervention_id"]].append(p)

    def active(c: dict[str, str], d: date) -> bool:
        start, end = day(c["date_debut"]), day(c["date_fin"])
        return start is not None and start <= d and (end is None or d <= end)

    def plan(equipment: str, client: str, d: date) -> str | None:
        if equipment.startswith("EQ-") and equipment in parc:
            c = contracts.get(parc[equipment]["contrat_id"])
            return c["formule"] if c and active(c, d) else None
        found = [c for c in by_client.get(client, []) if active(c, d)]
        return found[0]["formule"] if found else None

    def expected_lyon(v: dict[str, str], d: date) -> Decimal | None:
        f, kind = plan(v["Matériel"].strip(), v["Code client"], d), v["Type"]
        if kind not in ("DEP", "RETOUR", "CTRL FLUIDE"):
            return None
        if v["Etat"] == "CLIENT ABSENT":
            return Decimal(69 if f is None else 0)
        lab = labor(minutes(v["Durée"]), 86)
        pv = sum((round(Decimal(catalog[p["ref_piece"]]["prix_vente_ht"]) * Decimal(p["quantite"]), 2)
                  for p in parts[v["N° bon"]] if p["ref_piece"] in catalog), Decimal(0))
        if kind == "DEP":
            return Decimal(69 if f is None else 0) + (lab if f in (None, "Essentiel") else 0) + (pv if f != "Premium" else 0)
        if kind == "RETOUR":
            return (lab if f is None else Decimal(0)) + (pv if f != "Premium" else 0)
        return Decimal(135 if f is None else 0)

    all_ebp = rows("finance/factures_lyon_ebp.csv")
    by_ref: dict[str, list[dict[str, str]]] = defaultdict(list)
    unref: dict[str, list[dict[str, str]]] = defaultdict(list)
    for i in all_ebp:
        if i["Réf. bon"]:
            by_ref[i["Réf. bon"]].append(i)
        elif i["Nature"] == "INTERVENTION":
            unref[i["Code client"]].append(i)
    cutoff_end = END - timedelta(days=42)
    lo, hi = cutoff_end - timedelta(days=364), cutoff_end
    used: set[str] = set()
    match = total = 0
    unbilled = []
    covered_billed = Decimal(0)
    covered_n = late_n = 0
    for v in sorted(ly_all, key=lambda x: day(x["Date interv"]) or date.min):
        d = day(v["Date interv"])
        if d is None or v["Etat"] not in ("TERMINEE", "CLIENT ABSENT"):
            continue
        exp = expected_lyon(v, d)
        if exp is None:
            continue
        refs = by_ref.get(v["N° bon"], [])
        if len(refs) == 1:
            total += 1
            match += fr_number(refs[0]["Total HT"]) == exp
        window = lo <= d <= hi
        if window and exp == 0 and refs:
            covered_n += 1
            covered_billed += sum(fr_number(i["Total HT"]) for i in refs)
        if refs:
            late_n += window and exp > 0 and min((day(i["Date"]) or d) - d for i in refs).days > 42
            continue
        # Same method as SPEC.md: every visit without a reference, covered or not, consumes at most one
        # unreferenced invoice of the same customer within 60 days, over the whole history.
        probable = next((i for i in sorted(unref.get(v["Code client"], []), key=lambda i: day(i["Date"]) or date.min)
                         if i["N° pièce"] not in used and (dd := day(i["Date"])) and 0 <= (dd - d).days <= 60), None)
        if probable:
            used.add(probable["N° pièce"])
        elif window and exp > 0:
            unbilled.append(exp)
    lyon_unbilled = sum(unbilled)
    print("\n== Lyon billing rebuild (visits", lo, "->", hi, ") ==")
    print(f"   rebuilt amount matches {match:,}/{total:,} referenced invoices ({match / total:.0%})")
    print(f"   no invoice found: {len(unbilled)} visits = {euro(lyon_unbilled)} HT; apparently covered but invoiced: {covered_n} = {euro(covered_billed)} HT; late >42 d: {late_n}")

    # ---- warranty claims ----
    filed = {(g["intervention_id"], g["ref_piece"]) for g in rows("stock/garanties_constructeur.csv")}
    filed_year = [g for g in rows("stock/garanties_constructeur.csv") if in_window(day(g["date_demande"]))]
    expired: dict[tuple[str, str], Decimal] = {}
    for is_lyon, jobs, counts in ((False, paris, paris_counts), (True, lyon, lyon_counts)):
        for job in jobs:
            key = job["N° bon" if is_lyon else "intervention_id"]
            if counts[key] != 1 or job["Etat" if is_lyon else "statut"].lower() != "terminee":
                continue
            if job["Résultat" if is_lyon else "resultat"] != "resolu":
                continue
            machine = parc.get(job["Matériel" if is_lyon else "equipement_id"])
            if not machine or machine["client_ref"] != job["Code client" if is_lyon else "client_ref"]:
                continue
            start = day(machine["date_mise_en_service"])
            d = day(job["Date interv" if is_lyon else "debut_intervention"])
            brand = machine["marque"]
            if not start or not d or d < start or d + timedelta(days=60) >= REPLAY or brand not in WARRANTY_MONTHS:
                continue
            if (d.year, d.month, d.day) >= (start.year + WARRANTY_MONTHS[brand] // 12, start.month, start.day):
                continue
            for p in parts[key]:
                ref = p["ref_piece"]
                item = catalog[ref]
                if item["famille"] in CONSUMABLES or item["marque"] != brand or (key, ref) in filed:
                    continue
                expired[key, ref] = expired.get((key, ref), Decimal(65)) + Decimal(item["prix_achat_ht"]) * Decimal(p["quantite"])
    warranty_gap = sum(expired.values(), Decimal(0))
    print("\n== Warranty ==")
    print(f"   filed in window {len(filed_year)}, credits {euro(sum(Decimal(g['avoir_ht']) for g in filed_year))}")
    print(f"   expired potential claims across both branches: {len(expired)} = €{warranty_gap:,.2f} HT")
    late_refused = sum(Decimal(g["montant_reclame_ht"]) for g in filed_year if g["statut"] == "refusée (hors délai)")
    pending = [g for g in filed_year if g["statut"] == "en attente"]
    print(f"   refused as late: {euro(late_refused)}; pending without credit: {len(pending)} = {euro(sum(Decimal(g['montant_reclame_ht']) for g in pending))}")

    # ---- absences, Saturday, preventive allowance (Paris, invoices linked by visit) ----
    inv_by_visit: dict[str, list[Decimal]] = defaultdict(list)
    for i in rows("finance/factures_idf_sage.csv"):
        if i["intervention_id"]:
            inv_by_visit[i["intervention_id"]].append(Decimal(i["montant_ht"]))
    absent = [r for r in paris if r["statut"] == "client_absent" and not r["contrat_id"]]
    no_bill = [r for r in absent if not inv_by_visit.get(r["intervention_id"])]
    as_labor = [r for r in absent if inv_by_visit.get(r["intervention_id"]) and inv_by_visit[r["intervention_id"]][0] != 79]
    print("\n== Absences (Paris, out of contract) ==")
    print(f"   {len(absent)} absences; unbilled {len(no_bill)} = {euro(len(no_bill) * 79)}; billed other than travel {len(as_labor)}")
    sat = [r for r in paris if r["statut"] == "terminee" and datetime.strptime(r["debut_intervention"], "%Y-%m-%d %H:%M").weekday() == 5
           and r["type"] in ("depannage", "revisite")]
    sat_lab = Decimal(0)
    for r in sat:
        f = contracts[r["contrat_id"]]["formule"] if r["contrat_id"] in contracts else None
        if f is None or (f == "Essentiel" and r["type"] == "depannage"):
            sat_lab += labor(int(r["duree_sur_site_min"]), 92)
    print(f"   Saturday breakdowns/returns {len(sat)}; billable labor {euro(sat_lab)} -> +50% surcharge {euro(sat_lab / 2)}")
    allowance = {"Essentiel": 1, "Confort": 2, "Premium": 2}
    prev: Counter[str] = Counter(r["contrat_id"] for r in paris if r["type"] == "preventive" and r["statut"] == "terminee" and r["contrat_id"])
    extra = sum(max(0, n - allowance[contracts[c]["formule"]]) for c, n in prev.items() if c in contracts)
    short = sum(max(0, allowance[c["formule"]] - prev[c["contrat_id"]]) for c in contracts.values() if c["statut"] == "actif" and c["contrat_id"].startswith("CT-IDF"))
    print(f"   Paris preventive visits beyond allowance {extra}; owed but missing {short}")

    # ---- receivables and reminders ----
    inv = []
    for r in rows("finance/factures_idf_sage.csv"):
        inv.append((day(r["date_facture"]), day(r["date_echeance"]), day(r["date_reglement"]), Decimal(r["montant_ttc"]), r["nb_relances"], "Paris"))
    for r in all_ebp:
        inv.append((day(r["Date"]), day(r["Echéance"]), day(r["Réglée le"]), fr_number(r["Total TTC"]), r["Relances"], "Lyon"))
    open_inv = [x for x in inv if x[0] and x[0] <= REPLAY and (x[2] is None or x[2] > REPLAY) and x[3] > 0]
    overdue = [x for x in open_inv if x[1] and x[1] < REPLAY]
    first_due = [x for x in overdue if x[4] == "0" and x[1] and (REPLAY - x[1]).days >= 13]
    unknown = [x for x in overdue if x[4] == "" and x[1] and (REPLAY - x[1]).days >= 13]
    print("\n== Receivables on 1 December 2026 (TTC) ==")
    print(f"   open {euro(sum(x[3] for x in open_inv))} ({len(open_inv)}); overdue {euro(sum(x[3] for x in overdue))} ({len(overdue)})")
    print(f"   13+ days late, zero reminders recorded: {len(first_due)} = {euro(sum(x[3] for x in first_due))}"
          f" (Paris {sum(x[5] == 'Paris' for x in first_due)}); Lyon blank count (unknown): {len(unknown)} = {euro(sum(x[3] for x in unknown))}")

    # ---- what reminders recover: late Paris invoices, paid share by reminder count ----
    cohort_end = REPLAY - timedelta(days=120)
    late_paris = [x for x in inv if x[5] == "Paris" and x[1] and x[1] <= cohort_end and x[3] > 0 and (x[2] is None or (x[2] - x[1]).days > 13)]
    never_chased = [x for x in late_paris if x[4] == "0"]
    chased = [x for x in late_paris if x[4] in ("1", "2", "3")]
    never_unpaid = sum((x[3] for x in never_chased if x[2] is None or x[2] > REPLAY), Decimal(0))
    span_months = Decimal((cohort_end - min(x[1] for x in never_chased if x[1])).days) / Decimal("30.44")
    reminder_gain = never_unpaid / VAT / span_months * 12
    print("\n== What reminders recover (Paris, due by", cohort_end, ") ==")
    print(f"   13+ days late and never reminded: {len(never_chased):,}, paid {sum(1 for x in never_chased if x[2] and x[2] <= REPLAY) / len(never_chased):.0%}, still unpaid {euro(never_unpaid)} TTC")
    print(f"   13+ days late and reminded 1-3 times: {len(chased):,}, paid {sum(1 for x in chased if x[2] and x[2] <= REPLAY) / len(chased):.0%}")
    print(f"   unpaid without reminder, per year: {euro(reminder_gain)} HT over {span_months:.1f} months of due dates")

    # ---- Paris visits with no invoice (same method as Lyon, visit ID links in Sage) ----
    paris_first: dict[str, dict[str, str]] = {}
    for r in paris_source:
        paris_first.setdefault(r["intervention_id"], r)
    paris_gap = Decimal(0)
    paris_gap_n = paris_billable = 0
    for r in paris_first.values():
        d = day(r["debut_intervention"])
        if d is None or not lo <= d <= hi or r["statut"] == "annulee":
            continue
        f = plan(r["equipement_id"], r["client_ref"], d)
        pv = sum((Decimal(catalog[p["ref_piece"]]["prix_vente_ht"]) * Decimal(p["quantite"]) for p in parts[r["intervention_id"]] if p["ref_piece"] in catalog), Decimal(0))
        lab = labor(int(r["duree_sur_site_min"]), 92)
        if r["statut"] == "client_absent":
            continue  # absences have their own line
        if r["type"] == "depannage":
            paris_expected = (79 if f is None else 0) + (lab if f in (None, "Essentiel") else 0) + (pv if f != "Premium" else 0)
        elif r["type"] == "revisite":
            paris_expected = (lab if f is None else 0) + (pv if f != "Premium" else 0)
        elif r["type"] == "controle_etancheite":
            paris_expected = Decimal(145 if f is None else 0)
        else:
            continue
        if paris_expected <= 0:
            continue
        paris_billable += 1
        if not inv_by_visit.get(r["intervention_id"]):
            paris_gap_n += 1
            paris_gap += paris_expected
    print("\n== Paris visits with no invoice (", lo, "->", hi, ") ==")
    print(f"   billable {paris_billable:,}; no Sage invoice linked: {paris_gap_n} = {euro(paris_gap)} HT")

    # ---- missed service calls that never turned into a request ----
    every_call = rows("telephonie/appels_aircall.csv")
    picked: dict[str, list[datetime]] = defaultdict(list)
    for r in every_call:
        if r["decroche"] == "oui":
            picked[r["numero_appelant"]].append(datetime.strptime(r["date_heure"], "%Y-%m-%d %H:%M:%S"))
    asked: dict[str, list[datetime]] = defaultdict(list)
    for r in paris_first.values():
        asked[r["client_ref"]].append(datetime.strptime(r["date_demande"], "%Y-%m-%d %H:%M"))
    for r in ly_all:
        for fmt in ("%d/%m/%Y %H:%M", "%d/%m/%y %H:%M"):
            try:
                asked[r["Code client"]].append(datetime.strptime(r["Date demande"], fmt))
                break
            except ValueError:
                continue
    lost_calls = 0
    for r in calls:
        if r["decroche"] != "non":
            continue
        t = datetime.strptime(r["date_heure"], "%Y-%m-%d %H:%M:%S")
        if any(t < x <= t + timedelta(days=3) for x in picked[r["numero_appelant"]]):
            continue
        if r["client_ref"] and any(t - timedelta(hours=1) <= x <= t + timedelta(days=3) for x in asked[r["client_ref"]]):
            continue
        lost_calls += 1
    tagged_answered = [r for r in answered if r["motif"]]
    new_share = Decimal(sum(r["motif"] == "nouvelle_panne" for r in tagged_answered)) / len(tagged_answered)
    paris_invoice_amounts = [Decimal(i["montant_ht"]) for i in rows("finance/factures_idf_sage.csv") if i["nature"] == "intervention" and in_window(day(i["date_facture"]))]
    avg_invoice = sum(paris_invoice_amounts, Decimal(0)) / len(paris_invoice_amounts)
    lost_jobs = lost_calls * new_share
    lost_value = lost_jobs * 100  # same €100 contribution per repair as the extra repairs
    print("\n== Missed service calls ==")
    print(f"   missed {missed:,}; no answered call and no request within 3 days: {lost_calls:,}")
    print(f"   share of new breakdowns among tagged answered calls {new_share:.0%}; average Paris intervention invoice {euro(avg_invoice)} HT")
    print(f"   breakdown demand lost: {lost_jobs:,.0f} jobs ({euro(lost_jobs * avg_invoice)} of invoices) = {euro(lost_value)} contribution a year, {lost_jobs * Decimal('2.25'):,.0f} technician hours")

    # ---- quotes (not counted) ----
    quotes = rows("commerce/devis.csv")
    sent = [q for q in quotes if q["date_envoi"] and "2025-10-01" <= q["date_envoi"] <= "2026-09-30"]

    def lag(q: dict[str, str]) -> int:
        return ((day(q["date_envoi"]) or REPLAY) - (day(q["date_demande"]) or REPLAY)).days

    fast = [q for q in sent if lag(q) <= 2]
    slow = [q for q in sent if lag(q) >= 7]
    print("\n== Quotes ==")
    print(f"   accepted when sent within 2 days {sum(q['statut'] == 'accepte' for q in fast)}/{len(fast)}; after 7+ days {sum(q['statut'] == 'accepte' for q in slow)}/{len(slow)}")

    # ---- adjacent levers ----
    express = [c for c in contracts.values() if c["reconduction"] == "expresse" and c["statut"] == "échu non renouvelé"]
    print("\n== Adjacent levers ==")
    print(f"   express contracts expired unrenewed {len(express)} = {euro(sum(Decimal(c['prix_annuel_ht']) for c in express))} HT a year")
    overdue_out = contract_overdue = unknown_charge = 0
    offer_n = offer_value = screened = visited = 0
    visited_clients = {r["client_ref"] for r in done} | {r["Code client"] for r in lyon if r["Etat"] == "TERMINEE"}
    planned_clients = {p["client_ref"] for p in rows("interventions/interventions_planifiees.csv")
                       if "2026-12-01" <= p["date_prevue"] <= "2026-12-05"}
    planned_n = 0
    for e in parc.values():
        g = GWP.get(e["fluide"])
        if g is None:
            continue
        try:
            kg = float(e["charge_kg"].replace(",", "."))
        except ValueError:
            unknown_charge += 1
            continue
        tonnes_co2e = kg * g / 1000
        last = day(e["dernier_controle_etancheite"])
        if tonnes_co2e >= 5 and (last is None or (REPLAY - last).days > (182 if tonnes_co2e >= 50 else 365)):
            if e["contrat_id"]:
                contract_overdue += 1
            else:
                fee = 145 if e["agence"] == "Gennevilliers" else 135
                overdue_out += fee
                screened += 1
                visited += e["client_ref"] in visited_clients
                if last is not None:  # a dated, overdue check: offer it with the customer's next visit
                    offer_n += 1
                    offer_value += fee
                    planned_n += e["client_ref"] in planned_clients
    print(f"   leak checks: out of contract overdue {euro(overdue_out)} HT at the rate card; under contract overdue {contract_overdue}; unknown charge {unknown_charge}")
    print(f"   at customers with a completed visit: {visited}/{screened} machines flagged outside contracts")
    print(f"   candidates (dated and overdue, out of contract): {offer_n:,.0f} machines = {euro(offer_value)} HT; at customers with a 1-5 December visit: {planned_n}")

    # ---- Lyon parts written only in Observations ----
    ref_re = re.compile(r"\b([A-Z]{4,5}-[A-Z]{3}-\d{3})\b")
    inv_ref: dict[str, list[Decimal]] = defaultdict(list)
    for i in all_ebp:
        if i["Réf. bon"]:
            inv_ref[i["Réf. bon"]].append(fr_number(i["Total HT"]))
    notes_only = notes_to_check = 0
    parts_gap = Decimal(0)
    example = ""
    for v in ly_all:
        d = day(v["Date interv"])
        if d is None or v["Etat"] != "TERMINEE" or v["Résultat"] != "resolu" or parts[v["N° bon"]] or v["Type"] not in ("DEP", "RETOUR"):
            continue
        noted_refs = [x for x in ref_re.findall(v["Observations"]) if x in catalog]
        if not noted_refs:
            continue
        notes_only += 1
        f = plan(v["Matériel"].strip(), v["Code client"], d)
        lab = labor(minutes(v["Durée"]), 86)
        base = ((69 if f is None else 0) + (lab if f in (None, "Essentiel") else 0)) if v["Type"] == "DEP" else (lab if f is None else 0)
        part = Decimal(catalog[noted_refs[0]]["prix_vente_ht"]) if f != "Premium" else Decimal(0)
        billed = inv_ref.get(v["N° bon"], [])
        if in_window(d) and part > 0 and len(billed) == 1 and billed[0] == base:
            notes_to_check += 1
            parts_gap += part
            if not example and f is None:
                example = f"{v['N° bon']} {v['Code client']} {noted_refs[0]} billed €{billed[0]:.2f} catalog €{part:.2f}"
    print("\n== Lyon parts written only in free-text notes ==")
    print(f"   resolved breakdowns and returns citing a part with no parts row (all history): {notes_only}")
    print(f"   12 months, bill equals estimated base, check parts: {notes_to_check} visits = {euro(parts_gap)} HT; example {example}")

    # ---- data the spec reuses: supplier lead time, caller numbers, Saturday roster, initials ----
    by_id = {r["intervention_id"]: r for r in paris_source}
    gaps = sorted((datetime.strptime(r["debut_intervention"], "%Y-%m-%d %H:%M") - datetime.strptime(o["debut_intervention"], "%Y-%m-%d %H:%M")).days
                  for r in by_id.values() if r["type"] == "revisite" and (o := by_id.get(r["intervention_origine"])) and o["resultat"] == "piece_a_commander")
    teams = jsonl("messagerie/teams.jsonl")
    stockout = sum(t.get("canal") == "#magasin" and t.get("texte") == "rupture fournisseur, 8 jours" for t in teams)
    print("\n== Reused signals ==")
    print(f"   first visit -> return for a part: median {statistics.median(gaps)} d, p90 {gaps[int(len(gaps) * 0.9)]} d; '#magasin' supplier stock-out (8 days): {stockout}")
    calls_all = rows("telephonie/appels_aircall.csv")
    pairs = {(r["client_ref"], r["numero_appelant"]) for r in calls_all if r["client_ref"] and r["numero_appelant"].startswith(("06", "07"))}
    lyon_codes = {r["Code"] for r in rows("crm/clients_lyon_ebp.csv")}
    shared = Counter(n for _, n in pairs)
    print(f"   Aircall customer-mobile pairs {len(pairs):,}; Lyon customers covered {len({c for c, _ in pairs} & lyon_codes)}; mobiles shared by several customers {sum(1 for c in shared.values() if c > 1)}")
    roster_sat = [r for r in rows("rh/planning_techniciens.csv") if r["date"] == "2026-12-05"]
    print(f"   roster 5 December: {len(roster_sat)} technicians, on call {sum(r['astreinte'] == 'oui' for r in roster_sat)}")
    initials = Counter(s["initiales"] for s in staff if s["site"] == "Vénissieux")
    print("   shared initials at Vénissieux:", {k: n for k, n in initials.items() if n > 1})
    claims = jsonl("messagerie/courriels.jsonl")
    replies = [e for e in claims if e.get("boite") == "achats@brevane-fc.fr" and str(e.get("objet", "")).startswith("Votre demande GAR-")]
    print(f"   achats@ manufacturer replies on claims: {len(replies)}")

    # ---- interview claims vs data ----
    dep_done = [r for r in by_id.values() if r["type"] == "depannage" and r["statut"] == "terminee"]
    ly_dep = [r for r in ly_all if r["Type"] == "DEP" and r["Etat"] == "TERMINEE"]
    sav_ans = [r for r in calls_all if r["file"].startswith("SAV") and r["decroche"] == "oui"]
    tagged = [r for r in sav_ans if r["motif"]]
    q_lag = [lag(q) for q in quotes if q["date_envoi"]]
    paris_dep = [r for r in by_id.values() if r["type"] == "depannage"]
    print("\n== Interview claims vs data ==")
    print(f"   first-visit resolution: Paris {sum(r['resultat'] == 'resolu' for r in dep_done) / len(dep_done):.0%}, Lyon {sum(r['Résultat'] == 'resolu' for r in ly_dep) / len(ly_dep):.0%}")
    print(f"   return share: Paris {sum(r['type'] == 'revisite' for r in by_id.values()) / len(by_id):.1%}, Lyon {sum(r['Type'] == 'RETOUR' for r in ly_all) / len(ly_all):.1%}")
    print(f"   answered service calls tagged follow-up: {sum(r['motif'] == 'suivi_intervention' for r in sav_ans) / len(sav_ans):.0%} of all, {sum(r['motif'] == 'suivi_intervention' for r in tagged) / len(tagged):.0%} of tagged")
    print(f"   quote request -> sent median {statistics.median(q_lag)} d; Paris breakdowns by email or WhatsApp {sum(r['canal'] in ('email', 'whatsapp') for r in paris_dep) / len(paris_dep):.0%}")
    reminded = [x[3] for x in overdue if x[4] not in ("", "0")]
    never = [x[3] for x in overdue if x[4] == "0"]
    print(f"   overdue median amount: reminded {euro(statistics.median(reminded))}, never reminded {euro(statistics.median(never))}")

    # ---- totals ----
    office_value = eb - ea
    leak = lyon_unbilled + parts_gap + warranty_gap
    print("\n== Cost per visit (returns counted once, inside the visit volume) ==")
    avoided0 = part_returns * RETURNS_AVOIDED[0]
    delivery = (tech_visit + van_visit) * visits
    leak_all = float(leak + paris_gap)
    cost_before = delivery + eb + leak_all
    cost_after = (delivery - avoided0 * ret_cost - route_h * tech_rate - route_km * EUR_PER_KM + ea
                  + leak_all * float(1 - RECOVERY_LYON[0]) + PRICE_MONTH * 12)
    print(f"   before {cost_before / visits:.2f} -> after {cost_after / visits:.2f} per visit ({(cost_after - cost_before) / cost_before:+.1%});"
          f" yearly {euro(cost_before)} -> {euro(cost_after)}")

    print("\n== Annual gain ==")
    for idx, label in ((0, "year one"),):
        avoided = part_returns * RETURNS_AVOIDED[idx]
        freed_h = avoided * ret_min / 60 + route_h + report_h
        repairs = freed_h / 2 / 2.25
        items = {
            "Lyon recovered": lyon_unbilled * RECOVERY_LYON[idx],
            "Paris recovered": paris_gap * RECOVERY_LYON[idx],
            "reminders collected": reminder_gain,
            "lost calls captured": lost_value * LOST_CALLS_RECOVERED,
            "Lyon parts billed": parts_gap * RECOVERY_LYON[idx],
            "warranty credits": warranty_gap * RECOVERY_WARRANTY[idx] + late_refused,
            "extra paid repairs": Decimal(str(repairs * 100 - avoided * 20)),
            "van km": Decimal(str((avoided * KM_PER_VISIT + route_km) * EUR_PER_KM)),
            "absence travel billed": Decimal(len(no_bill) * 79),
            "leak checks accepted": offer_value * LEAK_ACCEPT[idx],
            "subscription and setup": Decimal(-PRICE_MONTH * 12 - SETUP_FEE),
        }
        print(f"   {label}: " + ", ".join(f"{k} {euro(v)}" for k, v in items.items()) + f" -> TOTAL {euro(sum(items.values()))}"
              f" ({repairs:,.0f} repairs from {freed_h:,.0f} h)")
    print(f"   capacity: office {hb - ha:,.0f} h = {(hb - ha) / HOURS:.1f} FTE, {euro(office_value)}")
    print(f"   Saturday surcharge scenario (excluded from totals): {euro(sat_lab / 2)}")
    sms = visits * SMS_PER_VISIT * EUR_PER_SMS
    print(f"\n== SaaS == first year {euro(PRICE_MONTH * 12 + SETUP_FEE)}; SMS {euro(sms)} a year ({euro(sms / 12)} a month);"
          f" gross margin {euro(PRICE_MONTH - sms / 12 - 150)} a month ({(PRICE_MONTH - sms / 12 - 150) / PRICE_MONTH:.0%})")


if __name__ == "__main__":
    main()
