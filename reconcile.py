"""Reproduce the office review queues at close of 1 December, before replay edits."""

import json
import re
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from evidence import AS_OF, DATA, Row, invoices, parse_day, read_csv

MAILBOX = "devis@brevane-fc.fr"
YEARS = {
    "Polarys": 2,
    "Glacéo": 2,
    "Vulcane": 2,
    "Kalda": 1,
    "Frigonord": 1,
    "Thermaline": 1,
    "Inoxa": 1,
}
CONSUMABLES = {"FLUID", "FILTR", "JOINT", "SONDE", "THERM", "CONTA", "CONDO"}


class Quote(NamedTuple):
    status: str
    cents: int
    request_age: int
    sent_age: int | None
    outbound: str
    warning: tuple[str, str] | None


class Bill(NamedTuple):
    cents: int
    days_left: int
    candidates: tuple[str, ...]


class Warranty(NamedTuple):
    cents: int
    days_left: int


def _cents(value: str) -> int:
    return int(Decimal("".join(value.split()).replace(",", ".")) * 100)


def quotes() -> dict[str, Quote]:
    """Keep thread suggestions separate from direct proof of sending."""
    contacts = {r["id_client"]: r["email"] for r in read_csv("crm/clients_idf_sellsy")}
    sent: dict[str, str] = {}
    requests: dict[str, Row] = {}
    warnings: dict[str, Row] = {}
    with (DATA / "messagerie/courriels.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            if MAILBOX not in line:
                continue
            mail = json.loads(line)
            if mail["boite"] != MAILBOX or parse_day(mail["date"][:10]) > AS_OF:
                continue
            if mail["de"] == MAILBOX:
                for key in re.findall(r"\b(?:DV\d{2}-\d+|DLY-\d+)\b", mail["objet"]):
                    sent[key] = mail["id"]
            elif mail["id"] == mail["thread"]:
                requests[mail["id"]] = mail
            elif re.search(
                "concurrent|autre devis en face", mail["corps"], re.IGNORECASE
            ):
                warnings[mail["thread"]] = mail

    result = {}
    for row in read_csv("commerce/devis"):
        key, status = row["devis_id"], row["statut"]
        if row["date_reponse"] or status not in {
            "a_envoyer",
            "en_attente",
            "sans_reponse",
        }:
            continue
        requested = (AS_OF - parse_day(row["date_demande"])).days
        age = (AS_OF - parse_day(row["date_envoi"])).days if row["date_envoi"] else None
        if status == "sans_reponse" and (age is None or age > 30):
            continue
        warning = None
        for thread, message in warnings.items():
            origin = requests.get(thread)
            if (
                origin
                and contacts.get(row["client_ref"]) == origin["de"] == message["de"]
                and origin["date"][:10] == row["date_demande"]
                and row["objet"].casefold()
                in (origin["objet"] + " " + origin["corps"]).casefold()
            ):
                warning = (thread, message["id"])
        due = requested >= 3 if status == "a_envoyer" else age is not None and age >= 7
        if due or warning:
            result[key] = Quote(
                status,
                _cents(row["montant_ht"]),
                requested,
                age,
                sent.get(key, ""),
                warning,
            )
    return result


def _customers() -> dict[str, str]:
    """Only use a complete SIRET to suggest additional manual invoice checks."""
    result: dict[str, str] = {}
    for source, code, field in (
        ("idf_sellsy", "id_client", "siret"),
        ("lyon_ebp", "Code", "Siret"),
    ):
        for row in read_csv("crm/clients_" + source):
            digits = re.sub(r"\D", "", row[field])
            if len(digits) == 14:
                result[row[code]] = digits
    return result


def _expected(job: Row, lyon: bool) -> int:
    raw = job["Durée"] if lyon else job["duree_sur_site_min"]
    hours, _, minutes = raw.partition("h") if "h" in raw else ("0", "", raw)
    units = max(2, (60 * int(hours) + int(minutes) + 29) // 30)
    return 6900 + 4300 * units if lyon else 7900 + 4600 * units


def visits() -> tuple[dict[str, Bill], dict[tuple[str, str], Warranty]]:
    """Use paid and unpaid bills. Only recorded replacements can support a claim."""
    fleet = {r["equipement_id"]: r for r in read_csv("parc/parc_equipements")}
    contracts = {r["client_ref"] for r in read_csv("contrats/contrats_maintenance")}
    catalog = {r["ref"]: r for r in read_csv("stock/catalogue_pieces")}
    used: dict[str, list[str]] = defaultdict(list)
    for row in read_csv("interventions/pieces_utilisees"):
        used[row["intervention_id"]].append(row["ref_piece"])
    filed = {
        (r["intervention_id"], r["ref_piece"])
        for r in read_csv("stock/garanties_constructeur")
    }
    siret = _customers()
    direct: set[str] = set()
    possible: dict[tuple[bool, str, int], list[tuple[str, date]]] = defaultdict(list)
    for number, row in invoices().items():
        lyon = "Réf. bon" in row
        ref = row["Réf. bon" if lyon else "intervention_id"]
        if ref:
            direct.add(ref)
        elif row["Nature" if lyon else "nature"].lower() == "intervention":
            client = row["client"]
            price = _cents(row["Total HT" if lyon else "montant_ht"])
            issue = parse_day(row["Date" if lyon else "date_facture"])
            possible[lyon, siret.get(client, client), price].append((number, issue))

    bills, warranties = {}, {}
    for branch in ("lyon", "idf"):
        lyon = branch == "lyon"
        jobs = read_csv("interventions/interventions_" + branch)
        field = "N° bon" if lyon else "intervention_id"
        counts = Counter(j[field] for j in jobs)
        for job in jobs:
            key = job[field]
            if (
                counts[key] != 1
                or job["Etat" if lyon else "statut"].lower() != "terminee"
                or job["Résultat" if lyon else "resultat"] != "resolu"
            ):
                continue
            day = parse_day(
                job["Date interv"] if lyon else job["debut_intervention"][:10]
            )
            age = (AS_OF - day).days
            client = job["Code client" if lyon else "client_ref"]
            machine = fleet.get(job["Matériel" if lyon else "equipement_id"])
            if (
                not 0 <= age <= 60
                or not client
                or not machine
                or machine["client_ref"] != client
            ):
                continue
            if (
                21 <= age < 42
                and key not in direct
                and key not in used
                and job["Type" if lyon else "type"] in {"DEP", "depannage"}
                and not (
                    client in contracts
                    or machine["contrat_id"]
                    or job.get("contrat_id")
                )
            ):
                amount = _expected(job, lyon)
                options = possible[lyon, siret.get(client, client), amount]
                matches = tuple(
                    n for n, issue in options if 0 <= (issue - day).days <= 42
                )
                bills[key] = Bill(amount, 42 - age, matches)

            brand = machine["marque"]
            if (
                key not in used
                or not machine["date_mise_en_service"]
                or brand not in YEARS
            ):
                continue
            start = parse_day(machine["date_mise_en_service"])
            anniversary = (start.year + YEARS[brand], start.month, start.day)
            if start > day or (day.year, day.month, day.day) >= anniversary:
                continue
            for part in used[key]:
                item = catalog[part]
                if (
                    item["marque"] == brand
                    and item["famille"] not in CONSUMABLES
                    and (key, part) not in filed
                ):
                    warranties[key, part] = Warranty(
                        _cents(item["prix_achat_ht"]) + 6500, 60 - age
                    )
    return bills, warranties
