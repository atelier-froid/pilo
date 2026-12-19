"""Customer booking flow for Pilo."""

from __future__ import annotations

import re
import secrets
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from typing import Any

import operations
import tracking
from dispatch import candidates, trade
from evidence import parse_day, read_csv
from messages import Alert

State = dict[str, Any]
Row = dict[str, str]

SLOTS: tuple[str, ...] = ("08:00-10:00", "10:00-12:00", "13:30-15:30", "15:30-17:30")
BRANCH_TARIFFS: dict[str, dict[str, int]] = {
    "Gennevilliers": {"travel": 7900, "labor": 9200, "leak": 14500},
    "Vénissieux": {"travel": 6900, "labor": 8600, "leak": 13500},
}
PLAN_COVERAGE: dict[str, dict[str, Any]] = {
    "Essentiel": {
        "travel": True,
        "labor": False,
        "parts": False,
        "leak": True,
        "label": "Déplacement inclus, main-d'œuvre et pièces en sus",
    },
    "Confort": {
        "travel": True,
        "labor": True,
        "parts": False,
        "leak": True,
        "label": "Déplacement et main-d'œuvre inclus",
    },
    "Premium": {
        "travel": True,
        "labor": True,
        "parts": True,
        "leak": True,
        "label": "Déplacement, main-d'œuvre et pièces inclus",
    },
}
REASONS: tuple[tuple[str, str], ...] = (
    ("depannage", "Une machine est en panne"),
    ("preventive", "Entretien préventif"),
    ("etancheite", "Contrôle d'étanchéité"),
    ("devis", "Réaliser mon devis signé"),
)
REASON_ALIASES: dict[str, str] = {
    "depannage": "depannage",
    "panne": "depannage",
    "une machine est en panne": "depannage",
    "preventive": "preventive",
    "préventif": "preventive",
    "entretien preventif": "preventive",
    "entretien préventif": "preventive",
    "etancheite": "etancheite",
    "étanchéité": "etancheite",
    "controle etancheite": "etancheite",
    "contrôle d'étanchéité": "etancheite",
    "devis": "devis",
    "quote": "devis",
    "realiser mon devis signe": "devis",
    "réaliser mon devis signé": "devis",
}
SYMPTOM_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "Ne fait plus de glaçons",
        (
            "plus de glaçons",
            "plus de glacons",
            "ne fait plus de glace",
            "ne produit plus",
            "machine a glacon en panne",
            "machine à glaçon en panne",
        ),
    ),
    (
        "Fait de l'eau au lieu de glaçons",
        ("au lieu de glaçons", "au lieu de glacons", "fait de l'eau"),
    ),
    (
        "Glaçons creux ou petits",
        ("glaçons creux", "glacons creux", "petits sur la machine"),
    ),
    (
        "Ne s'allume plus, disjoncte",
        ("ne s'allume plus", "disjoncte", "ne demarre", "ne démarre"),
    ),
    ("Ne chauffe plus", ("ne chauffe plus", "chauffe plus", "reste froid")),
    ("Ne refroidit plus", ("ne refroidit plus",)),
    ("Fuite ou flaque au sol", ("fuite", "flaque", "fuit")),
    ("Bruit ou vibration", ("bruit", "vibre", "grince", "ferraille")),
    ("Porte ne ferme plus", ("porte", "joint")),
    ("Ne vidange plus", ("vidange", "reste au fond", "eau reste")),
    ("Glace sur le ventilateur", ("glace sur", "ventilo")),
)
BLOCKING_LABELS: set[str] = {
    "Ne fait plus de glaçons",
    "Ne refroidit plus",
    "Ne s'allume plus, disjoncte",
    "Ne chauffe plus",
}
BLOCKING_CODES: set[str] = {"ELEC-01", "FROID-01", "FROID-02", "GLACE-01", "CHAUD-01"}
DISRUPTIVE_CODES: tuple[str, ...] = (
    "FROID-03",
    "FROID-04",
    "FROID-05",
    "GLACE-02",
    "EAU-",
    "MECA-",
)
WEEKDAYS_FR: tuple[str, ...] = (
    "lundi",
    "mardi",
    "mercredi",
    "jeudi",
    "vendredi",
    "samedi",
    "dimanche",
)
MONTHS_FR: tuple[str, ...] = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)


def money(cents: int) -> str:
    """Format integer cents as a French euro amount."""
    amount = int(cents)
    sign = "-" if amount < 0 else ""
    euros, remainder = divmod(abs(amount), 100)
    return f"{sign}{euros},{remainder:02d} €"


filters = {"money": money}


@lru_cache(maxsize=1)
def _equipments() -> dict[str, Row]:
    return {row["equipement_id"]: row for row in read_csv("parc/parc_equipements")}


@lru_cache(maxsize=1)
def _equipment_by_client() -> dict[str, list[Row]]:
    result: dict[str, list[Row]] = defaultdict(list)
    for row in _equipments().values():
        result[row.get("client_ref", "")].append(row)
    return dict(result)


@lru_cache(maxsize=1)
def _contracts() -> dict[str, Row]:
    return {row["contrat_id"]: row for row in read_csv("contrats/contrats_maintenance")}


@lru_cache(maxsize=1)
def _contracts_by_client() -> dict[str, list[Row]]:
    result: dict[str, list[Row]] = defaultdict(list)
    for row in _contracts().values():
        result[row.get("client_ref", "")].append(row)
    return dict(result)


@lru_cache(maxsize=1)
def _quotes() -> dict[str, Row]:
    return {row["devis_id"]: row for row in read_csv("commerce/devis")}


@lru_cache(maxsize=1)
def _clients() -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in read_csv("crm/clients_idf_sellsy"):
        client_id = row["id_client"].strip()
        result[client_id] = {
            "id": client_id,
            "name": row.get("raison_sociale", "").strip(),
            "address": row.get("adresse", "").strip(),
            "postal": row.get("code_postal", "").strip(),
            "city": row.get("ville", "").strip(),
            "phone": row.get("telephone", "").strip(),
            "email": row.get("email", "").strip().lower(),
            "contact": row.get("contact_principal", "").strip(),
            "branch": "Gennevilliers",
        }
    for row in read_csv("crm/clients_lyon_ebp"):
        client_id = row["Code"].strip()
        result[client_id] = {
            "id": client_id,
            "name": row.get("Nom", "").strip(),
            "address": row.get("Adresse 1", "").strip(),
            "postal": row.get("CP", "").strip(),
            "city": row.get("Ville", "").strip(),
            "phone": row.get("Tél", "").strip(),
            "email": "",
            "contact": row.get("Représentant", "").strip(),
            "branch": "Vénissieux",
        }
    return result


def _norm_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value or "")
    if digits.startswith("33") and len(digits) >= 11:
        digits = "0" + digits[2:]
    return digits


