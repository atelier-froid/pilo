"""Facturation, envoi des factures et recouvrement."""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from typing import Any

from evidence import invoices, parse_day, read_csv, signals

DEFAULT_NOW = datetime(2026, 12, 1, 7, 30)
CFO_RECEIVABLES_CENTS = 347_000_000
TRAVEL = {"Gennevilliers": 7_900, "Vénissieux": 6_900}
LABOR_HALF_HOUR = {"Gennevilliers": 4_600, "Vénissieux": 4_300}
LEAK_CHECK = {"Gennevilliers": 14_500, "Vénissieux": 13_500}
REMINDER_DAYS = {1: 13, 2: 33, 3: 53, 4: 73}
STATUS_ORDER = {"review": 0, "ready": 1, "issued": 2, "sent": 3}
STATUS_LABELS = {
    "ready": "Prêt à valider",
    "review": "À vérifier",
    "issued": "Émise",
    "sent": "Envoyée",
}
INVOICE_PAGE_SIZE = 12
AGING: dict[str, tuple[str, Callable[[int], bool]]] = {
    "not_due": ("Non échu", lambda d: d <= 0),
    "1-13": ("1–13 jours", lambda d: 1 <= d <= 13),
    "14-30": ("14–30 jours", lambda d: 14 <= d <= 30),
    "31-60": ("31–60 jours", lambda d: 31 <= d <= 60),
    "61-90": ("61–90 jours", lambda d: 61 <= d <= 90),
    "91-180": ("91–180 jours", lambda d: 91 <= d <= 180),
    "180+": ("> 180 jours", lambda d: d > 180),
}
INVOICE_STATES = {
    "paid": "Payées",
    "open": "Ouvertes",
    "overdue": "En retard",
    **{key: label for key, (label, _) in AGING.items()},
}
WARRANTY_MONTHS = {
    "Polarys": 24,
    "Glacéo": 24,
    "Vulcane": 24,
    "Frigonord": 12,
    "Thermaline": 12,
    "Inoxa": 12,
    "Kalda": 12,
}


def money(cents: int) -> str:
    """Format integer cents as a French euro amount."""
    value = Decimal(int(cents)) / Decimal(100)
    text = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{text} €"


