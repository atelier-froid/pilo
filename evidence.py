"""Reproduce Pilo's evidence from the December 2026 Brévane export."""

import csv
import json
import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "replay_data"
if not DATA.is_dir():
    DATA = ROOT / ".local/event/data"
AS_OF = date(2026, 12, 1)
MAILBOX = "compta@brevane-fc.fr"
REFERENCE = re.compile(r"\b(?:LY-F|FA)20\d{2}-\d+\b")
Row = dict[str, str]


def read_csv(name: str) -> list[Row]:
    """The Lyon exports use French delimiters and may have a BOM."""
    with (DATA / f"{name}.csv").open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=";" if "lyon" in name else ","))


def parse_day(value: str) -> date:
    """Parse ISO dates and both Lyon date formats."""
    if "/" in value:
        fmt = "%d/%m/%y" if len(value) == 8 else "%d/%m/%Y"
        return datetime.strptime(value, fmt).date()
    return date.fromisoformat(value)


def invoices() -> dict[str, Row]:
    """Preserve raw columns alongside normalized fields."""
    result = {}
    for branch in ("idf_sage", "lyon_ebp"):
        for row in read_csv("finance/factures_" + branch):
            number = row.get("N° pièce") or row["numero"]
            if number in result:
                raise ValueError(f"Duplicate invoice {number}")
            row["due"] = row.get("Echéance") or row["date_echeance"]
            row["paid"] = row.get("Réglée le", row.get("date_reglement", ""))
            gross = row.get("Total TTC") or row["montant_ttc"]
            row["ttc"] = "".join(gross.split()).replace(",", ".")
            row["client"] = row.get("Code client") or row["client_ref"]
            result[number] = row
    return result


def signals() -> tuple[dict[str, str], dict[str, str], set[str]]:
    """Compare first inbound complaint and last outbound collection timestamps."""
    complaints: dict[str, str] = {}
    reminders: dict[str, str] = {}
    mentioned: set[str] = set()
    with (DATA / "messagerie/courriels.jsonl").open(encoding="utf-8") as stream:
        for line in stream:
            mail = json.loads(line)
            stamp = mail["date"]
            if mail["boite"] != MAILBOX or parse_day(stamp[:10]) > AS_OF:
                continue
            subject = mail["objet"].lower()
            for number in REFERENCE.findall(mail["objet"]):
                mentioned.add(number)
                if mail["de"] != MAILBOX and "erreur" in subject:
                    complaints[number] = min(stamp, complaints.get(number, stamp))
                if mail["de"] == MAILBOX and ("relance" in subject or "mise en demeure" in subject):
                    reminders[number] = max(stamp, reminders.get(number, stamp))
    return complaints, reminders, mentioned


def matches_tariff(job: Row, invoice: Row, fleet: dict[str, Row]) -> bool:
    """Check IDF standard travel and labor for a simple weekday repair."""
    machine = fleet.get(job["equipement_id"])
    if not machine or machine["client_ref"] != invoice["client"] or machine["contrat_id"]:
        return False
    if job["client_ref"] != invoice["client"] or job["contrat_id"] or invoice["contrat_id"]:
        return False
    if (job["type"], job["statut"], job["resultat"]) != ("depannage", "terminee", "resolu"):
        return False
    day = parse_day(job["debut_intervention"][:10])
    if day.year != 2026 or day.weekday() >= 5:
        return False
    units = max(2, (int(job["duree_sur_site_min"]) + 29) // 30)
    return Decimal(invoice["montant_ht"]) == 79 + 46 * units


def first_reminders(book: dict[str, Row], overdue: set[str], mentioned: set[str]) -> set[str]:
    """Find a deliberately narrow set for manual review before any reminder."""
    jobs = read_csv("interventions/interventions_idf")
    counts = Counter(j["intervention_id"] for j in jobs)
    unique = {j["intervention_id"]: j for j in jobs if counts[j["intervention_id"]] == 1}
    fleet = {r["equipement_id"]: r for r in read_csv("parc/parc_equipements")}
    parts = {r["intervention_id"] for r in read_csv("interventions/pieces_utilisees")}
    contracts = {r["client_ref"] for r in read_csv("contrats/contrats_maintenance")}
    open_counts = Counter(book[n]["client"] for n in overdue)
    candidates = set()
    for number in overdue - mentioned:
        row = book[number]
        if row.get("nature") != "intervention" or row["nb_relances"] != "0":
            continue
        if row["client"] in contracts or open_counts[row["client"]] != 1:
            continue
        key = row["intervention_id"]
        if key in unique and key not in parts and matches_tariff(unique[key], row, fleet):
            candidates.add(number)
    return candidates


def main() -> None:
    """Count each invoice once. All printed amounts include VAT."""
    book = invoices()
    overdue = {n for n, r in book.items() if not r["paid"] and parse_day(r["due"]) < AS_OF}
    complaints, reminders, mentioned = signals()
    disputed = set(complaints) & book.keys()
    later = {n for n in disputed if reminders.get(n, "") > complaints[n]}
    drafts = first_reminders(book, overdue, mentioned)
    print("Invoices", len(book))
    print("Lyon service invoices without job ref",
          sum(i.get("Nature") == "INTERVENTION" and not i["Réf. bon"] for i in book.values()))
    for label, numbers in [
        ("Overdue", overdue), ("Complaint signal", disputed),
        ("Later collection", later), ("Overdue with complaint", overdue & disputed),
        ("Overdue with later collection", overdue & later), ("First review", drafts),
    ]:
        print(label, len(numbers), f"{sum(Decimal(book[n]['ttc']) for n in numbers):,.2f} EUR TTC")
    print("First review IDs", *sorted(drafts))


if __name__ == "__main__":
    main()