@lru_cache(maxsize=1)
def _symptom_catalog() -> tuple[dict[str, tuple[str, ...]], tuple[str, ...]]:
    counts: dict[str, Counter[str]] = defaultdict(Counter)
    for row in read_csv("interventions/interventions_idf"):
        if row.get("type") != "depannage":
            continue
        label = _classify_symptom(row.get("symptome_client", ""))
        if not label:
            continue
        equipment = _equipments().get(row.get("equipement_id", ""))
        machine_type = equipment["type"] if equipment else ""
        counts[machine_type][label] += 1
        counts["*"][label] += 1
    fill_order = [
        "Fuite ou flaque au sol",
        "Bruit ou vibration",
        "Ne s'allume plus, disjoncte",
        "Ne refroidit plus",
        "Ne chauffe plus",
        "Glaçons creux ou petits",
        "Porte ne ferme plus",
        "Ne vidange plus",
        "Glace sur le ventilateur",
        "Fait de l'eau au lieu de glaçons",
        "Ne fait plus de glaçons",
    ]
    catalog: dict[str, tuple[str, ...]] = {}
    for machine_type, counter in counts.items():
        ordered = [label for label, _ in counter.most_common()]
        for label in fill_order:
            if len(ordered) >= 6:
                break
            if label not in ordered:
                ordered.append(label)
        catalog[machine_type] = tuple(ordered[:6])
    generic = tuple(catalog.get("*", tuple(fill_order[:6])))
    return catalog, generic


def _classify_symptom(text: str) -> str | None:
    lowered = (text or "").lower()
    for label, patterns in SYMPTOM_RULES:
        if any(pattern in lowered for pattern in patterns):
            return label
    return None


def _is_blocking(symptom: str) -> bool:
    raw = (symptom or "").strip()
    upper = raw.upper()
    if any(code in upper for code in BLOCKING_CODES):
        return True
    if any(code in upper for code in DISRUPTIVE_CODES):
        return False
    label = _classify_symptom(raw)
    if label in BLOCKING_LABELS:
        return True
    lowered = raw.lower()
    return any(
        phrase in lowered
        for phrase in (
            "ne refroidit plus",
            "plus de glaçons",
            "plus de glacons",
            "ne s'allume plus",
            "ne chauffe plus",
            "reste froid",
            "en panne",
        )
    )


def _fr_date(day: date) -> str:
    return (
        f"{WEEKDAYS_FR[day.weekday()]} {day.day} {MONTHS_FR[day.month - 1]} {day.year}"
    )


def _as_now(s: State) -> datetime:
    value = s.get("now")
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value).replace(tzinfo=None)
        except ValueError:
            pass
    return datetime(2026, 12, 1, 7, 30)


def _parse_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    lowered = str(value).strip().lower()
    if lowered in {"oui", "yes", "true", "1", "on", "y"}:
        return True
    if lowered in {"non", "no", "false", "0", "off", "n"}:
        return False
    return None


def _decimal_to_cents(raw: str) -> int:
    cleaned = raw.replace("\u00a0", " ").replace(" ", "").replace(",", ".")
    try:
        return int(
            (Decimal(cleaned) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)
        )
    except (InvalidOperation, ValueError):
        return 0


def _slot_bounds(day: date, slot: str) -> tuple[datetime, datetime]:
    start_raw, end_raw = slot.split("-")
    start_h, start_m = (int(part) for part in start_raw.split(":"))
    end_h, end_m = (int(part) for part in end_raw.split(":"))
    return (
        datetime.combine(day, time(start_h, start_m)),
        datetime.combine(day, time(end_h, end_m)),
    )


def _is_business_hours(moment: datetime) -> bool:
    return moment.weekday() < 5 and time(8, 0) <= moment.time() < time(17, 30)


def _next_business_open(moment: datetime) -> datetime:
    current = moment
    while True:
        if current.weekday() < 5 and current.time() < time(8, 0):
            return current.replace(hour=8, minute=0, second=0, microsecond=0)
        candidate = current.replace(hour=8, minute=0, second=0, microsecond=0)
        if current.time() >= time(8, 0):
            candidate += timedelta(days=1)
        while candidate.weekday() >= 5:
            candidate += timedelta(days=1)
        return candidate


def _add_business_hours(start: datetime, hours: float) -> datetime:
    remaining = float(hours)
    current = start
    while remaining > 1e-9:
        if current.weekday() >= 5 or current.time() >= time(17, 30):
            current = _next_business_open(current)
        elif current.time() < time(8, 0):
            current = current.replace(hour=8, minute=0, second=0, microsecond=0)
        closing = datetime.combine(current.date(), time(17, 30))
        available = (closing - current).total_seconds() / 3600.0
        if remaining <= available:
            return current + timedelta(hours=remaining)
        remaining -= available
        current = _next_business_open(closing)
    return current


def _deadline_for(
    now: datetime, priority: str, reason: str, formula: str | None
) -> datetime:
    if priority == "P1":
        target = datetime.combine(now.date(), time(23, 59, 59))
    elif priority == "P2":
        target = now + timedelta(hours=24)
    else:
        target = now + timedelta(days=7)
    if reason == "depannage" and formula:
        guarantee: datetime | None = None
        if formula == "Premium" and priority == "P1":
            guarantee = now + timedelta(hours=4)
        elif formula == "Confort":
            guarantee = _add_business_hours(now, 24)
        elif formula == "Essentiel":
            guarantee = _add_business_hours(now, 48)
        if guarantee and guarantee < target:
            target = guarantee
    return target


def _norm_contact(value: str) -> tuple[str, str]:
    raw = (value or "").strip()
    if "@" in raw:
        email = raw.lower()
        return "email", email if re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+", email
        ) else ""
    phone = _norm_phone(raw)
    return "phone", phone if 8 <= len(phone) <= 15 else ""


def _contract_valid(contract: Row, client_id: str, day: date) -> bool:
    if contract.get("client_ref") != client_id or contract.get("statut") == "résilié":
        return False
    try:
        start = (
            parse_day(contract["date_debut"]) if contract.get("date_debut") else None
        )
        end = parse_day(contract["date_fin"]) if contract.get("date_fin") else None
    except ValueError:
        return False
    return (start is None or start <= day) and (end is None or day <= end)


def _matching_sites(contact_norm: str, s: State) -> list[str]:
    """Only explicit staff grants establish customer access, including demo addresses."""
    rights = s.get("booking_rights")
    allowed = rights.get(contact_norm) if isinstance(rights, dict) else None
    if not isinstance(allowed, (list, tuple, set)):
        return []
    return sorted({site for site in allowed if site in _clients()})


def _equipment_contract(
    eq: Row, client_id: str, day: date
) -> tuple[Row | None, Row | None, str]:
    contract_id = eq.get("contrat_id", "").strip()
    if not contract_id:
        return None, None, ""
    contract = _contracts().get(contract_id)
    if not contract or contract.get("client_ref") != client_id:
        return (
            None,
            None,
            f"Contrat {contract_id} introuvable ou rattaché à un autre client",
        )
    if _contract_valid(contract, client_id, day):
        return contract, None, ""
    end_raw = contract.get("date_fin", "").strip()
    if end_raw:
        try:
            end = parse_day(end_raw)
            if day > end:
                return (
                    None,
                    contract,
                    f"Contrat {contract_id} ({contract.get('formule', '')}) expiré le {end.strftime('%d/%m/%Y')}",
                )
        except ValueError:
            pass
    return (
        None,
        contract,
        f"Contrat {contract_id} ({contract.get('formule', '')}) non valide le {day.strftime('%d/%m/%Y')}",
    )


def _site_contracts(client_id: str, day: date) -> list[Row]:
    return [
        contract
        for contract in _contracts_by_client().get(client_id, [])
        if _contract_valid(contract, client_id, day)
    ]