def _cents(value: object) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, Decimal):
        amount = value
    else:
        raw = str(value).strip().replace("€", "")
        raw = raw.replace("\xa0", "").replace("\u202f", "").replace(" ", "")
        if not raw:
            raise ValueError("Montant invalide.")
        try:
            amount = Decimal(raw.replace(",", "."))
        except InvalidOperation as exc:
            raise ValueError("Montant invalide.") from exc
    if not amount.is_finite():
        raise ValueError("Montant invalide.")
    try:
        return int((amount * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    except InvalidOperation as exc:
        raise ValueError("Montant invalide.") from exc


def _ttc_cents(ht_cents: int) -> int:
    return ht_cents + (ht_cents * 20 + 50) // 100


def _euros_short(cents: int) -> str:
    return f"{cents // 100},{cents % 100:02d} €"


def _hours_label(units: int) -> str:
    hours = units / 2
    return f"{hours:g} h".replace(".", ",")


@lru_cache(maxsize=1)
def _book() -> dict[str, dict[str, str]]:
    return invoices()


@lru_cache(maxsize=1)
def _signals() -> tuple[dict[str, str], dict[str, str], set[str]]:
    return signals()


@lru_cache(maxsize=1)
def _fleet() -> dict[str, dict[str, str]]:
    return {row["equipement_id"]: row for row in read_csv("parc/parc_equipements")}


@lru_cache(maxsize=1)
def _contracts() -> dict[str, dict[str, str]]:
    return {row["contrat_id"]: row for row in read_csv("contrats/contrats_maintenance")}


@lru_cache(maxsize=1)
def _catalog() -> dict[str, dict[str, str]]:
    return {row["ref"]: row for row in read_csv("stock/catalogue_pieces")}


@lru_cache(maxsize=1)
def _quotes() -> dict[str, dict[str, str]]:
    return {row["devis_id"]: row for row in read_csv("commerce/devis")}


@lru_cache(maxsize=1)
def _clients_idf() -> dict[str, dict[str, str]]:
    return {row["id_client"]: row for row in read_csv("crm/clients_idf_sellsy")}


@lru_cache(maxsize=1)
def _clients_lyon() -> dict[str, dict[str, str]]:
    return {row["Code"]: row for row in read_csv("crm/clients_lyon_ebp")}


@lru_cache(maxsize=1)
def _chains() -> dict[str, str]:
    return {
        key: row["enseigne_groupe"].strip()
        for key, row in _clients_idf().items()
        if row.get("enseigne_groupe", "").strip()
    }


@lru_cache(maxsize=1)
def _invoice_refs() -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for number, row in _book().items():
        for key in ("intervention_id", "Réf. bon"):
            ref = (row.get(key) or "").strip()
            if ref:
                result.setdefault(ref, []).append(number)
    return result


def _raw_relances(row: dict[str, str]) -> int | None:
    raw = row.get("nb_relances") if "nb_relances" in row else row.get("Relances", "")
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


@lru_cache(maxsize=1)
def _invoice_facts() -> list[dict[str, Any]]:
    facts: list[dict[str, Any]] = []
    for number, row in _book().items():
        is_paris = number.startswith("FA")
        branch = "Gennevilliers" if is_paris else "Vénissieux"
        client = (row.get("client") or "").strip()
        if is_paris:
            crm = _clients_idf().get(client, {})
            client_name = crm.get("raison_sociale") or row.get("client_libelle") or client
            brand = crm.get("enseigne_groupe", "").strip()
        else:
            crm = _clients_lyon().get(client, {})
            client_name = crm.get("Nom") or client
            brand = ""
        paid_raw = (row.get("paid") or "").strip()
        try:
            invoice_date = parse_day(row.get("date_facture") or row.get("Date") or "")
            due = parse_day(row.get("due") or "")
            paid_date = parse_day(paid_raw) if paid_raw else None
        except ValueError:
            continue
        facts.append(
            {
                "number": number,
                "branch": branch,
                "city": "Paris" if is_paris else "Lyon",
                "client": client,
                "client_name": client_name or client or "Client non identifié",
                "brand": brand,
                "invoice_date": invoice_date,
                "due": due,
                "ttc": _cents(row.get("ttc") or "0"),
                "ht": _cents(row.get("montant_ht") or row.get("Total HT") or row.get("ttc") or "0"),
                "paid_raw": paid_date,
                "rel_raw": _raw_relances(row),
                "job_ref": (row.get("intervention_id") or row.get("Réf. bon") or "").strip(),
                "nature": (row.get("nature") or row.get("Nature") or "").strip().lower(),
            }
        )
    return facts


def _now(s: dict[str, Any]) -> datetime:
    value = s.get("now")
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    return DEFAULT_NOW


def _state(s: dict[str, Any]) -> dict[str, Any]:
    state = s.setdefault("finance", {})
    for key in (
        "reminded",
        "confirmed_zero",
        "last_sent",
        "notices",
        "disputes",
        "payments",
        "clients",
        "number_seq",
        "sent_back",
        "sources",
        "possible_claims",
        "notes",
    ):
        state.setdefault(key, {})
    return state


def _defaults(s: dict[str, Any]) -> None:
    s.setdefault("now", DEFAULT_NOW)
    s.setdefault("jobs", {})
    s.setdefault("outbox", {})
    s.setdefault("drafts", {})
    s.setdefault("reports", {})
    s.setdefault("alerts", {})
    _state(s)


def _parse_day(value: object, message: str = "Date invalide.") -> date:
    text = str(value).strip()
    if not text:
        raise ValueError(message)
    try:
        return parse_day(text)
    except ValueError as exc:
        raise ValueError(message) from exc


def _resolve_branch(job: dict[str, Any], client: str) -> str:
    agence = str(job.get("agence") or job.get("branch") or "").strip()
    if agence in {"Vénissieux", "Lyon"}:
        return "Vénissieux"
    if agence in {"Gennevilliers", "Paris"}:
        return "Gennevilliers"
    return "Vénissieux" if client.startswith("411LY") else "Gennevilliers"


def _service_date(job: dict[str, Any], report: dict[str, Any], today: date) -> date:
    for source in (report, job):
        for key in ("service_date", "date_service", "date_intervention", "date_prevue", "date"):
            value = source.get(key)
            if value:
                try:
                    return _parse_day(value)
                except ValueError:
                    continue
    return today


def _signatures_ok(job: dict[str, Any], report: dict[str, Any]) -> bool:
    if "status" in report and report["status"] != "signed":
        return False
    if ("status" in report or "tech_signature" in report or "customer_signature" in report) and not (
        report.get("tech_signature") and (report.get("customer_signature") or report.get("outcome") == "client_absent")
    ):
        return False
    for source in (report, job):
        if source.get("missing_signature"):
            return False
        for key in ("client_signed", "signed_client", "signature_client", "signed_by_client"):
            if key in source and (source[key] is False or source[key] is None or str(source[key]).strip() == ""):
                return False
        for key in ("technician_signed", "tech_signed", "signature_technicien", "signed_by_technician"):
            if key in source and (source[key] is False or source[key] is None or str(source[key]).strip() == ""):
                return False
    signatures = report.get("signatures") or job.get("signatures")
    if isinstance(signatures, dict):
        lowered = {str(key).strip().lower(): value for key, value in signatures.items()}
        tech = any(lowered.get(key) for key in ("technicien", "technician", "tech", "agent"))
        client = any(lowered.get(key) for key in ("client", "customer", "buyer", "acheteur"))
        return tech and client
    if isinstance(signatures, (list, tuple)):
        return len(signatures) >= 2
    return True


def _job_signed(job: dict[str, Any], report: dict[str, Any]) -> bool:
    phase = str(job.get("phase") or "").strip().lower()
    if phase in {"signed", "signe", "signé"}:
        return True
    if job.get("signed") is True or report.get("signed") is True:
        return True
    if report.get("second_signature"):
        return True
    return bool(report.get("signature_client") and report.get("signature_technicien"))


def _duration_minutes(job: dict[str, Any], report: dict[str, Any]) -> int:
    for source in (report, job):
        for key in ("elapsed_min", "duree_sur_site_min", "duree_min", "duration_min", "duree", "duration"):
            value = source.get(key)
            if value is None or str(value).strip() == "":
                continue
            raw = str(value).strip().lower().replace(" ", "")
            if "h" in raw:
                hours_part, _, minutes_part = raw.partition("h")
                try:
                    hours = int(hours_part or "0")
                    minutes = int((minutes_part or "0").rstrip("min"))
                    if hours * 60 + minutes > 0:
                        return hours * 60 + minutes
                except ValueError:
                    pass
            try:
                number = int(float(raw.rstrip("min")))
                if number > 0:
                    return number
            except ValueError:
                pass
    slot = str(job.get("creneau_prevu") or "")
    if "-" in slot:
        try:
            start_text, end_text = slot.split("-", 1)
            start = datetime.strptime(start_text.strip(), "%H:%M")
            end = datetime.strptime(end_text.strip(), "%H:%M")
            minutes = int((end - start).total_seconds() // 60)
            if minutes > 0:
                return minutes
        except ValueError:
            pass
    return 60


def _labor_units(minutes: int) -> int:
    return max(2, math.ceil(max(minutes, 0) / 30))


def _normalize_parts(value: object) -> list[tuple[str, int]]:
    totals: dict[str, int] = {}
    order: list[str] = []

    def add(ref: object, qty: object = 1) -> None:
        key = str(ref or "").strip()
        if not key:
            return
        try:
            quantity = int(float(str(qty).replace(",", ".")))
        except (TypeError, ValueError):
            quantity = 1
        if quantity <= 0:
            return
        if key not in totals:
            order.append(key)
            totals[key] = 0
        totals[key] += quantity

    if isinstance(value, dict):
        if any(key in value for key in ("ref", "ref_piece", "piece", "reference")):
            ref = value.get("ref") or value.get("ref_piece") or value.get("piece") or value.get("reference")
            qty = value.get("quantite", value.get("qty", value.get("quantity", 1)))
            add(ref, qty)
        else:
            for ref, item in value.items():
                if isinstance(item, dict):
                    add(ref, item.get("quantite", item.get("qty", item.get("quantity", 1))))
                else:
                    add(ref, item)
    elif isinstance(value, Iterable) and not isinstance(value, (str, bytes)):
        for item in value:
            if isinstance(item, dict):
                ref = item.get("ref") or item.get("ref_piece") or item.get("piece") or item.get("reference")
                qty = item.get("quantite", item.get("qty", item.get("quantity", 1)))
                add(ref, qty)
            else:
                add(item, 1)
    elif value:
        add(value, 1)
    return [(ref, totals[ref]) for ref in order]


def _extract_parts(job: dict[str, Any], report: dict[str, Any]) -> list[tuple[str, int]]:
    for key in ("parts", "pieces", "pieces_utilisees", "installed_parts", "parts_used"):
        if key in report and report[key] is not None:
            return _normalize_parts(report[key])
    for key in ("parts", "pieces", "pieces_utilisees"):
        if key in job and job[key] is not None:
            return _normalize_parts(job[key])
    if report.get("no_parts") or report.get("sans_piece"):
        return []
    if report.get("piece_installee"):
        return _normalize_parts(report["piece_installee"])
    if job.get("picked") and job.get("piece_attendue"):
        return [(str(job["piece_attendue"]).strip(), 1)]
    return []


def _price_total(price: object) -> int | None:
    if not isinstance(price, dict):
        return None
    for key in ("total_cents", "amount_cents", "total_ht_cents"):
        if price.get(key) is not None:
            try:
                return int(price[key])
            except (TypeError, ValueError):
                pass
    for key in ("total", "total_ht", "amount_ht", "montant_ht", "amount"):
        value = price.get(key)
        if value is None or str(value).strip() == "":
            continue
        if isinstance(value, int) and not isinstance(value, bool):
            return value
        try:
            return _cents(value)
        except ValueError:
            pass
    lines = price.get("lines")
    if isinstance(lines, dict) and lines:
        total = 0
        for value in lines.values():
            try:
                total += value if isinstance(value, int) and not isinstance(value, bool) else _cents(value)
            except ValueError:
                continue
        return total
    return None


def _contract_valid(contract: dict[str, str], service_date: date) -> bool:
    if (contract.get("statut") or "").strip().lower() != "actif":
        return False
    try:
        start = parse_day(contract.get("date_debut") or "")
    except ValueError:
        return False
    if service_date < start:
        return False
    finish = (contract.get("date_fin") or "").strip()
    if finish:
        try:
            if service_date > parse_day(finish):
                return False
        except ValueError:
            return False
    return True


def _put_line(lines: dict[str, int], label: str, cents: int) -> None:
    unique = label
    suffix = 2
    while unique in lines:
        unique = f"{label} ({suffix})"
        suffix += 1
    lines[unique] = int(cents)


def _client_name(branch: str, client: str) -> str:
    if branch == "Gennevilliers":
        row = _clients_idf().get(client, {})
        return row.get("raison_sociale") or client
    row = _clients_lyon().get(client, {})
    return row.get("Nom") or client


def _existing_invoice(job: dict[str, Any], report: dict[str, Any]) -> str | None:
    refs: list[str] = []
    for source in (report, job):
        for key in ("intervention_id", "reference", "ref", "planif_id"):
            value = str(source.get(key) or "").strip()
            if value and value not in refs:
                refs.append(value)
    index = _invoice_refs()
    for ref in refs:
        if ref in index:
            return index[ref][0]
    return None


def _month_end(day: date) -> date:
    if day.month == 12:
        return date(day.year + 1, 1, 1) - timedelta(days=1)
    return date(day.year, day.month + 1, 1) - timedelta(days=1)


def _possible_claim(machine: dict[str, str] | None, parts: list[tuple[str, int]], service_date: date) -> bool:
    if not machine:
        return False
    brand = (machine.get("marque") or "").strip()
    months = WARRANTY_MONTHS.get(brand)
    if not months or not parts:
        return False
    try:
        installed = parse_day(machine.get("date_mise_en_service") or "")
    except ValueError:
        return False
    month_index = installed.month - 1 + months
    expiry_year = installed.year + month_index // 12
    expiry_month = month_index % 12 + 1
    expiry_day = min(installed.day, _month_end(date(expiry_year, expiry_month, 1)).day)
    if not installed <= service_date < date(expiry_year, expiry_month, expiry_day):
        return False
    catalog = _catalog()
    return any((catalog.get(ref, {}).get("marque") or "").strip() == brand for ref, _ in parts)


def _build_draft(s: dict[str, Any], job_id: str, job: dict[str, Any], report: dict[str, Any]) -> tuple[dict[str, Any], str, bool]:
    today = _now(s).date()
    reasons: list[str] = []
    lines: dict[str, int] = {}
    client = str(job.get("client_ref") or report.get("client_ref") or "").strip()
    branch = _resolve_branch(job, client)
    service_date = _service_date(job, report, today)

    if not _signatures_ok(job, report):
        reasons.append("Signature client ou technicien manquante")
    if report.get("disputed") or report.get("dispute") or report.get("litige") or job.get("disputed"):
        reasons.append("Rapport contesté")
    if report.get("price_change") or report.get("changed_price"):
        reasons.append("Prix modifié à vérifier")
    if report.get("prior_invoice_uncertain") or report.get("ambiguous_invoice"):
        reasons.append("Facture antérieure incertaine")
    if report.get("parts_approved") is False or job.get("parts_approved") is False:
        reasons.append("Pièces hors périmètre approuvé")

    equipment_id = str(job.get("equipement_id") or report.get("equipement_id") or "").strip()
    machine = _fleet().get(equipment_id) if equipment_id else None
    if machine is None:
        if equipment_id:
            reasons.append(f"Machine en texte libre « {equipment_id} » : couverture à vérifier")
        else:
            reasons.append("Machine non renseignée : couverture à vérifier")
    elif machine.get("client_ref") and client and machine.get("client_ref") != client:
        reasons.append("Client de la machine différent du client de l'intervention")

    crm = _clients_idf() if branch == "Gennevilliers" else _clients_lyon()
    if not client:
        reasons.append("Client non identifié")
    elif client not in crm:
        reasons.append("Client ambigu ou absent du CRM")

    existing = _existing_invoice(job, report)
    if existing:
        reasons.append(f"Facture existante pour la référence : {existing}")

    quote_id = str(job.get("quote_id") or report.get("quote_id") or "").strip()
    replacement = report.get("outcome") == "remplacement"
    if replacement:
        # A proposed machine replacement is separate from the diagnostic call.
        quote_id = ""
    price = job.get("price") if isinstance(job.get("price"), dict) else report.get("price")
    accepted_total = _price_total(price)
    approved = job.get("approved") if "approved" in job else report.get("approved")
    source = ""
    total = 0
    parts: list[tuple[str, int]] = []

    if job.get("type") == "visite_devis":
        source = "Grille tarifaire 2026 — visite préalable au devis gratuite"
    elif quote_id:
        quote = _quotes().get(quote_id)
        source = f"Devis accepté {quote_id}"
        if not quote:
            reasons.append(f"Devis {quote_id} introuvable")
            _put_line(lines, f"Devis {quote_id} introuvable", 0)
        else:
            status = (quote.get("statut") or "").strip().lower()
            if status not in {"accepte", "accepté"}:
                reasons.append(f"Devis {quote_id} non accepté ({status or 'statut inconnu'})")
            if client and quote.get("client_ref") != client:
                reasons.append(f"Devis {quote_id} rattaché à un autre client")
            total = _cents(quote.get("montant_ht") or "0")
            objet = (quote.get("objet") or "").strip()
            _put_line(lines, f"Devis accepté {quote_id}" + (f" — {objet}" if objet else ""), total)
            if accepted_total is not None and accepted_total != total:
                reasons.append(f"Montant du devis {money(total)} différent du prix accepté {money(accepted_total)}")
        if approved is False:
            reasons.append("Devis non approuvé")
    else:
        plan: str | None = None
        contract_id = ""
        if machine:
            contract_id = (machine.get("contrat_id") or "").strip()
        if not contract_id:
            contract_id = str(job.get("contrat_id") or report.get("contrat_id") or "").strip()
        if contract_id:
            contract = _contracts().get(contract_id)
            if not contract:
                reasons.append(f"Contrat {contract_id} introuvable")
            elif client and contract.get("client_ref") != client:
                reasons.append(f"Contrat {contract_id} rattaché à un autre client")
            elif not _contract_valid(contract, service_date):
                finish = (contract.get("date_fin") or "").strip()
                detail = f", fin {finish}" if finish else ""
                reasons.append(f"Lien contrat obsolète : {contract_id} ({contract.get('statut')}{detail})")
            else:
                plan = (contract.get("formule") or "").strip()
                if plan not in {"Essentiel", "Confort", "Premium"}:
                    reasons.append(f"Formule de contrat inconnue : {plan or 'vide'}")
                    plan = None
        if plan:
            source = f"Contrat {contract_id} — {plan} valide au {service_date:%d/%m/%Y}"
        elif contract_id:
            source = f"Contrat {contract_id} non applicable — tarif hors contrat {'Paris' if branch == 'Gennevilliers' else 'Lyon'}"
        else:
            source = f"Tarif hors contrat 2026 — {'Paris' if branch == 'Gennevilliers' else 'Lyon'}"

        type_text = " ".join(
            str(value or "")
            for value in (job.get("type"), report.get("type"), report.get("outcome"), report.get("resultat"))
        ).lower()
        return_visit = (
            "revisite" in type_text
            or "retour" in type_text
            or "return" in type_text
            or bool(job.get("intervention_origine"))
        )
        absent = any(word in type_text for word in ("absent", "absence")) or bool(report.get("absent") or job.get("absent"))
        leak = not replacement and any(word in type_text for word in ("etanch", "étanch", "leak", "ctrl fluide", "controle"))
        minutes = _duration_minutes(job, report)
        parts = [] if replacement else _extract_parts(job, report)
        reserved = str(job.get("piece_attendue") or "").strip()
        if job.get("picked") is False and parts:
            reasons.append("Pièce non confirmée")
        if reserved and parts and any(ref != reserved for ref, _ in parts) and not report.get("piece_substitute"):
            reasons.append(f"Pièce installée différente de la pièce prévue ({reserved})")
        approved_parts = report.get("approved_parts") or job.get("approved_parts")
        if isinstance(approved_parts, (list, tuple, set)) and any(ref not in approved_parts for ref, _ in parts):
            reasons.append("Pièce hors périmètre approuvé")

        def add_parts(include: bool) -> int:
            subtotal = 0
            catalog = _catalog()
            for ref, quantity in parts:
                item = catalog.get(ref)
                if not item:
                    reasons.append(f"Pièce hors catalogue : {ref}")
                    _put_line(lines, f"Pièce hors catalogue — {ref} × {quantity}", 0)
                    continue
                label = f"{item.get('libelle', ref)} ({ref} × {quantity})"
                if include:
                    _put_line(lines, f"Pièces incluses — {label}", 0)
                else:
                    unit = _cents(item.get("prix_vente_ht") or "0")
                    amount = unit * quantity
                    subtotal += amount
                    _put_line(lines, label, amount)
            return subtotal

        if absent and plan:
            _put_line(lines, f"Absence client — contrat {plan}, aucun frais", 0)
        elif absent:
            fee = TRAVEL[branch]
            total = fee
            _put_line(lines, f"Déplacement hors contrat — absence client ({'Paris' if branch == 'Gennevilliers' else 'Lyon'})", fee)
            reasons.append("Absence hors contrat : déplacement à vérifier")
        elif leak and plan:
            _put_line(lines, f"Contrôle d'étanchéité inclus — contrat {plan}", 0)
        elif leak:
            fee = LEAK_CHECK[branch]
            total = fee
            _put_line(lines, f"Contrôle d'étanchéité hors contrat ({'Paris' if branch == 'Gennevilliers' else 'Lyon'})", fee)
        elif plan:
            _put_line(lines, f"Déplacement inclus — {plan}" + (" (retour)" if return_visit else ""), 0)
            if plan == "Essentiel" and not return_visit:
                units = _labor_units(minutes)
                half = LABOR_HALF_HOUR[branch]
                amount = units * half
                total += amount
                _put_line(lines, f"Main-d'œuvre Essentiel — {_hours_label(units)} ({units} × {_euros_short(half)})", amount)
            else:
                _put_line(lines, f"Main-d'œuvre incluse — {plan}" + (" (retour)" if return_visit else ""), 0)
            total += add_parts(plan == "Premium")
        else:
            if return_visit:
                _put_line(lines, "Déplacement retour déjà facturé — non refacturé", 0)
            else:
                fee = TRAVEL[branch]
                total += fee
                _put_line(lines, f"Déplacement hors contrat ({'Paris' if branch == 'Gennevilliers' else 'Lyon'})", fee)
            units = _labor_units(minutes)
            half = LABOR_HALF_HOUR[branch]
            amount = units * half
            total += amount
            _put_line(lines, f"Main-d'œuvre hors contrat — {_hours_label(units)} ({units} × {_euros_short(half)})", amount)
            total += add_parts(False)

        if accepted_total is not None and accepted_total != total:
            reasons.append(f"Montant calculé {money(total)} différent du prix accepté {money(accepted_total)}")
        if not plan and not absent:
            if approved is not True:
                reasons.append("Prix hors contrat non accepté")
        elif approved is False:
            reasons.append("Prix non accepté")

    cutoff = service_date + timedelta(days=42)
    if today >= cutoff:
        reasons.append("Délai de 6 semaines dépassé — facturation bloquée")
    status = "review" if reasons else "ready"
    draft = {
        "id": report.get("draft_id") or job_id,
        "branch": branch,
        "client": client,
        "lines": lines,
        "total": total,
        "date": service_date,
        "reason": " ; ".join(reasons),
        "status": status,
        "number": "",
    }
    claim = _possible_claim(machine, parts, service_date) or bool(report.get("manufacturer_claim"))
    return draft, source, claim


def _ensure_drafts(s: dict[str, Any]) -> None:
    state = _state(s)
    for job_id, job in list(s.get("jobs", {}).items()):
        if not isinstance(job, dict):
            continue
        report = s.get("reports", {}).get(job_id)
        if not isinstance(report, dict):
            report = {}
        if report.get("service_only") or job.get("type") == "visite_devis":
            continue
        draft_id = report.get("draft_id") or job_id
        if draft_id in s["drafts"]:
            draft = s["drafts"][draft_id]
            if report.get("draft_id"):
                reference = job.get("quote_id") or job.get("equipement_id") or job_id
                state["sources"][draft_id] = f"Rapport {job_id} · {reference}"
                machine = _fleet().get(job.get("equipement_id", ""))
                parts = _normalize_parts(report.get("parts"))
                state["possible_claims"][draft_id] = _possible_claim(machine, parts, draft["date"])
            if draft.get("status") == "ready" and (block := _billing_block(s, draft)):
                draft.update(status="review", reason=block)
            continue
        if not _job_signed(job, report):
            continue
        draft, source, claim = _build_draft(s, str(job_id), job, report)
        if report.get("outcome") == "remplacement" and not draft["total"]:
            continue
        s["drafts"][draft["id"]] = draft
        state["sources"][draft["id"]] = source
        state["possible_claims"][draft["id"]] = claim


def _billing_block(s: dict[str, Any], draft: dict[str, Any]) -> str:
    """Recheck the signed report and service date even after a manual correction."""
    today = _now(s).date()
    if today >= _draft_date(draft.get("date"), today) + timedelta(days=42):
        return "Délai de 6 semaines dépassé — facturation bloquée."
    job_id = draft["id"].removeprefix("BRO-")
    job = s["jobs"].get(job_id, {})
    report = s["reports"].get(job_id, {})
    if job.get("type") == "visite_devis":
        return "Visite préalable au devis gratuite."
    if not report or not _job_signed(job, report) or not _signatures_ok(job, report):
        return "Les deux signatures sont requises."
    if report.get("disputed") or job.get("disputed"):
        return "Rapport contesté par le client."
    if report.get("outcome") == "client_absent":
        machine = _fleet().get(job.get("equipement_id", ""))
        branch = job.get("agence", "")
        travel = TRAVEL.get(branch)
        city = "Lyon" if branch == "Vénissieux" else "Paris"
        if (
            not machine or machine["client_ref"] != job.get("client_ref")
            or machine.get("contrat_id") or job.get("contrat_id")
            or job.get("type") in ("revisite", "retour") or report.get("parts")
            or not travel or branch != draft.get("branch")
            or draft.get("total") != travel
            or draft.get("lines") != {f"Déplacement {city}": travel}
        ):
            return "Absence : seul le déplacement initial hors contrat peut être facturé."
    quote = s.get("quotes", {}).get(f"DEV-{job_id}")
    if quote and quote.get("kind") != "remplacement" and quote.get("status") != "approved":
        return "Accord du client requis sur la dernière version du devis."
    if existing := _existing_invoice(job, report):
        return f"Facture existante pour la référence : {existing}."
    return ""


def _next_number(s: dict[str, Any], branch: str, year: int) -> str:
    state = _state(s)
    base = "FA" if branch == "Gennevilliers" else "LY-F"
    key = f"{base}-{year}"
    if key not in state["number_seq"]:
        longest = 0
        for number in _book():
            if number.startswith(f"{base}{year}-"):
                try:
                    longest = max(longest, int(number.rsplit("-", 1)[1]))
                except (ValueError, IndexError):
                    continue
        for draft in s.get("drafts", {}).values():
            number = str(draft.get("number") or "")
            if number.startswith(f"{base}{year}-"):
                try:
                    longest = max(longest, int(number.rsplit("-", 1)[1]))
                except (ValueError, IndexError):
                    continue
        state["number_seq"][key] = longest
    state["number_seq"][key] += 1
    seq = state["number_seq"][key]
    if base == "FA":
        return f"FA{year}-{seq:06d}"
    return f"LY-F{year}-{seq:05d}"


def _issue_draft(s: dict[str, Any], draft: dict[str, Any]) -> None:
    if draft.get("status") in {"issued", "sent"}:
        return
    if block := _billing_block(s, draft):
        raise ValueError(block)
    year = _now(s).year
    number = str(draft.get("number") or "").strip()
    if not number:
        number = _next_number(s, str(draft.get("branch") or "Gennevilliers"), year)
    draft["number"] = number
    draft["status"] = "issued"


def _send_draft(s: dict[str, Any], draft: dict[str, Any]) -> None:
    status = draft.get("status")
    if status == "sent":
        return
    if status != "issued":
        raise ValueError("La facture doit d'abord être émise.")
    number = str(draft.get("number") or "").strip()
    if not number:
        raise ValueError("Numéro de facture manquant.")
    client = str(draft.get("client") or "").strip()
    branch = str(draft.get("branch") or "Gennevilliers")
    client_name = _client_name(branch, client)
    ttc = _ttc_cents(int(draft.get("total") or 0))
    issuer = "Sage" if branch == "Gennevilliers" else "EBP"
    s.setdefault("outbox", {})[f"invoice:{number}"] = (
        f"{issuer} (simulation) · Facture {number} envoyée par e-mail à "
        f"{client_name} ({client}) — {money(ttc)} TTC. PDF joint."
    )
    draft["status"] = "sent"


def _sent_steps(s: dict[str, Any], number: str) -> set[int]:
    state = _state(s)
    steps: set[int] = set()
    for step in state["reminded"].get(number, []):
        try:
            steps.add(int(step))
        except (TypeError, ValueError):
            continue
    outbox = s.get("outbox", {})
    for step in (1, 2, 3, 4):
        if f"reminder:{number}:{step}" in outbox:
            steps.add(step)
    return steps


def _payment_date(s: dict[str, Any], fact: dict[str, Any]) -> date | None:
    override = _state(s)["payments"].get(fact["number"])
    if override:
        try:
            return _parse_day(override)
        except ValueError:
            return fact["paid_raw"]
    return fact["paid_raw"]


def _customer(s: dict[str, Any], fact: dict[str, Any]) -> str:
    override = str(_state(s)["clients"].get(fact["number"]) or "").strip()
    return override or fact["client"]


def _is_disputed(s: dict[str, Any], number: str, paid: bool) -> bool:
    if paid:
        return False
    override = _state(s)["disputes"].get(number)
    if isinstance(override, dict):
        if override.get("resolved"):
            return False
        if override.get("paused"):
            return True
    complaints, _, _ = _signals()
    return number in complaints


def _reminder_step(s: dict[str, Any], fact: dict[str, Any], sent: set[int]) -> tuple[int | None, int | None]:
    raw = fact["rel_raw"]
    if raw is None and fact["number"] not in _state(s)["confirmed_zero"]:
        return None, None
    effective = (raw or 0) + len(sent)
    if effective >= 4:
        return None, effective
    return effective + 1, effective


def _reminder_info(s: dict[str, Any], fact: dict[str, Any], today: date) -> dict[str, Any]:
    paid_date = _payment_date(s, fact)
    paid = paid_date is not None and paid_date <= today
    days_overdue = max(0, (today - fact["due"]).days)
    overdue = not paid and fact["due"] < today
    disputed = _is_disputed(s, fact["number"], paid)
    customer = _customer(s, fact)
    missing_client = not customer
    brand = _chains().get(customer, "")
    sent = _sent_steps(s, fact["number"])
    step, effective = _reminder_step(s, fact, sent)
    threshold = REMINDER_DAYS.get(step) if step else None
    next_due = fact["due"] + timedelta(days=threshold) if threshold else None
    due_step: int | None = None
    # A replay tick must not advance several overdue steps on the same day.
    last_sent = _state(s)["last_sent"].get(fact["number"])
    if next_due and last_sent:
        next_due = max(next_due, last_sent + timedelta(days=1))
    if overdue and next_due and today >= next_due and not disputed and not missing_client:
        due_step = step
    if paid:
        status = "paid"
    elif disputed:
        status = "disputed"
    elif effective is None:
        status = "unknown"
    elif not overdue:
        status = "not_due"
    elif effective >= 4:
        status = "past_formal"
    elif due_step == 1:
        status = "first_due"
    elif due_step == 2:
        status = "second_due"
    elif due_step == 3:
        status = "last_due"
    elif due_step == 4:
        status = "formal_due"
    else:
        status = "scheduled"
    return {
        "paid": paid,
        "paid_date": paid_date,
        "days_overdue": days_overdue,
        "overdue": overdue,
        "disputed": disputed,
        "missing_client": missing_client,
        "customer": customer,
        "brand": brand,
        "effective_count": effective,
        "next_step": step,
        "next_due": next_due,
        "due_step": due_step,
        "status": status,
        "sent_steps": sorted(sent),
    }


def _invoice_view(s: dict[str, Any], fact: dict[str, Any], today: date) -> dict[str, Any]:
    info = _reminder_info(s, fact, today)
    threshold = REMINDER_DAYS.get(info["next_step"]) if info["next_step"] else None
    days_to_next = (info["next_due"] - today).days if info["next_due"] else None
    step_labels = {1: "1re relance", 2: "2e relance", 3: "Dernière relance", 4: "Mise en demeure"}
    if info["paid"]:
        action_label = "Payée"
    elif info["status"] == "disputed":
        action_label = "Litige — relances en pause"
    elif info["status"] == "unknown":
        action_label = "Historique de relance à vérifier"
    elif info["status"] == "past_formal":
        action_label = "Au-delà de la mise en demeure"
    elif info["due_step"]:
        action_label = step_labels.get(info["due_step"], "Relance à envoyer")
    elif info["next_step"]:
        action_label = f"{step_labels.get(info['next_step'], 'Relance')} dans {max(0, days_to_next or 0)} j"
    else:
        action_label = "—"
    chain = bool(info["brand"])
    can_approve_reminder = bool(
        info["due_step"] in (1, 2, 3)
        and not info["paid"]
        and not info["disputed"]
        and not info["missing_client"]
    )
    can_approve_notice = bool(
        info["due_step"] == 4
        and not info["paid"]
        and not info["disputed"]
        and not info["missing_client"]
    )
    reminders_any = (fact["rel_raw"] or 0) > 0 or bool(info["sent_steps"])
    dispute_override = _state(s)["disputes"].get(fact["number"], {})
    return {
        "number": fact["number"],
        "branch": fact["branch"],
        "city": fact["city"],
        "client": info["customer"],
        "client_original": fact["client"],
        "client_name": fact["client_name"] if info["customer"] == fact["client"] else _client_name(fact["branch"], info["customer"]),
        "nature": fact["nature"],
        "job_ref": fact["job_ref"],
        "invoice_date": fact["invoice_date"],
        "invoice_date_text": fact["invoice_date"].strftime("%d/%m/%Y"),
        "due": fact["due"],
        "due_text": fact["due"].strftime("%d/%m/%Y"),
        "ttc_cents": fact["ttc"],
        "ttc_text": money(fact["ttc"]),
        "ht_cents": fact["ht"],
        "ht_text": money(fact["ht"]),
        "days_overdue": info["days_overdue"],
        "overdue": info["overdue"],
        "over_180": bool(info["overdue"] and info["days_overdue"] > 180),
        "paid": info["paid"],
        "paid_date": info["paid_date"],
        "paid_date_text": info["paid_date"].strftime("%d/%m/%Y") if info["paid_date"] else "",
        "disputed": info["disputed"],
        "dispute_note": (dispute_override.get("note") if isinstance(dispute_override, dict) else "") or (
            "Réclamation client" if info["disputed"] else ""
        ),
        "paused": bool(info["disputed"]),
        "missing_client": info["missing_client"],
        "chain": chain,
        "chain_name": info["brand"],
        "reminded_anyway": bool(info["disputed"] and reminders_any),
        "relances_raw": fact["rel_raw"],
        "relances_unknown": info["effective_count"] is None,
        "relances_text": (
            "Inconnu" if info["effective_count"] is None
            else "0 confirmé (simulation)" if fact["rel_raw"] is None
            else str(fact["rel_raw"])
        ),
        "sent_steps": info["sent_steps"],
        "next_step": info["next_step"],
        "next_due": info["next_due"],
        "next_due_text": info["next_due"].strftime("%d/%m/%Y") if info["next_due"] else "",
        "days_to_next": days_to_next,
        "due_step": info["due_step"],
        "status": info["status"],
        "action_label": action_label,
        "can_send_reminder": can_approve_reminder,
        "can_approve_notice": can_approve_notice,
        "needs_chain_approval": bool(chain and can_approve_reminder),
        "reminder_key": f"reminder:{fact['number']}:{info['due_step']}" if info["due_step"] else "",
        "url": f"/finance?focus={fact['number']}",
        "threshold": threshold,
    }


def _open_invoice_views(s: dict[str, Any], today: date) -> list[dict[str, Any]]:
    views: list[dict[str, Any]] = []
    for fact in _invoice_facts():
        if fact["invoice_date"] > today:
            continue
        paid_date = _payment_date(s, fact)
        if paid_date is not None and paid_date <= today:
            continue
        views.append(_invoice_view(s, fact, today))
    return views


def _send_if_due(s: dict[str, Any], fact: dict[str, Any], today: date) -> None:
    if fact["invoice_date"] > today:
        return
    paid_date = _payment_date(s, fact)
    if paid_date is not None and paid_date <= today:
        return
    info = _reminder_info(s, fact, today)
    step = info["due_step"]
    if not info["brand"] and step in (1, 2, 3):
        _send_reminder(s, fact, info, step)


def _run_auto_reminders(s: dict[str, Any]) -> None:
    today = _now(s).date()
    for fact in _invoice_facts():
        _send_if_due(s, fact, today)


def _send_reminder(s: dict[str, Any], fact: dict[str, Any], info: dict[str, Any], step: int) -> None:
    number = fact["number"]
    state = _state(s)
    steps = sorted(set(_sent_steps(s, number)) | {step})
    state["reminded"][number] = steps
    state["last_sent"][number] = _now(s).date()
    outbox = s.setdefault("outbox", {})
    customer = info["customer"] or fact["client"] or "client non identifié"
    brand = f" ({info['brand']})" if info["brand"] else ""
    if step == 4:
        label = "Mise en demeure approuvée et envoyée (simulation)"
    elif step == 1:
        label = "Première relance envoyée (simulation)"
    elif step == 2:
        label = "Deuxième relance envoyée (simulation)"
    else:
        label = "Dernière relance avant mise en demeure envoyée (simulation)"
    outbox[f"reminder:{number}:{step}"] = (
        f"{label} : facture {number}, {money(fact['ttc'])} TTC, échéance {fact['due']:%d/%m/%Y}, "
        f"client {customer}{brand}."
    )


def _draft_date(value: object, fallback: date) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value:
        try:
            return parse_day(str(value))
        except ValueError:
            return fallback
    return fallback


def _stored_lines(raw: object) -> dict[str, int]:
    lines: dict[str, int] = {}
    if isinstance(raw, dict):
        for label, amount in raw.items():
            if not isinstance(label, str) or not label.strip():
                continue
            try:
                lines[label] = int(str(amount))
            except ValueError:
                continue
    return lines


def _price_lines(draft: dict[str, Any], total: int, stored: dict[str, int]) -> list[dict[str, Any]]:
    """Reconcile the signed prices with the current HT amount without repricing."""
    original = draft.get("original_price")
    lines = original["lines"].copy() if original else stored.copy()
    base = original["total"] if original else total

    details = draft.get("price_details")
    included = draft.get("included")
    if isinstance(included, list):
        for label in included:
            if isinstance(label, str) and label.strip():
                lines.setdefault(label, 0)

    rows: list[dict[str, Any]] = []

    def add(label: str, cents: int, detail: str = "") -> None:
        rows.append({"label": label, "cents": cents, "text": money(cents), "detail": detail})

    for label, cents in lines.items():
        detail = details.get(label) if isinstance(details, dict) else None
        add(label, cents, detail if isinstance(detail, str) else "")
    if gap := base - sum(lines.values()):
        add("Montant non détaillé", gap)
    if original:
        add("Ajustement manuel", total - base, draft.get("correction_reason", ""))
    return rows


def customer_price(draft: dict[str, Any]) -> dict[str, Any]:
    """Expose only the saved invoice amounts and public line details."""
    total = int(draft.get("total") or 0)
    ttc = _ttc_cents(total)
    rows = []
    for row in _price_lines(draft, total, _stored_lines(draft.get("lines"))):
        label, detail = row["label"], row["detail"]
        # Older corrections embedded the internal reason in the label.
        if label.lstrip().casefold().startswith(("montant corrigé", "ajustement")):
            label, detail = "Ajustement", ""
        rows.append({"label": label, "cents": row["cents"], "text": row["text"], "detail": detail})
    return {
        "price_lines": rows,
        "total": total,
        "vat_cents": ttc - total,
        "ttc_cents": ttc,
        "total_text": money(total),
        "vat_text": money(ttc - total),
        "ttc_text": money(ttc),
    }


def _draft_view(s: dict[str, Any], draft: dict[str, Any], today: date) -> dict[str, Any]:
    state = _state(s)
    draft_id = str(draft.get("id") or "")
    service_date = _draft_date(draft.get("date"), today)
    total = int(draft.get("total") or 0)
    ttc = _ttc_cents(total)
    lines = _stored_lines(draft.get("lines"))
    lines_view = [{"label": label, "cents": cents, "text": money(cents)} for label, cents in lines.items()]
    target = service_date + timedelta(days=7)
    month_end = _month_end(service_date)
    cutoff = service_date + timedelta(days=42)
    escalation = min(service_date + timedelta(days=21), month_end)
    status = str(draft.get("status") or "review")
    reason = str(draft.get("reason") or "")
    source = str(state["sources"].get(draft_id) or ("Brouillon importé" if not draft_id else "Brouillon"))
    days_left = (cutoff - today).days
    return {
        "id": draft_id,
        "branch": str(draft.get("branch") or "Gennevilliers"),
        "city": "Paris" if draft.get("branch") == "Gennevilliers" else "Lyon",
        "client": str(draft.get("client") or ""),
        "client_name": _client_name(str(draft.get("branch") or "Gennevilliers"), str(draft.get("client") or "")),
        "lines": lines,
        "lines_view": lines_view,
        "price_lines": _price_lines(draft, total, lines),
        "total": total,
        "total_text": money(total),
        "amount_input": f"{total / 100:.2f}",
        "vat_cents": ttc - total,
        "vat_text": money(ttc - total),
        "ttc_cents": ttc,
        "ttc_text": money(ttc),
        "date": service_date,
        "date_text": service_date.strftime("%d/%m/%Y"),
        "reason": reason,
        "status": status,
        "status_label": STATUS_LABELS.get(status, status),
        "number": str(draft.get("number") or ""),
        "source": source,
        "deadline_target": target,
        "deadline_target_text": target.strftime("%d/%m/%Y"),
        "deadline_month_end": month_end,
        "deadline_month_end_text": month_end.strftime("%d/%m/%Y"),
        "deadline_cutoff": cutoff,
        "deadline_cutoff_text": cutoff.strftime("%d/%m/%Y"),
        "deadline_escalation": escalation,
        "deadline_escalation_text": escalation.strftime("%d/%m/%Y"),
        "days_to_cutoff": days_left,
        "cutoff_passed": days_left <= 0,
        "cutoff_warn": 0 < days_left <= 7,
        "block": _billing_block(s, draft) if status in {"ready", "review"} else "",
        "target_passed": today > target,
        "sent_back": bool(state["sent_back"].get(draft_id)),
        "possible_claim": bool(state["possible_claims"].get(draft_id)),
    }


def _draft_list(s: dict[str, Any], today: date, vue: str, agence: str) -> list[dict[str, Any]]:
    views = [_draft_view(s, draft, today) for draft in s.get("drafts", {}).values() if isinstance(draft, dict)]
    views.sort(key=lambda item: (STATUS_ORDER.get(item["status"], 9), item["date"], item["id"]))
    if vue in STATUS_LABELS:
        views = [item for item in views if item["status"] == vue]
    if agence in {"Gennevilliers", "Vénissieux"}:
        views = [item for item in views if item["branch"] == agence]
    elif agence in {"Paris", "Lyon"}:
        wanted = "Gennevilliers" if agence == "Paris" else "Vénissieux"
        views = [item for item in views if item["branch"] == wanted]
    return views


def _bucket(views: list[dict[str, Any]]) -> dict[str, int]:
    return {"count": len(views), "cents": sum(int(item["ttc_cents"]) for item in views)}


def _aging(open_views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for label, predicate in AGING.values():
        matching = [item for item in open_views if predicate(int(item["days_overdue"]))]
        result.append(
            {
                "label": label,
                **_bucket(matching),
                "Gennevilliers": _bucket([item for item in matching if item["branch"] == "Gennevilliers"]),
                "Vénissieux": _bucket([item for item in matching if item["branch"] == "Vénissieux"]),
            }
        )
    return result


def _raw_schedule_counts(overdue_views: list[dict[str, Any]]) -> dict[str, Any]:
    first: list[dict[str, Any]] = []
    second_last: list[dict[str, Any]] = []
    formal: list[dict[str, Any]] = []
    past_formal: list[dict[str, Any]] = []
    not_yet: list[dict[str, Any]] = []
    confirmed: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []
    for item in overdue_views:
        raw = item["relances_raw"] or 0
        days = int(item["days_overdue"])
        if raw >= 4:
            past_formal.append(item)
            continue
        step = raw + 1
        threshold = REMINDER_DAYS[step]
        if days < threshold:
            not_yet.append(item)
        elif step == 1:
            first.append(item)
            if item["relances_raw"] == 0:
                confirmed.append(item)
            else:
                unknown.append(item)
        elif step in (2, 3):
            second_last.append(item)
        else:
            formal.append(item)
    return {
        "first_due": _bucket(first),
        "first_confirmed": _bucket(confirmed),
        "first_unknown": _bucket(unknown),
        "second_last_due": _bucket(second_last),
        "formal_due": _bucket(formal),
        "past_formal": _bucket(past_formal),
        "not_yet_due": _bucket(not_yet),
    }


def _matches_invoice_state(s: dict[str, Any], fact: dict[str, Any], today: date, state: str) -> bool:
    payment = _payment_date(s, fact)
    if payment is not None and payment <= today:
        return state == "paid"
    days = (today - fact["due"]).days
    if state in AGING:
        return AGING[state][1](days)
    return state == "open" or (state == "overdue" and days > 0)


def _invoice_search(s: dict[str, Any], args: dict[str, Any], today: date, query: str) -> dict[str, Any]:
    site = args.get("site") if args.get("site") in ("Paris", "Lyon") else ""
    state = args.get("etat") if args.get("etat") in INVOICE_STATES else ""
    selected = str(args.get("focus") or "").strip() if "q" in args else ""
    result: dict[str, Any] = {
        "active": bool(query or site or state or selected),
        "selected": selected,
        "site": site,
        "state": state,
        "states": INVOICE_STATES,
        "size": INVOICE_PAGE_SIZE,
        "focus": None,
        "rows": [],
        "count": 0,
        "start": 0,
    }
    if not result["active"]:
        return result

    # Keep the detail visible even if a payment removes it from the search.
    if selected:
        fact = next((row for row in _invoice_facts() if row["number"] == selected), None)
        if fact and fact["invoice_date"] <= today:
            result["focus"] = _invoice_view(s, fact, today)
        return result

    needle = query.casefold()
    matches = []
    clients = _state(s)["clients"]
    for fact in _invoice_facts():
        if fact["invoice_date"] > today or (site and fact["city"] != site):
            continue
        if state and not _matches_invoice_state(s, fact, today, state):
            continue
        number = fact["number"]
        if needle == number.casefold():
            result["focus"] = _invoice_view(s, fact, today)
            return result
        client = clients.get(number) or fact["client"]
        name = fact["client_name"] if client == fact["client"] else _client_name(fact["branch"], client)
        if not needle or any(needle in field.casefold() for field in (number, client, name, fact["job_ref"])):
            matches.append(fact)

    matches.sort(key=lambda item: (item["invoice_date"], item["number"]), reverse=True)
    try:
        start = int(args.get("debut", 0))
    except (TypeError, ValueError):
        start = 0
    if not 0 <= start < len(matches) or start % INVOICE_PAGE_SIZE:
        start = 0
    result["count"] = len(matches)
    result["start"] = start
    result["rows"] = [_invoice_view(s, fact, today) for fact in matches[start:start + INVOICE_PAGE_SIZE]]
    return result


def tick(s: dict[str, Any]) -> None:
    """Idempotently generate drafts from signed jobs and run automatic reminders."""
    _defaults(s)
    _ensure_drafts(s)
    _run_auto_reminders(s)


def context(s: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
    _defaults(s)
    _ensure_drafts(s)
    today = _now(s).date()
    vue = str(args.get("vue") or args.get("view") or "all").strip().lower()
    agence = str(args.get("agence") or args.get("branch") or "").strip()
    reference = args.get("focus") or args.get("facture") or args.get("invoice")
    query = str(args.get("q", reference) or "").strip()

    open_views = _open_invoice_views(s, today)
    overdue = [item for item in open_views if item["overdue"]]
    not_due = [item for item in open_views if not item["overdue"]]
    over_180 = [item for item in overdue if item["over_180"]]
    by_branch = {
        branch: _bucket([item for item in open_views if item["branch"] == branch])
        for branch in ("Gennevilliers", "Vénissieux")
    }
    overdue_by_branch = {
        branch: _bucket([item for item in overdue if item["branch"] == branch])
        for branch in ("Gennevilliers", "Vénissieux")
    }
    raw_schedule = _raw_schedule_counts(overdue)
    disputed = [item for item in open_views if item["disputed"]]
    missing_client = [item for item in overdue if item["missing_client"]]
    chains_overdue = [item for item in overdue if item["chain"]]
    chain_brands = sorted({item["chain_name"] for item in chains_overdue if item["chain_name"]})
    first_pending = [
        item
        for item in overdue
        if item["due_step"] == 1 and not item["disputed"] and not item["missing_client"]
    ]
    second_last_pending = [
        item
        for item in overdue
        if item["due_step"] in (2, 3) and not item["disputed"] and not item["missing_client"]
    ]
    formal_pending = [
        item
        for item in overdue
        if item["due_step"] == 4 and not item["disputed"] and not item["missing_client"]
    ]
    chain_due = [
        item
        for item in overdue
        if item["needs_chain_approval"] and not item["disputed"] and not item["missing_client"]
    ]
    ao = _bucket(open_views)
    cfo_gap = CFO_RECEIVABLES_CENTS - ao["cents"]

    all_drafts = _draft_list(s, today, "all", "")
    drafts = _draft_list(s, today, vue, agence)
    draft_counts = {status: sum(1 for item in all_drafts if item["status"] == status) for status in STATUS_LABELS}
    issued_pending = [item for item in all_drafts if item["status"] == "issued"]
    ready_drafts = [item for item in all_drafts if item["status"] == "ready"]
    review_drafts = [item for item in all_drafts if item["status"] == "review"]
    focus_draft = next((item for item in all_drafts if item["id"] == query), None)
    search = _invoice_search(s, {}, today, "") if focus_draft else _invoice_search(s, args, today, query)

    outbox = s.get("outbox", {})
    recent_outbox = [
        {"key": key, "text": value}
        for key, value in outbox.items()
        if str(key).startswith(("invoice:", "reminder:"))
    ][-6:]

    reminders = {
        **raw_schedule,
        "first_pending": _bucket(first_pending),
        "second_last_pending": _bucket(second_last_pending),
        "formal_pending": _bucket(formal_pending),
        "chain_pending": _bucket(chain_due),
        "disputed": {**_bucket(disputed), "reminded_anyway": sum(1 for item in disputed if item["reminded_anyway"])},
        "missing_client": _bucket(missing_client),
        "chains_overdue": {**_bucket(chains_overdue), "brands": len(chain_brands), "brand_names": chain_brands},
        "sent_count": sum(1 for item in open_views if item["sent_steps"]),
    }
    receivables = {
        "open": ao,
        "not_due": _bucket(not_due),
        "overdue": _bucket(overdue),
        "over_180": _bucket(over_180),
        "by_branch": by_branch,
        "overdue_by_branch": overdue_by_branch,
        "aging": _aging(open_views),
    }
    cfo = {
        "balance_sheet_cents": CFO_RECEIVABLES_CENTS,
        "balance_sheet_text": money(CFO_RECEIVABLES_CENTS),
        "export_open_cents": ao["cents"],
        "export_open_text": money(ao["cents"]),
        "gap_cents": cfo_gap,
        "gap_text": money(cfo_gap),
        "explanation": (
            "Le bilan au 30/11 affiche 3,47 M€ de créances clients. Les exports Sage/EBP "
            f"reconstituent {money(ao['cents'])} ouverts au {today:%d/%m/%Y}. "
            f"L'écart de {money(cfo_gap)} reste à rapprocher (avoirs, écritures manuelles, "
            "factures Lyon non ressaisies ou autres créances) avant de retenir un chiffre définitif."
        ),
    }
    return {
        "now": _now(s),
        "today": today,
        "today_text": today.strftime("%d/%m/%Y"),
        "vue": vue,
        "agence": agence,
        "q": query,
        "money": money,
        "drafts": drafts,
        "drafts_all": all_drafts,
        "draft_counts": draft_counts,
        "ready_drafts": ready_drafts,
        "review_drafts": review_drafts,
        "issued_pending": issued_pending,
        "focus_draft": focus_draft,
        "counts": {
            "all": len(all_drafts),
            "ready": draft_counts["ready"],
            "review": draft_counts["review"],
            "issued": draft_counts["issued"],
            "sent": draft_counts["sent"],
            "issued_pending": len(issued_pending),
        },
        "receivables": receivables,
        "reminders": reminders,
        "cfo": cfo,
        "first_due_invoices": first_pending,
        "second_last_invoices": second_last_pending,
        "formal_due_invoices": formal_pending,
        "chain_due_invoices": chain_due,
        "disputed_invoices": disputed,
        "missing_client_invoices": missing_client,
        "overdue_invoices": overdue,
        "open_invoices": open_views,
        "focus_invoice": search["focus"],
        "search": search,
        "recent_outbox": recent_outbox,
        "outbox_count": len(outbox),
    }


def _find_draft(s: dict[str, Any], draft_id: str) -> dict[str, Any]:
    draft = s.get("drafts", {}).get(draft_id)
    if draft is None:
        raise ValueError("Brouillon introuvable.")
    return draft


def _validate_reason(reason: str, message: str = "Motif requis.") -> str:
    cleaned = reason.strip()
    if not cleaned:
        raise ValueError(message)
    return cleaned


def _resolve_invoice_number(s: dict[str, Any], f: dict[str, Any]) -> str:
    number = str(f.get("invoice") or f.get("number") or f.get("invoice_id") or f.get("facture") or "").strip()
    if not number:
        raise ValueError("Facture requise.")
    if number not in _book():
        raise ValueError("Facture introuvable.")
    return number


def handle(s: dict[str, Any], f: dict[str, Any]) -> None:
    _defaults(s)
    _ensure_drafts(s)
    action = str(f.get("action") or "").strip()
    today = _now(s).date()
    state = _state(s)
    outbox = s.setdefault("outbox", {})

    approve_batch = action in {"approve_all", "approve_batch", "batch_approve"}
    if approve_batch or action in {"send_all", "send_issued", "send_batch"}:
        branch = str(f.get("branch") or f.get("agence") or "").strip()
        branch = {"Paris": "Gennevilliers", "Lyon": "Vénissieux"}.get(branch, branch)
        if branch not in TRAVEL:
            raise ValueError("Choisissez une agence avant de traiter le lot.")
        for draft in s["drafts"].values():
            if draft.get("branch") != branch:
                continue
            if approve_batch and draft.get("status") == "ready":
                if block := _billing_block(s, draft):
                    draft.update(status="review", reason=block)
                else:
                    _issue_draft(s, draft)
            elif not approve_batch and draft.get("status") == "issued":
                _send_draft(s, draft)
        return

    if action in {"approve_draft", "approve", "issue", "issue_draft"}:
        draft_id = str(f.get("draft_id") or f.get("id") or "").strip()
        draft = _find_draft(s, draft_id)
        _issue_draft(s, draft)
        return

    if action in {"send_invoice", "send", "send_draft"}:
        draft_id = str(f.get("draft_id") or f.get("id") or "").strip()
        draft = _find_draft(s, draft_id)
        _send_draft(s, draft)
        return

    if action in {"correct_draft", "correct"}:
        draft_id = str(f.get("draft_id") or f.get("id") or "").strip()
        draft = _find_draft(s, draft_id)
        if draft.get("status") in {"issued", "sent"}:
            raise ValueError("Brouillon déjà émis.")
        if block := _billing_block(s, draft):
            raise ValueError(block)
        reason = _validate_reason(str(f.get("reason") or ""), "Motif de correction requis.")
        raw_amount = f.get("montant_ht", f.get("total", f.get("amount_ht", f.get("total_ht", ""))))
        if raw_amount is not None and str(raw_amount).strip() != "":
            try:
                cents = _cents(raw_amount)
            except ValueError as exc:
                raise ValueError("Montant invalide.") from exc
            if cents < 0:
                raise ValueError("Montant invalide.")
            if "original_price" not in draft:
                draft["original_price"] = {
                    "lines": _stored_lines(draft.get("lines")),
                    "total": int(draft.get("total") or 0),
                }
            draft["correction_reason"] = reason
            draft["total"] = cents
            draft["lines"] = {"Montant corrigé": cents}
        draft["reason"] = reason
        draft["status"] = "review"
        return

    if action in {"send_back_draft", "send_back", "return_draft"}:
        draft_id = str(f.get("draft_id") or f.get("id") or "").strip()
        draft = _find_draft(s, draft_id)
        if draft.get("status") in {"issued", "sent"}:
            raise ValueError("Brouillon déjà émis.")
        reason = str(f.get("reason") or "").strip() or "à compléter par le bureau"
        draft["status"] = "review"
        draft["reason"] = f"Renvoyé au bureau : {reason}"
        state["sent_back"][draft_id] = True
        return

    if action in {"run_reminders", "reminders_run", "schedule", "tick"}:
        _run_auto_reminders(s)
        return

    if action == "confirm_no_reminders":
        number = _resolve_invoice_number(s, f)
        fact = next((item for item in _invoice_facts() if item["number"] == number), None)
        if fact is None or fact["rel_raw"] is not None:
            raise ValueError("Historique de relances déjà renseigné.")
        if number not in state["confirmed_zero"]:
            state["confirmed_zero"][number] = today
            _send_if_due(s, fact, today)
        return

    if action in {"approve_reminder", "send_reminder", "send_due_reminder"}:
        number = _resolve_invoice_number(s, f)
        fact = next((item for item in _invoice_facts() if item["number"] == number), None)
        if fact is None:
            raise ValueError("Facture introuvable.")
        info = _reminder_info(s, fact, today)
        if info["paid"]:
            raise ValueError("Facture déjà payée.")
        if info["disputed"]:
            raise ValueError("Relances en pause pour litige.")
        if info["missing_client"]:
            raise ValueError("Client à identifier avant relance.")
        step = info["due_step"]
        if step not in (1, 2, 3):
            raise ValueError("Aucune relance n'est due pour cette facture.")
        _send_reminder(s, fact, info, step)
        return

    if action in {"approve_chain_reminders", "send_chain_reminders"}:
        for fact in _invoice_facts():
            if fact["invoice_date"] > today or _customer(s, fact) not in _chains():
                continue
            info = _reminder_info(s, fact, today)
            step = info["due_step"]
            if step in (1, 2, 3) and not info["disputed"] and not info["missing_client"]:
                _send_reminder(s, fact, info, step)
        return

    if action in {"approve_notice", "send_notice", "approve_formal_notice"}:
        number = _resolve_invoice_number(s, f)
        fact = next((item for item in _invoice_facts() if item["number"] == number), None)
        if fact is None:
            raise ValueError("Facture introuvable.")
        info = _reminder_info(s, fact, today)
        if info["paid"]:
            raise ValueError("Facture déjà payée.")
        if info["disputed"]:
            raise ValueError("Relances en pause pour litige.")
        if info["missing_client"]:
            raise ValueError("Client à identifier avant mise en demeure.")
        if info["due_step"] != 4:
            if f"reminder:{number}:4" in outbox:
                return
            raise ValueError("Aucune mise en demeure n'est due pour cette facture.")
        if f"reminder:{number}:4" not in outbox:
            _send_reminder(s, fact, info, 4)
            state["notices"][number] = today.isoformat()
        return

    if action in {"record_payment", "payment", "replay_payment"}:
        number = _resolve_invoice_number(s, f)
        raw_date = f.get("date") or f.get("payment_date") or f.get("paid") or today.isoformat()
        paid_day = _parse_day(raw_date, "Date de paiement invalide.")
        fact = next(item for item in _invoice_facts() if item["number"] == number)
        if paid_day < fact["invoice_date"]:
            raise ValueError("Le règlement précède la date de facture.")
        if (previous := _payment_date(s, fact)) and previous <= paid_day:
            return
        state["payments"][number] = paid_day.isoformat()
        return

    if action in {"resolve_dispute", "resolve", "resume_after_dispute"}:
        number = _resolve_invoice_number(s, f)
        state["disputes"][number] = {
            "resolved": True,
            "paused": False,
            "note": str(f.get("reason") or f.get("note") or "").strip() or "Litige résolu",
        }
        fact = next((item for item in _invoice_facts() if item["number"] == number), None)
        if fact is not None:
            _send_if_due(s, fact, today)
        return

    if action in {"pause_reminders", "pause", "dispute_invoice"}:
        number = _resolve_invoice_number(s, f)
        note = str(f.get("reason") or f.get("note") or "").strip() or "Relances mises en pause"
        state["disputes"][number] = {"paused": True, "resolved": False, "note": note}
        return

    if action in {"resume_reminders", "resume"}:
        number = _resolve_invoice_number(s, f)
        current = state["disputes"].get(number)
        if isinstance(current, dict) and current.get("paused"):
            state["disputes"][number] = {"paused": False, "resolved": bool(current.get("resolved")), "note": current.get("note", "")}
        fact = next((item for item in _invoice_facts() if item["number"] == number), None)
        if fact is not None:
            _send_if_due(s, fact, today)
        return

    if action in {"assign_client", "identify_client"}:
        number = _resolve_invoice_number(s, f)
        client = str(f.get("client") or f.get("client_ref") or "").strip()
        if not client:
            raise ValueError("Identifiant client requis.")
        fact = next((item for item in _invoice_facts() if item["number"] == number), None)
        if fact is None or _customer(s, fact):
            raise ValueError("Facture introuvable ou client déjà identifié.")
        crm = _clients_idf() if fact["city"] == "Paris" else _clients_lyon()
        if client not in crm:
            raise ValueError("Identifiant client introuvable dans cette agence.")
        state["clients"][number] = client
        _send_if_due(s, fact, today)
        return

    raise ValueError("Action inconnue.")
