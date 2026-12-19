"""Reproduce the two historical cohorts separately from the live work queues."""

from collections import Counter, defaultdict, deque
from datetime import date
from decimal import Decimal
from functools import cache
from statistics import median

from evidence import Row, parse_day, read_csv

START, END = date(2025, 12, 1), date(2026, 11, 30)
RISK_START, RISK_END = date(2025, 10, 20), date(2026, 10, 19)
MONTHLY = 79_000


def _cents(value: str) -> int:
    return int(Decimal("".join(value.split()).replace(",", ".")) * 100)


def _billing(visits: list[Row], bills: list[Row], lyon: bool) -> dict:
    """Match by exact reference within a branch, excluding duplicates on either side."""
    ref = "N° bon" if lyon else "intervention_id"
    bill_ref = "Réf. bon" if lyon else "intervention_id"
    client = "Code client" if lyon else "client_ref"
    jobs = {v[ref]: v for v in visits}
    visits_per_id = Counter(v[ref] for v in visits)
    bills_per_id = Counter(b[bill_ref] for b in bills)
    delays, after_entry = [], []
    gross = weighted_days = 0
    for bill in bills:
        key = bill[bill_ref]
        if not key or visits_per_id[key] != 1 or bills_per_id[key] != 1:
            continue
        job = jobs[key]
        if job[client] != bill[client] or not job[client]:
            continue
        if bill["Nature" if lyon else "nature"].lower() != "intervention":
            continue
        if job["Etat" if lyon else "statut"].lower() != "terminee":
            continue
        issue = parse_day(bill["Date" if lyon else "date_facture"])
        if not START <= issue <= END:
            continue
        visit = parse_day(
            job["Date interv"] if lyon else job["debut_intervention"][:10]
        )
        amount = _cents(bill["Total TTC" if lyon else "montant_ttc"])
        if issue < visit or amount <= 0:
            continue
        delay = (issue - visit).days
        delays.append(delay)
        gross += amount
        weighted_days += amount * min(7, max(0, delay - 2))
        if lyon and job["Saisi le"]:
            entry = parse_day(job["Saisi le"])
            if visit <= entry <= issue:
                after_entry.append((issue - entry).days)
    return {
        "count": len(delays),
        "days": median(delays) if delays else None,
        "entries": len(after_entry),
        "after_entry": median(after_entry) if after_entry else None,
        "gross": gross,
        "capital": round(Decimal(weighted_days) / 365),
    }


def _reporting(visits: list[Row]) -> dict:
    completed = returns = 0
    days = []
    for job in visits:
        if job["Etat"] != "TERMINEE":
            continue
        day = parse_day(job["Date interv"])
        if START <= day <= END:
            completed += 1
            returns += job["Type"] == "RETOUR"
            if job["Saisi le"] and (entry := parse_day(job["Saisi le"])) >= day:
                days.append((entry - day).days)
    return {
        "count": completed,
        "returns": returns,
        "entries": len(days),
        "days": median(days),
    }