def _accepted_quotes(client_id: str, branch: str) -> list[Row]:
    accepted = {"accepte", "accepté", "signe", "signé"}
    rows: list[Row] = []
    for quote in _quotes().values():
        if quote.get("client_ref") != client_id:
            continue
        if quote.get("agence") and quote.get("agence") != branch:
            continue
        if quote.get("statut", "").strip().lower() not in accepted:
            continue
        if not quote.get("date_reponse", "").strip():
            continue
        rows.append(quote)
    return rows


def _site_view(client: dict[str, str]) -> dict[str, str]:
    address_parts = [client.get("address", "").strip()]
    city_line = " ".join(
        part
        for part in (client.get("postal", "").strip(), client.get("city", "").strip())
        if part
    )
    if city_line:
        address_parts.append(city_line)
    return {
        "id": client["id"],
        "name": client["name"],
        "address": ", ".join(part for part in address_parts if part),
        "branch": client["branch"],
    }


def _machine_label(row: Row) -> str:
    parts = [row.get("type", "").strip(), row.get("marque", "").strip()]
    return " ".join(part for part in parts if part)


def _machine_views(site_id: str, day: date) -> list[dict[str, Any]]:
    views: list[dict[str, Any]] = []
    for row in _equipment_by_client().get(site_id, []):
        contract, stale, warning = _equipment_contract(row, site_id, day)
        location = row.get("localisation", "").strip() or "Emplacement non précisé"
        coverage = contract.get("formule", "") if contract else "Hors contrat"
        details = " · ".join(
            part
            for part in (
                row.get("modele", "").strip(),
                row.get("numero_serie", "").strip(),
                location,
            )
            if part
        )
        views.append(
            {
                "id": row["equipement_id"],
                "label": _machine_label(row) or row["equipement_id"],
                "symptoms": _symptoms_for(row["type"]),
                "location": location,
                "details": details,
                "coverage": coverage,
                "contract_id": contract.get("contrat_id", "") if contract else "",
                "formule": contract.get("formule", "") if contract else "",
                "needs_review": stale is not None,
                "warning": warning,
                "badge": "ok" if contract else "warn",
            }
        )
    return views


def _symptoms_for(machine_type: str) -> list[str]:
    catalog, generic = _symptom_catalog()
    return list(catalog.get(machine_type, generic))


def _type_for_reason(reason: str) -> str:
    if reason in {"preventive", "devis"}:
        return reason
    if reason == "etancheite":
        return "controle_etancheite"
    return "depannage"


def _priority(reason: str, symptom: str, goods: bool | None) -> str:
    if reason != "depannage":
        return "P3"
    if _is_blocking(symptom):
        return "P1" if goods is True else "P2"
    return "P2"


def _next_plan_id(s: State) -> str:
    year = _as_now(s).year
    highest = 0
    for key in s.get("jobs", {}):
        match = re.search(r"PLAN-(?:\d{4})-(\d+)$", str(key))
        if match:
            highest = max(highest, int(match.group(1)))
    while True:
        highest += 1
        candidate = f"PLAN-{year}-{highest:04d}"
        if candidate not in s.get("jobs", {}):
            return candidate


def _next_request_ref(s: State) -> str:
    year = _as_now(s).year
    requests = s.setdefault("booking_requests", {})
    highest = 0
    for key in requests:
        match = re.search(r"DEM-(?:\d{4})-(\d+)$", str(key))
        if match:
            highest = max(highest, int(match.group(1)))
    while True:
        highest += 1
        candidate = f"DEM-{year}-{highest:04d}"
        if candidate not in requests:
            return candidate


def _raw_job(
    planif_id: str,
    day: date,
    slot: str,
    site: dict[str, str],
    equipment_id: str,
    reason: str,
    priority: str,
    technician: str,
    notes: str = "",
    machine_type: str = "",
) -> Row:
    family = _equipments().get(equipment_id, {}).get("type") or machine_type
    return {
        "competence": trade({"machine_type": family}),
        "machine_type": family,
        "planif_id": planif_id,
        "date_prevue": day.isoformat(),
        "creneau_prevu": slot,
        "agence": site["branch"],
        "client_ref": site["id"],
        "client_nom": site["name"],
        "equipement_id": equipment_id,
        "type": _type_for_reason(reason),
        "priorite": priority,
        "technicien": technician,
        "statut": "planifiee",
        "piece_attendue": "",
        "intervention_origine": "",
        "notes_dispatch": notes,
    }


def _find_slots(
    s: State,
    site: dict[str, str],
    reason: str,
    priority: str,
    formula: str | None,
    equipment_id: str,
) -> list[dict[str, Any]]:
    now = _as_now(s)
    booking = s.get("booking", {})
    deadline = _deadline_for(
        booking.get("requested_at", now), priority, reason, formula
    )
    last_day = deadline.date()
    day = now.date()
    slots: list[dict[str, Any]] = []
    while day <= last_day and (day - now.date()).days <= 14:
        if not (priority == "P1" and day != now.date()):
            for slot in SLOTS:
                start, end = _slot_bounds(day, slot)
                if start < now or end > deadline:
                    continue
                trial = _raw_job(
                    "CANDIDAT",
                    day,
                    slot,
                    site,
                    equipment_id,
                    reason,
                    priority,
                    "",
                    machine_type=booking.get("machine_type", ""),
                )
                eligible = candidates(s, trial) or []
                if not eligible:
                    continue
                first = eligible[0]
                tech = str(first.get("tech") or first.get("technicien") or "")
                slots.append(
                    {
                        "date": day.isoformat(),
                        "date_label": _fr_date(day),
                        "slot": slot,
                        "label": f"{_fr_date(day)} · {slot}",
                        "surcharge": not _is_business_hours(start),
                        "tech": tech,
                        "_minutes": first.get("minutes"),
                    }
                )
        day += timedelta(days=1)
    return slots


def _contract_price(contract: Row) -> dict[str, Any]:
    formule = contract.get("formule", "")
    coverage = PLAN_COVERAGE.get(
        formule,
        {
            "travel": False,
            "labor": False,
            "parts": False,
            "leak": False,
            "label": "Couverture du contrat",
        },
    )
    return {
        "kind": "contrat",
        "contrat_id": contract.get("contrat_id", ""),
        "formule": formule,
        "surcharge": False,
        "travel_included": bool(coverage["travel"]),
        "labor_included": bool(coverage["labor"]),
        "parts_included": bool(coverage["parts"]),
        "coverage_label": coverage["label"],
    }