def _price(job: Row, plan: str, parts: int) -> int:
    """Historical sizing only. Lyon's duration is assumed to be on-site time."""
    travel = 0 if plan else 6900
    if job["Etat"] == "CLIENT ABSENT":
        return travel
    if job["Type"] == "CTRL FLUIDE":
        return 0 if plan else 13500
    hours, _, minutes = job["Durée"].rpartition("h")
    duration = int(hours or 0) * 60 + int(minutes)
    labor = 4300 * max(2, (duration + 29) // 30)
    if job["Type"] == "RETOUR":
        travel = 0
        if plan:
            labor = 0
    elif plan in ("Confort", "Premium"):
        labor = 0
    return travel + labor + (0 if plan == "Premium" else parts)


def _possible_links(
    visits: list[Row], bills: list[Row], direct: dict[str, Row]
) -> dict[str, str]:
    """Allocate each unreferenced invoice once, before filtering the study period."""
    pending: dict[str, deque[tuple[date, str]]] = defaultdict(deque)
    for job in sorted(visits, key=lambda v: parse_day(v["Date interv"])):
        if job["N° bon"] not in direct and job["Code client"]:
            pending[job["Code client"]].append(
                (parse_day(job["Date interv"]), job["N° bon"])
            )
    links = {}
    for bill in sorted(bills, key=lambda b: parse_day(b["Date"])):
        if bill["Réf. bon"]:
            continue
        day = parse_day(bill["Date"])
        queue = pending[bill["Code client"]]
        while queue and (day - queue[0][0]).days > 60:
            queue.popleft()
        if queue and queue[0][0] <= day:
            links[queue.popleft()[1]] = bill["N° pièce"]
    return links


def _risk(visits: list[Row], bills: list[Row]) -> dict:
    sales = {
        p["ref"]: _cents(p["prix_vente_ht"]) for p in read_csv("stock/catalogue_pieces")
    }
    parts: Counter[str] = Counter()
    for use in read_csv("interventions/pieces_utilisees"):
        parts[use["intervention_id"]] += round(
            sales[use["ref_piece"]] * Decimal(use["quantite"])
        )
    fleet = {m["equipement_id"]: m for m in read_csv("parc/parc_equipements")}
    contracts = {c["client_ref"]: c for c in read_csv("contrats/contrats_maintenance")}
    services = [
        j
        for j in visits
        if j["Etat"] in ("TERMINEE", "CLIENT ABSENT")
        and j["Type"] in ("DEP", "RETOUR", "CTRL FLUIDE")
    ]
    invoices = [b for b in bills if b["Nature"] == "INTERVENTION"]
    direct = {b["Réf. bon"]: b for b in invoices if b["Réf. bon"]}
    possible = _possible_links(services, invoices, direct)
    counts: Counter[str] = Counter()
    totals: Counter[str] = Counter()
    samples: dict[str, str] = {}
    for job in services:
        key, client = job["N° bon"], job["Code client"]
        day = parse_day(job["Date interv"])
        machine = fleet.get(job["Matériel"])
        contract = contracts.get(client)
        # A customer-level fallback on a free-text machine is only a sizing assumption.
        plan = ""
        if (
            contract
            and (not machine or machine["contrat_id"] == contract["contrat_id"])
            and parse_day(contract["date_debut"]) <= day
            and (not contract["date_fin"] or day <= parse_day(contract["date_fin"]))
        ):
            plan = contract["formule"]
        amount = _price(job, plan, parts[key])
        bill = direct.get(key)
        if bill:
            counts["references"] += 1
            counts["exact"] += _cents(bill["Total HT"]) == amount
        if not RISK_START <= day <= RISK_END:
            continue
        if amount:
            counts["billable"] += 1
            if bill:
                counts["linked"] += 1
                if (parse_day(bill["Date"]) - day).days <= 42:
                    continue
                category = "late"
            elif key in possible:
                category = "possible"
            else:
                category = "unmatched"
                counts["entered"] += bool(job["Saisi le"])
        elif bill and plan:
            category = "covered"
            amount = _cents(bill["Total HT"])
        else:
            continue
        counts[category] += 1
        totals[category] += amount
        invoice = bill["N° pièce"] if bill else possible.get(key)
        samples.setdefault(category, f"{key} · {invoice}" if invoice else key)
    return {"counts": counts, "totals": totals, "samples": samples}


@cache
def _baseline() -> dict:
    paris = _billing(
        read_csv("interventions/interventions_idf"),
        read_csv("finance/factures_idf_sage"),
        False,
    )
    visits = read_csv("interventions/interventions_lyon")
    bills = read_csv("finance/factures_lyon_ebp")
    return {
        "paris": paris,
        "lyon": _billing(visits, bills, True),
        "reporting": _reporting(visits),
        "risk": _risk(visits, bills),
    }


def context(s: dict, args: dict) -> dict:
    """Scenario inputs from SPEC. No replay action can change the historical export."""
    scenarios = [("Prudent", 36, 80), ("Central", 230, 241), ("Haut", 517, 402)]
    return dict(
        **_baseline(),
        monthly=MONTHLY,
        annual=MONTHLY * 12,
        forecast=[
            (name, repairs, returns, 10000 * repairs - 2000 * returns - MONTHLY * 12)
            for name, repairs, returns in scenarios
        ],
    )