def _price_for(
    site: dict[str, str],
    reason: str,
    equipment: Row | None,
    quote: Row | None,
    day: date,
    slot_start: datetime | None = None,
    offered_slots: list[dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    if reason == "devis" and quote:
        return {
            "kind": "devis",
            "quote_id": quote.get("devis_id", ""),
            "total": _decimal_to_cents(quote.get("montant_ht", "0")),
            "surcharge": False,
        }
    contract = None
    if equipment is not None:
        contract, _, _ = _equipment_contract(equipment, site["id"], day)
    if contract is not None:
        return _contract_price(contract)
    tariff = BRANCH_TARIFFS.get(site["branch"], BRANCH_TARIFFS["Gennevilliers"])
    if slot_start is not None:
        surcharge = not _is_business_hours(slot_start)
    elif offered_slots:
        surcharge = all(
            not _is_business_hours(
                _slot_bounds(parse_day(slot["date"]), slot["slot"])[0]
            )
            for slot in offered_slots
        )
    else:
        surcharge = not _is_business_hours(now or datetime.combine(day, time(9, 0)))
    effective_labor = tariff["labor"] * 3 // 2 if surcharge else tariff["labor"]
    if reason == "etancheite":
        return {
            "kind": "hors_contrat",
            "reason": "etancheite",
            "travel": tariff["travel"],
            "labor_hourly": tariff["labor"],
            "leak": tariff["leak"],
            "surcharge": False,
            "total": tariff["leak"],
        }
    return {
        "kind": "hors_contrat",
        "reason": "depannage",
        "travel": tariff["travel"],
        "labor_hourly": tariff["labor"],
        "labor_effective_hourly": effective_labor,
        "half_hour": effective_labor // 2,
        "minimum_minutes": 60,
        "billing_unit_minutes": 30,
        "surcharge": surcharge,
        "parts": "catalogue",
        "minimum_total": tariff["travel"] + effective_labor,
        "total": tariff["travel"] + effective_labor,
    }


def _price_lines(price: dict[str, Any] | None) -> list[str]:
    if not price:
        return []
    kind = price.get("kind")
    if kind == "devis":
        return [f"Montant accepté HT : {money(int(price.get('total', 0)))}"]
    if kind == "contrat":
        return [str(price.get("coverage_label", "Couverture du contrat"))]
    if kind == "hors_contrat":
        if price.get("reason") == "etancheite":
            return [f"Contrôle d'étanchéité : {money(int(price.get('leak', 0)))} HT"]
        effective = int(
            price.get("labor_effective_hourly", price.get("labor_hourly", 0))
        )
        lines = [
            f"Déplacement : {money(int(price.get('travel', 0)))} HT",
            f"Main-d'œuvre : {money(effective)}/h, 1 h minimum, par demi-heure commencée",
            f"Total minimum HT : {money(int(price.get('total', 0)))}",
        ]
        if price.get("surcharge"):
            lines.append("Majoration hors horaires ouvrés : +50 % sur la main-d'œuvre")
        lines.append("Pièces au prix catalogue en sus")
        return lines
    return []


def _job_view(job: dict[str, Any]) -> dict[str, Any]:
    equipment = _equipments().get(str(job.get("equipement_id", "")))
    machine = (
        _machine_label(equipment)
        if equipment
        else str(job.get("machine_label") or "Autre machine")
    )
    day_raw = str(job.get("date_prevue", ""))
    try:
        day_label = _fr_date(parse_day(day_raw)) if day_raw else ""
    except ValueError:
        day_label = day_raw
    price = job.get("price") if isinstance(job.get("price"), dict) else None
    return {
        "id": str(job.get("planif_id", "")),
        "date": day_raw,
        "date_label": day_label,
        "slot": str(job.get("creneau_prevu", "")),
        "site": str(job.get("client_nom", "")),
        "agence": str(job.get("agence", "")),
        "machine": machine,
        "quote_id": str(job.get("quote_id", "")),
        "contrat_id": str(job.get("contrat_id", "")),
        "price": price,
        "price_lines": _price_lines(price),
        "approved": bool(job.get("approved")),
        "needs_review": bool(job.get("needs_review")),
        "review_reason": str(job.get("review_reason", "")),
    }


def _state(s: State) -> dict[str, Any]:
    s.setdefault("now", datetime(2026, 12, 1, 7, 30))
    s.setdefault("jobs", {})
    s.setdefault("outbox", {})
    s.setdefault("inbox", {})
    s.setdefault("drafts", {})
    s.setdefault("reports", {})
    s.setdefault("alerts", {})
    s.setdefault("booking_requests", {})
    return s.setdefault("booking", {})


def _authorized(s: State, b: State) -> list[str]:
    confirmed = _matching_sites(str(b.get("contact_norm", "")), s)
    return [site for site in b.get("allowed_sites", []) if site in confirmed]


def _site(s: State, b: dict[str, Any]) -> dict[str, str] | None:
    site_id = str(b.get("site", ""))
    if not b.get("verified") or site_id not in _authorized(s, b):
        return None
    return _clients().get(site_id)


def _selected_equipment(b: dict[str, Any]) -> Row | None:
    machine = str(b.get("machine", ""))
    if not machine or machine == "autre":
        return None
    return _equipments().get(machine)


def _selected_quote(b: dict[str, Any], site: dict[str, str]) -> Row | None:
    quote_id = str(b.get("quote_id", ""))
    if b.get("reason") != "devis" or not quote_id:
        return None
    for quote in _accepted_quotes(site["id"], site["branch"]):
        if quote.get("devis_id") == quote_id:
            return quote
    return None


def _existing_quote_job(s: State, quote_id: str) -> dict[str, Any] | None:
    for job in s.get("jobs", {}).values():
        if str(job.get("quote_id", "")) == quote_id:
            return job
    return None


def _description_ready(site: dict[str, str], b: dict[str, Any]) -> bool:
    reason = str(b.get("reason", ""))
    if reason not in {"depannage", "preventive", "etancheite", "devis"}:
        return False
    machine = str(b.get("machine", ""))
    if not machine:
        return False
    if machine == "autre":
        if (
            not str(b.get("machine_type", "")).strip()
            or not str(b.get("machine_brand", "")).strip()
        ):
            return False
    else:
        equipment = _equipments().get(machine)
        if not equipment or equipment.get("client_ref") != site["id"]:
            return False
    if reason == "devis":
        return _selected_quote(b, site) is not None
    return reason != "depannage" or bool(str(b.get("symptom", "")).strip())


def _tariff_key(site_id: str, b: dict[str, Any]) -> str:
    return "|".join(
        [
            site_id,
            str(b.get("reason", "")),
            str(b.get("machine", "")),
            str(b.get("quote_id", "")),
            str(b.get("machine_type", "")),
            str(b.get("machine_brand", "")),
            str(b.get("symptom", "")),
        ]
    )


def _ensure_request_ref(s: State, b: dict[str, Any], site: dict[str, str]) -> str:
    signature = _tariff_key(site["id"], b)
    if b.get("request_ref") and b.get("request_signature") == signature:
        return str(b["request_ref"])
    ref = _next_request_ref(s)
    b["request_ref"] = ref
    b["request_signature"] = signature
    s["booking_requests"][ref] = {
        "reference": ref,
        "type": "sans_creneau",
        "equipement_id": b["machine"],
        "symptom": b["symptom"],
        "requested_at": b["requested_at"],
        "client_ref": site["id"],
        "site": site["name"],
        "status": "Transmise au dispatch",
        "created": _as_now(s).isoformat(timespec="minutes"),
    }
    return ref


def _ensure_slots_or_alert(
    s: State, b: dict[str, Any], site: dict[str, str], slots: list[dict[str, Any]]
) -> None:
    if slots:
        return
    ref = _ensure_request_ref(s, b, site)
    key = f"booking-no-slot-{ref}"
    machine = str(b.get("machine") or "autre")
    s.setdefault("alerts", {}).setdefault(
        key,
        Alert(
            "Aucun créneau ne respecte le délai pour {site} ({machine}) : demande {ref} à traiter immédiatement.",
            site=site["name"],
            machine=machine,
            ref=ref,
        ),
    )


def _booking_view(s: State, b: dict[str, Any], editing: bool = False) -> dict[str, Any]:
    now = _as_now(s)
    today = now.date()
    client = _site(s, b)
    site = _site_view(client) if client else None
    verified = bool(b.get("verified"))
    code = str(b.get("code", ""))
    code_sent = bool(code and not verified)
    code_sent_at = b.get("code_sent_at")
    code_expired = code_sent and (
        not isinstance(code_sent_at, datetime)
        or now >= code_sent_at + timedelta(minutes=10)
    )
    simulated_message = ""
    if code_sent and not code_expired:
        simulated_message = str(s["inbox"].get("booking-code", ""))

    sent = b.get("price_code_sent_at")
    price_sent = (
        bool(b.get("price_code"))
        and isinstance(sent, datetime)
        and sent <= now < sent + timedelta(minutes=10)
    )
    view: dict[str, Any] = {
        "verified": verified,
        "code_sent": code_sent,
        "code_expired": code_expired,
        "contact": str(b.get("contact", "")),
        "simulated_message": simulated_message,
        "sites": [],
        "site": site,
        "machines": [],
        "reasons": [],
        "quotes": [],
        "symptoms": [],
        "selected": {
            "reason": str(b.get("reason", "depannage")),
            "machine": str(b.get("machine", "")),
            "machine_type": str(b.get("machine_type", "")),
            "machine_brand": str(b.get("machine_brand", "")),
            "quote_id": str(b.get("quote_id", "")),
            "symptom": str(b.get("symptom", "")),
            "note": str(b.get("note", "")),
            "photo": str(b.get("photo", "")),
            "goods_at_risk": b.get("goods_at_risk"),
        },
        "blocking": False,
        "show_goods_question": False,
        "price": None,
        "price_lines": [],
        "price_required": False,
        "price_code_sent": price_sent,
        "simulated_price_message": s.get("inbox", {}).get(
            b.get("price_inbox_key"), ""
        )
        if price_sent
        else "",
        "price_accepted": False,
        "slots": [],
        "no_slots": False,
        "dispatch_requested": False,
        "request_ref": str(b.get("request_ref", "")),
        "existing_job": None,
        "booked_job": None,
        "unknown_ref": str(b.get("unknown_ref", "")),
        "editing": editing,
        "message": str(b.get("message", "")),
        "machine_summary": "",
        "quote_summary": "",
        "review_warning": "",
        "coverage_label": "",
    }

    booked_id = str(s.get("booked", ""))
    if (
        client
        and booked_id == b.get("booked_planif_id")
        and booked_id in s.get("jobs", {})
    ):
        job = s["jobs"][booked_id]
        view["step"] = "booked"
        view["booked_job"] = _job_view(job)
        return view

    if not verified:
        view["step"] = "code" if code_sent else "contact"
        return view

    if view["unknown_ref"]:
        record = s.get("booking_requests", {}).get(view["unknown_ref"], {})
        link = record.get("link")
        if link and link["contact"] == b.get("contact_norm") and now < link["expires"]:
            view["request_token"] = link["token"]
            view["slots_ready"] = link["scope"] == "slots"
        view["step"] = "unknown_sent"
        return view

    raw_sites = _authorized(s, b)
    site_cards = [
        _site_view(_clients()[client_id])
        for client_id in raw_sites
        if client_id in _clients()
    ]
    view["sites"] = site_cards
    if not client:
        if not raw_sites:
            view["step"] = "unknown"
            return view
        view["step"] = "site"
        return view

    view["step"] = "describe"
    machines = _machine_views(client["id"], today)
    view["machines"] = machines
    active_contracts = _site_contracts(client["id"], today)
    quotes = _accepted_quotes(client["id"], client["branch"])
    reasons: list[dict[str, str]] = []
    for value, label in REASONS:
        if (
            value == "preventive"
            and not active_contracts
            and not any(m["formule"] for m in machines)
        ):
            continue
        if value == "devis" and not quotes:
            continue
        reasons.append({"value": value, "label": label})
    if (
        not any(reason["value"] == view["selected"]["reason"] for reason in reasons)
        and reasons
    ):
        view["selected"]["reason"] = reasons[0]["value"]
    view["reasons"] = reasons

    quote_cards: list[dict[str, Any]] = []
    for item in quotes:
        existing = _existing_quote_job(s, item.get("devis_id", ""))
        quote_cards.append(
            {
                "id": item.get("devis_id", ""),
                "objet": item.get("objet", ""),
                "amount_cents": _decimal_to_cents(item.get("montant_ht", "0")),
                "amount_text": money(_decimal_to_cents(item.get("montant_ht", "0"))),
                "date": item.get("date_reponse", ""),
                "booked": existing is not None,
                "job_id": str(existing.get("planif_id", "")) if existing else "",
            }
        )
    view["quotes"] = quote_cards

    selected_machine = _selected_equipment(b)
    machine_type = (
        selected_machine["type"] if selected_machine else str(b.get("machine_type", ""))
    )
    view["symptoms"] = _symptoms_for(machine_type)
    if b.get("machine") == "autre":
        view["machine_summary"] = (
            " ".join(
                part
                for part in (
                    str(b.get("machine_type", "")).strip(),
                    str(b.get("machine_brand", "")).strip(),
                )
                if part
            )
            or "Autre machine"
        )
    elif selected_machine is not None:
        view["machine_summary"] = _machine_label(selected_machine)

    if not _description_ready(
        site
        or {
            "id": client["id"],
            "branch": client["branch"],
            "name": client["name"],
            "address": "",
        },
        b,
    ):
        if editing:
            view["step"] = "edit"
        return view

    reason = str(b.get("reason", ""))
    symptom = str(b.get("symptom", ""))
    goods = b.get("goods_at_risk")
    if goods is not None and not isinstance(goods, bool):
        goods = _parse_bool(goods)
    blocking = reason == "depannage" and _is_blocking(symptom)
    view["blocking"] = blocking
    show_question = blocking and goods is None and not editing
    view["show_goods_question"] = show_question

    quote = _selected_quote(b, client)
    if quote:
        view["quote_summary"] = f"{quote.get('devis_id')} · {quote.get('objet')}"
    priority = _priority(reason, symptom, goods if isinstance(goods, bool) else None)
    day = today
    service_equipment = selected_machine
    contract, _, review_warning = (
        _equipment_contract(service_equipment, client["id"], day)
        if service_equipment
        else (None, None, "")
    )
    if selected_machine and review_warning:
        view["review_warning"] = review_warning
    formula = contract.get("formule") if contract else None
    if reason == "devis" and quote:
        view["coverage_label"] = "Devis signé"
    elif contract:
        view["coverage_label"] = str(contract.get("formule", ""))
    else:
        view["coverage_label"] = "Hors contrat"

    offered_slots: list[dict[str, Any]] = []
    if not show_question:
        offered_slots = _find_slots(
            s,
            site or _site_view(client),
            reason,
            priority,
            formula,
            str(b.get("machine", "")),
        )
        view["dispatch_requested"] = not offered_slots and bool(b.get("request_ref"))
        view["no_slots"] = not offered_slots
        view["request_ref"] = str(b.get("request_ref", ""))

    price = _price_for(
        site or _site_view(client),
        reason,
        selected_machine,
        quote,
        day,
        offered_slots=offered_slots if not show_question else None,
        now=now,
    )
    if (
        price.get("kind") == "hors_contrat"
        and reason == "depannage"
        and not price["surcharge"]
    ):
        for option in offered_slots:
            if option["surcharge"]:
                price["on_call"] = _price_for(
                    client,
                    reason,
                    selected_machine,
                    quote,
                    day,
                    slot_start=_slot_bounds(parse_day(option["date"]), option["slot"])[
                        0
                    ],
                )
                break
    view["price"] = price
    view["price_lines"] = _price_lines(price)
    view["price_required"] = price.get("kind") == "hors_contrat"
    key = _tariff_key(client["id"], b)
    view["price_accepted"] = (not view["price_required"]) or (
        bool(b.get("price_accepted"))
        and b.get("tariff_key") == key
        and b.get("accepted_price") == price
    )

    for slot in offered_slots:
        slot_start, _ = _slot_bounds(parse_day(slot["date"]), slot["slot"])
        slot_price = _price_for(
            site or _site_view(client),
            reason,
            selected_machine,
            quote,
            day,
            slot_start=slot_start,
        )
        slot["surcharge"] = bool(slot_price.get("surcharge"))
    view["slots"] = offered_slots

    if reason == "devis" and quote:
        existing = _existing_quote_job(s, quote.get("devis_id", ""))
        if existing:
            view["existing_job"] = _job_view(existing)
    return view


def _normalize_reason(value: str) -> str:
    lowered = (value or "").strip().lower()
    return REASON_ALIASES.get(lowered, lowered)


def _handle_send_code(s: State, b: dict[str, Any], f: dict[str, str]) -> None:
    raw = (
        f.get("contact")
        or f.get("email")
        or f.get("phone")
        or f.get("mobile")
        or b.get("contact")
        or ""
    ).strip()
    kind, normalized = _norm_contact(raw)
    if not normalized:
        raise ValueError("Veuillez saisir un mobile ou une adresse e-mail valide.")
    now = _as_now(s)
    code = f"{secrets.randbelow(1_000_000):06d}"
    b.clear()
    b.update(
        {
            "contact": raw,
            "contact_norm": normalized,
            "contact_kind": kind,
            "code": code,
            "code_sent_at": now,
            "code_used": False,
            "verified": False,
            "allowed_sites": [],
            "step": "code",
        }
    )
    channel = "e-mail" if kind == "email" else "SMS"
    s["inbox"]["booking-code"] = (
        f"Pilo ({channel}) : votre code de vérification est {code}. Valable 10 minutes."
    )


def _handle_verify_code(s: State, b: dict[str, Any], f: dict[str, str]) -> None:
    if not b.get("contact_norm"):
        raise ValueError("Veuillez d'abord demander un code de vérification.")
    if b.get("verified"):
        raise ValueError("Ce code a déjà été utilisé.")
    if b.get("code_used"):
        raise ValueError("Ce code a déjà été utilisé.")
    expected = str(b.get("code", ""))
    supplied = str(
        f.get("code") or f.get("otp") or f.get("verification_code") or ""
    ).strip()
    now = _as_now(s)
    sent_at = b.get("code_sent_at")
    if not isinstance(sent_at, datetime) or not sent_at <= now < sent_at + timedelta(
        minutes=10
    ):
        raise ValueError("Code de vérification expiré. Demandez un nouveau code.")
    if not supplied or supplied != expected:
        raise ValueError("Code de vérification incorrect.")
    b.pop("code", None)
    s["inbox"].pop("booking-code", None)
    b["code_used"] = True
    b["verified"] = True
    b["verified_at"] = now
    # Recompute the permitted sites from the confirmed contact at verification time.
    allowed = _matching_sites(str(b["contact_norm"]), s)
    b["allowed_sites"] = allowed
    b["step"] = "unknown" if not allowed else "site"


def _handle_select_site(s: State, b: dict[str, Any], f: dict[str, str]) -> None:
    if not b.get("verified"):
        raise ValueError("Veuillez vérifier votre contact avant de choisir un site.")
    site_id = str(
        f.get("site") or f.get("site_id") or f.get("client_ref") or ""
    ).strip()
    if not site_id or site_id not in _authorized(s, b):
        raise ValueError("Site non autorisé pour ce contact.")
    if b.get("site") != site_id:
        for key in (
            "reason",
            "machine",
            "machine_type",
            "machine_brand",
            "quote_id",
            "symptom",
            "note",
            "photo",
            "goods_at_risk",
            "price_accepted",
            "accepted_price",
            "tariff_key",
            "request_ref",
            "request_signature",
            "requested_at",
            "price_code",
            "price_code_sent_at",
            "price_code_key",
        ):
            b.pop(key, None)
    b["site"] = site_id
    b["step"] = "describe"


def _handle_describe(s: State, b: dict[str, Any], f: dict[str, str]) -> None:
    if not b.get("verified"):
        raise ValueError(
            "Veuillez vérifier votre contact avant de décrire votre demande."
        )
    site = _site(s, b)
    if not site:
        raise ValueError("Veuillez choisir un site.")

    reason_raw = (
        f.get("reason")
        or b.get("reason")
        or ("depannage" if (f.get("symptom") or f.get("symptome")) else "")
    )
    reason = _normalize_reason(str(reason_raw))
    if reason not in {"depannage", "preventive", "etancheite", "devis"}:
        raise ValueError("Veuillez choisir le motif de votre demande.")
    b["reason"] = reason

    machine_value = (
        f.get("machine")
        or f.get("equipement_id")
        or f.get("equipment_id")
        or b.get("machine")
        or ""
    )
    machine = str(machine_value).strip()
    if reason == "devis" and not machine:
        site_machines = _equipment_by_client().get(site["id"], [])
        if len(site_machines) == 1:
            machine = site_machines[0]["equipement_id"]
    if not machine:
        raise ValueError("Veuillez choisir une machine.")
    if machine != "autre":
        equipment = _equipments().get(machine)
        if not equipment or equipment.get("client_ref") != site["id"]:
            raise ValueError("Machine introuvable pour ce site.")
    b["machine"] = machine

    if "machine_type" in f or "type_machine" in f:
        b["machine_type"] = str(
            f.get("machine_type") or f.get("type_machine") or ""
        ).strip()
    else:
        b.setdefault("machine_type", "")
    if "machine_brand" in f or "marque" in f:
        b["machine_brand"] = str(
            f.get("machine_brand") or f.get("marque") or ""
        ).strip()
    else:
        b.setdefault("machine_brand", "")
    if machine == "autre" and (not b["machine_type"] or not b["machine_brand"]):
        raise ValueError("Précisez le type et la marque de la machine.")

    quote_id = str(
        f.get("quote_id") or f.get("devis_id") or b.get("quote_id") or ""
    ).strip()
    if reason == "devis":
        quotes = _accepted_quotes(site["id"], site["branch"])
        if not quote_id and len(quotes) == 1:
            quote_id = quotes[0]["devis_id"]
        matching_quotes = [
            quote for quote in quotes if quote.get("devis_id") == quote_id
        ]
        if not matching_quotes:
            raise ValueError("Veuillez choisir un devis signé valide.")
        b["quote_id"] = quote_id
    else:
        b["quote_id"] = ""

    symptom_raw = f.get("symptom") or f.get("symptome") or b.get("symptom") or ""
    symptom = str(symptom_raw).strip()
    if reason == "depannage" and not symptom:
        raise ValueError("Veuillez choisir ce qui se passe sur la machine.")
    if b.get("symptom") != symptom:
        b["goods_at_risk"] = None
    b["symptom"] = symptom if reason == "depannage" else ""
    if reason == "preventive":
        equipment = _equipments().get(machine) if machine != "autre" else None
        contract = (
            _equipment_contract(equipment, site["id"], _as_now(s).date())[0]
            if equipment
            else None
        )
        if not contract:
            raise ValueError(
                "L'entretien préventif est réservé aux machines sous contrat actif."
            )

    for source_key, target_key in (
        ("note", "note"),
        ("photo", "photo"),
    ):
        if source_key in f:
            b[target_key] = str(f.get(source_key) or "").strip()
        else:
            b.setdefault(target_key, "")

    if "goods_at_risk" in f or "goods" in f or "marchandise" in f or "service" in f:
        raw_goods = f.get(
            "goods_at_risk", f.get("goods", f.get("marchandise", f.get("service")))
        )
        goods = _parse_bool(raw_goods)
        if goods is None and str(raw_goods or "").strip() == "":
            goods = None
        b["goods_at_risk"] = goods
    else:
        b.setdefault("goods_at_risk", None)

    if b["reason"] != "depannage" or not _is_blocking(b["symptom"]):
        b["goods_at_risk"] = None

    key = _tariff_key(site["id"], b)
    b.setdefault("requested_at", _as_now(s))
    if b.get("tariff_key") != key:
        b.pop("request_ref", None)
        b.pop("price_code", None)
        b["price_accepted"] = False
        b.pop("accepted_price", None)
    b["tariff_key"] = key
    b["step"] = "describe"


def _handle_price(s: State, b: State, supplied: str | None) -> None:
    view = _booking_view(s, b)
    if not view["site"] or not view["price_required"] or not view["slots"]:
        raise ValueError("Veuillez choisir une intervention hors contrat disponible.")
    now = _as_now(s)
    key = _tariff_key(view["site"]["id"], b)
    price = view["price"]
    if supplied is None:
        code = f"{secrets.randbelow(1_000_000):06d}"
        inbox_key = b.setdefault("price_inbox_key", "price:booking")
        b.update(
            price_code=code,
            price_code_sent_at=now,
            price_code_key=key,
            price_pending=dict(price),
        )
        s["inbox"][inbox_key] = (
            f"Pilo · validation du tarif : {code}. Valable 10 minutes."
        )
        return
    sent = b.get("price_code_sent_at")
    if not isinstance(sent, datetime) or not sent <= now < sent + timedelta(minutes=10):
        raise ValueError("Demandez un nouveau code de validation du tarif.")
    if not supplied or supplied.strip() != b.get("price_code"):
        raise ValueError("Code de validation du tarif incorrect ou déjà utilisé.")
    if key != b.get("price_code_key") or price != b.get("price_pending"):
        raise ValueError("Le tarif a changé. Demandez un nouveau code.")
    b.pop("price_code")
    s["inbox"].pop(b["price_inbox_key"], None)
    b.update(
        price_accepted=True,
        tariff_key=key,
        accepted_price=dict(price),
        accepted_at=now.isoformat(timespec="minutes"),
    )


def _handle_book(s: State, b: dict[str, Any], f: dict[str, str]) -> None:
    if not b.get("verified"):
        raise ValueError("Veuillez vérifier votre contact avant de réserver.")
    site = _site(s, b)
    if not site:
        raise ValueError("Veuillez choisir un site.")
    if not _description_ready(site, b):
        raise ValueError("Veuillez décrire votre demande avant de réserver.")
    reason = str(b.get("reason", ""))
    quote = _selected_quote(b, site)
    if (
        reason == "depannage"
        and _is_blocking(b["symptom"])
        and b.get("goods_at_risk") is None
    ):
        raise ValueError(
            "Veuillez préciser si la marchandise ou le service est en jeu."
        )
    if reason == "devis" and quote:
        existing = _existing_quote_job(s, quote.get("devis_id", ""))
        if existing:
            s["booked"] = str(existing.get("planif_id", ""))
            b["booked_planif_id"] = s["booked"]
            b["message"] = "Un rendez-vous existe déjà pour ce devis."
            return

    slot = str(
        f.get("slot") or f.get("creneau") or f.get("creneau_prevu") or ""
    ).strip()
    date_raw = str(f.get("date") or f.get("date_prevue") or f.get("jour") or "").strip()
    if "|" in slot and not date_raw:
        date_raw, slot = slot.split("|", 1)
    if not date_raw or not slot or slot not in SLOTS:
        raise ValueError("Veuillez choisir un créneau disponible.")
    try:
        chosen_day = parse_day(date_raw)
    except ValueError as exc:
        raise ValueError("Date de créneau invalide.") from exc

    machine = str(b.get("machine", ""))
    equipment = _selected_equipment(b)
    day_contract, _, _ = (
        _equipment_contract(equipment, site["id"], chosen_day)
        if equipment
        else (None, None, "")
    )
    formula = day_contract.get("formule") if day_contract else None
    priority = _priority(reason, str(b.get("symptom", "")), b.get("goods_at_risk"))
    if reason == "preventive" and not day_contract:
        raise ValueError(
            "L'entretien préventif demande un contrat actif à la date du rendez-vous."
        )
    slots = _find_slots(s, site, reason, priority, formula, machine)
    _ensure_slots_or_alert(s, b, site, slots)
    matched = next(
        (
            item
            for item in slots
            if item["date"] == chosen_day.isoformat() and item["slot"] == slot
        ),
        None,
    )
    if matched is None:
        raise ValueError("Ce créneau n'est plus disponible.")

    price = _price_for(
        site,
        reason,
        equipment,
        quote,
        chosen_day,
        slot_start=_slot_bounds(chosen_day, slot)[0],
    )
    if price.get("kind") == "hors_contrat":
        key = _tariff_key(site["id"], b)
        accepted = dict(b.get("accepted_price") or {})
        on_call = accepted.pop("on_call", None)
        if not (
            b.get("price_accepted")
            and b.get("tariff_key") == key
            and price in (accepted, on_call)
        ):
            raise ValueError(
                "Veuillez accepter le tarif hors contrat avant de réserver."
            )

    planif_id = _next_plan_id(s)
    machine_type = str(b.get("machine_type", "")).strip()
    machine_brand = str(b.get("machine_brand", "")).strip()
    machine_desc = (
        f"{machine_type} {machine_brand}".strip()
        if machine == "autre"
        else (_machine_label(equipment) if equipment else "")
    )
    note = str(b.get("note", "")).strip()
    notes_parts = [f"Demande client : {reason}"]
    if machine_desc:
        notes_parts.append(f"Machine : {machine_desc}")
    if b.get("symptom"):
        notes_parts.append(f"Symptôme : {b['symptom']}")
    if note:
        notes_parts.append(f"Précision : {note}")
    if reason == "devis" and quote:
        notes_parts.append(
            f"Devis signé {quote.get('devis_id')} ({quote.get('objet', '')})"
        )
    notes = " ; ".join(notes_parts)

    job: dict[str, Any] = dict(
        _raw_job(
            planif_id,
            chosen_day,
            slot,
            site,
            machine if machine != "autre" else "",
            reason,
            priority,
            "",
            notes,
            machine_type,
        )
    )
    job["requested_at"] = b["requested_at"]
    job["deadline"] = _deadline_for(b["requested_at"], priority, reason, formula)
    job["capacity_tech"] = str(matched.get("tech", ""))
    job["symptom"] = str(b.get("symptom", ""))
    job["blocking"] = reason == "depannage" and _is_blocking(job["symptom"])
    job["machine_brand"] = equipment.get("marque", "") if equipment else machine_brand
    job["phase"] = "planned"
    job["price"] = price
    if price["kind"] == "hors_contrat":
        job["accepted_at"] = b["accepted_at"]
    job["approved"] = True
    if quote and reason == "devis":
        job["quote_id"] = str(quote.get("devis_id", ""))
    if day_contract:
        job["contrat_id"] = str(day_contract.get("contrat_id", ""))
        job["formule"] = str(day_contract.get("formule", ""))
    if machine == "autre":
        job["machine_label"] = machine_desc or "Autre machine"
        job["needs_review"] = True
        job["review_reason"] = "Machine hors parc à vérifier."
    elif equipment is not None:
        _, stale, warning = _equipment_contract(equipment, site["id"], chosen_day)
        if stale is not None:
            job["needs_review"] = True
            job["review_reason"] = warning
    if b.get("photo"):
        job["photo"] = str(b["photo"])

    s.setdefault("jobs", {})[planif_id] = job
    operations.propose(s, job)
    tracking.issue(s, job, "tracking", b["contact_norm"], "Rendez-vous confirmé")
    s["booked"] = planif_id
    b["booked_planif_id"] = planif_id
    b["step"] = "booked"
    b["message"] = "Rendez-vous confirmé."

    if job.get("needs_review"):
        alert_key = f"booking-review-{planif_id}"
        reason_text = str(job.get("review_reason", "Demande à vérifier."))
        s.setdefault("alerts", {})[alert_key] = Alert(
            "Rendez-vous {job} pour {site} à vérifier : {label}",
            job=planif_id,
            site=site["name"],
            label=reason_text,
        )


def request_link(record: State, now: datetime, scope: str) -> State:
    """Always replace the previous token when the request's scope changes."""
    return {
        "reference": record["reference"],
        "token": secrets.token_urlsafe(),
        "contact": record["contact_norm"],
        "scope": scope,
        "expires": now + timedelta(days=7),
    }


def _handle_submit_unknown(s: State, b: dict[str, Any], f: dict[str, str]) -> None:
    if not b.get("verified"):
        raise ValueError(
            "Veuillez vérifier votre contact avant d'envoyer votre demande."
        )
    if _authorized(s, b):
        raise ValueError("Un site est déjà rattaché à ce contact.")
    if b.get("unknown_ref"):
        return
    name = str(f.get("name") or f.get("nom") or "").strip()
    address = str(
        f.get("site_address")
        or f.get("address")
        or f.get("adresse")
        or f.get("site")
        or ""
    ).strip()
    machine_type = str(f.get("machine_type") or f.get("type_machine") or "").strip()
    machine_brand = str(f.get("machine_brand") or f.get("marque") or "").strip()
    description = str(f.get("description") or f.get("besoin") or "").strip()
    if not (name and address and machine_type and machine_brand and description):
        raise ValueError(
            "Veuillez compléter votre nom, votre site, la machine et la description."
        )
    now = _as_now(s)
    ref = _next_request_ref(s)
    record: State = {
        "reference": ref,
        "type": "inconnue",
        "name": name,
        "contact": str(b.get("contact", "")),
        "contact_norm": b["contact_norm"],
        "requested_at": now,
        "site_address": address,
        "machine_type": machine_type,
        "machine_brand": machine_brand,
        "description": description,
        "photo": str(f.get("photo") or "").strip(),
        "status": "Demande reçue",
        "created": now.isoformat(timespec="minutes"),
    }
    record["link"] = request_link(record, now, "status")
    s.setdefault("booking_requests", {})[ref] = record
    b["unknown_ref"] = ref
    b["step"] = "unknown_sent"
    b["message"] = "Demande reçue."
    s.setdefault("alerts", {})[f"booking-unknown-{ref}"] = Alert(
        "Nouvelle demande à vérifier : {name} — {address} — {equipment} — {description}",
        name=name,
        address=address,
        equipment=f"{machine_type} {machine_brand}",
        description=description,
    )


def handle(s: dict[str, Any], f: dict[str, str]) -> None:
    """Apply one POST action to a visitor's state."""
    b = _state(s)
    action = str(f.get("action") or "").strip().lower()
    groups: dict[str, set[str]] = {
        "send_code": {"send_code", "request_code", "send_verification", "envoyer_code"},
        "verify_code": {"verify_code", "verify", "confirm_code", "valider_code"},
        "select_site": {"select_site", "choose_site", "site", "choisir_site"},
        "describe": {
            "describe",
            "show_slots",
            "calculate",
            "submit_description",
            "decrire",
        },
        "request_price_code": {"request_price_code"},
        "accept_price": {
            "accept_price",
            "accept_tariff",
            "accept_tarif",
            "accept",
            "accepter_tarif",
        },
        "book": {
            "book",
            "book_slot",
            "confirm_slot",
            "reserve",
            "reserver",
            "choose_slot",
        },
        "submit_unknown": {
            "submit_unknown",
            "unknown",
            "create_request",
            "demande_inconnue",
        },
        "clear_site": {"clear_site", "change_site", "changer_site"},
        "reset": {"reset", "restart", "recommencer"},
    }
    resolved = next((name for name, names in groups.items() if action in names), "")
    if not action:
        raise ValueError("Action manquante.")
    if not resolved:
        raise ValueError("Action inconnue.")
    if resolved == "reset":
        s["booking"] = {}
        if str(b.get("booked_planif_id", "")) == str(s.get("booked", "")):
            s.pop("booked", None)
        return
    if b.get("booked_planif_id"):
        if resolved == "book":
            return
        raise ValueError("Ce rendez-vous est déjà confirmé.")
    if resolved == "send_code":
        _handle_send_code(s, b, f)
        return
    if resolved == "verify_code":
        _handle_verify_code(s, b, f)
        return
    if resolved == "select_site":
        _handle_select_site(s, b, f)
        return
    if resolved == "clear_site":
        if b.get("verified"):
            b["site"] = ""
            for key in (
                "reason",
                "machine",
                "symptom",
                "quote_id",
                "goods_at_risk",
                "price_accepted",
            ):
                b.pop(key, None)
        return
    if resolved == "describe":
        draft = b.copy()
        _handle_describe(s, draft, f)
        s["booking"] = b = draft
        view = _booking_view(s, b)
        if view["no_slots"] and not view["existing_job"]:
            _ensure_slots_or_alert(s, b, view["site"], [])
        return
    if resolved in {"request_price_code", "accept_price"}:
        _handle_price(
            s, b, None if resolved == "request_price_code" else f.get("code", "")
        )
        return
    if resolved == "book":
        _handle_book(s, b, f)
        return
    if resolved == "submit_unknown":
        _handle_submit_unknown(s, b, f)
        return


def context(s: dict[str, Any], args: dict[str, str]) -> dict[str, Any]:
    """Build the GET context for the customer booking fragment."""
    b = s.get("booking", {})
    editing = str(args.get("edit", "")) in {"1", "true", "oui"}
    return _booking_view(s, b, editing=editing)
