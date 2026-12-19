"""Rapports terrain, signatures, devis et brouillons de facture."""

from __future__ import annotations

import copy
import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from typing import Any

import booking
import dispatch
import warranty
from evidence import invoices, parse_day, read_csv, signals

DEFAULT_JOB_ID = "PLAN-2026-0031"
GENNEVILLIERS = "Gennevilliers"
VENISSIEUX = "Vénissieux"
OUTCOMES: dict[str, dict[str, str]] = {
    "repare": {
        "label": "Résolu",
        "description": "Confirme la réparation et prépare la facture après les deux signatures.",
    },
    "piece_manquante": {
        "label": "Pièce manquante",
        "description": "Crée une tâche d'approvisionnement et une visite de retour liée.",
    },
    "a_revoir": {
        "label": "Besoin d’un technicien confirmé",
        "description": "Routé à un collègue qualifié, le bon reste ouvert.",
    },
    "remplacement": {
        "label": "Remplacement nécessaire",
        "description": "Prépare un devis de remplacement avec le diagnostic.",
    },
    "client_absent": {
        "label": "Client absent",
        "description": "Enregistre la tentative et demande un nouveau créneau.",
    },
}
OUTCOME_ALIASES = {
    "résolu": "repare",
    "resolu": "repare",
    "repare": "repare",
    "réparé": "repare",
    "reparé": "repare",
    "piece_manquante": "piece_manquante",
    "pièce manquante": "piece_manquante",
    "a_revoir": "a_revoir",
    "à revoir": "a_revoir",
    "remplacement": "remplacement",
    "remplacement nécessaire": "remplacement",
    "client_absent": "client_absent",
    "client absent": "client_absent",
}
QUOTE_KIND_LABELS = {
    "piece_recue": "Pièce reçue sur retour",
    "hors_contrat": "Prix hors contrat",
    "remplacement": "Remplacement",
}
QUOTE_STATUS_LABELS = {
    "pending": "En attente d'accord client",
    "revision_requested": "Révision demandée",
    "approved": "Accepté par le client",
    "declined": "Refusé par le client",
    "superseded": "Version remplacée",
}
DRAFT_STATUS_LABELS = {
    "ready": "Prêt à valider",
    "review": "À vérifier",
    "issued": "Émise",
    "sent": "Envoyée",
}
PHASE_LABELS = {
    "planned": "Planifiée",
    "driving": "En route",
    "arrived": "Sur place",
    "signed": "Rapport signé",
}


@lru_cache(maxsize=1)
def _plans() -> dict[str, dict[str, str]]:
    return {
        row["planif_id"]: row
        for row in read_csv("interventions/interventions_planifiees")
    }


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
def _van_stock() -> dict[tuple[str, str], int]:
    return {
        (row["technicien"], row["ref"]): _int(row.get("quantite", "0"))
        for row in read_csv("stock/stock_vehicules")
    }


@lru_cache(maxsize=1)
def _store_stock() -> dict[tuple[str, str], int]:
    result: dict[tuple[str, str], int] = {}
    for row in read_csv("stock/stock_magasins"):
        ref = row["ref"]
        result[(GENNEVILLIERS, ref)] = _int(row.get("stock_gennevilliers", "0"))
        result[(VENISSIEUX, ref)] = _int(row.get("stock_venissieux", "0"))
    return result


@lru_cache(maxsize=1)
def _invoice_index() -> tuple[
    dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]
]:
    complaints, _, _ = signals()
    by_client: dict[str, list[dict[str, Any]]] = {}
    by_ref: dict[str, list[dict[str, Any]]] = {}
    for number, row in invoices().items():
        client = (row.get("client") or row.get("client_ref") or "").strip()
        raw_day = row.get("date_facture") or row.get("Date") or ""
        day = _parse_day(raw_day)
        amount = _cents_from_euros(
            row.get("montant_ht") if "montant_ht" in row else row.get("Total HT")
        )
        nature = (row.get("nature") or row.get("Nature") or "").strip().lower()
        ref = (row.get("intervention_id") or row.get("Réf. bon") or "").strip()
        record = {
            "number": number,
            "day": day,
            "amount": amount,
            "client": client,
            "job_ref": ref,
            "nature": nature,
            "complaint": number in complaints,
        }
        if ref:
            by_ref.setdefault(ref, []).append(record)
        if client and day is not None and amount is not None:
            by_client.setdefault(client, []).append(record)
    return by_client, by_ref


def _int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _trim(value: Any) -> str:
    return str(value).strip() if value is not None else ""


def _parse_day(value: Any) -> date | None:
    text = _trim(value)
    if not text:
        return None
    try:
        return parse_day(text)
    except (TypeError, ValueError):
        return None


def _cents_from_euros(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).replace("\xa0", "").replace(" ", "").replace(",", ".")
    if not text:
        return None
    try:
        return int((Decimal(text) * 100).quantize(Decimal(1)))
    except (InvalidOperation, ValueError, OverflowError):
        return None


def _eur(cents: int) -> str:
    text = f"{Decimal(cents) / 100:,.2f}".replace(",", " ").replace(".", ",")
    return f"{text} €"


def _day_label(day: date) -> str:
    return day.strftime("%d/%m/%Y")


def _branch_name(value: Any) -> str:
    text = _trim(value).lower()
    if "lyon" in text or "vénissieux" in text or "venissieux" in text:
        return VENISSIEUX
    return GENNEVILLIERS


def _zone(branch: str) -> str:
    return "Lyon" if branch == VENISSIEUX else "Île-de-France"


def _truthy(value: Any) -> bool:
    return _trim(value).lower() in {"1", "true", "on", "oui", "yes"}


def _parse_minutes(value: Any) -> int:
    text = _trim(value).lower().replace(" ", "")
    if not text:
        return 60
    try:
        if "h" in text:
            hours, minutes = text.split("h", 1)
            total = int(hours or "0") * 60 + int(minutes or "0")
        elif ":" in text:
            hours, minutes = text.split(":", 1)
            total = int(hours) * 60 + int(minutes)
        else:
            total = int(text)
    except ValueError as exc:
        raise ValueError("Durée d'intervention invalide.") from exc
    if total < 0:
        raise ValueError("Durée d'intervention invalide.")
    return total


def _dedupe(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _ensure_state(s: dict[str, Any]) -> None:
    if not isinstance(s.get("now"), datetime):
        s["now"] = datetime(2026, 12, 1, 7, 30)
    if not isinstance(s.get("jobs"), dict) or not s["jobs"]:
        s["jobs"] = {job_id: dict(row) for job_id, row in _plans().items()}
    for key in ("outbox", "drafts", "reports", "alerts", "quotes"):
        if not isinstance(s.get(key), dict):
            s[key] = {}
    for key in (
        "field_stock",
        "field_followups",
        "supply_tasks",
        "reschedule_requests",
    ):
        if not isinstance(s.get(key), dict):
            s[key] = {}


def _default_job_id(s: dict[str, Any]) -> str:
    jobs = s.get("jobs", {})
    if DEFAULT_JOB_ID in jobs:
        return DEFAULT_JOB_ID
    if DEFAULT_JOB_ID in _plans():
        return DEFAULT_JOB_ID
    for job_id, row in {**_plans(), **jobs}.items():
        if "maison morel" in _trim(row.get("client_nom")).lower():
            return job_id
    return next(iter(jobs or _plans()))


def _get_job(
    s: dict[str, Any], job_id: str | None = None
) -> tuple[str, dict[str, Any]]:
    _ensure_state(s)
    wanted = _trim(job_id) or _default_job_id(s)
    jobs: dict[str, dict[str, Any]] = s["jobs"]
    if wanted not in jobs and wanted in _plans():
        jobs[wanted] = dict(_plans()[wanted])
    if wanted not in jobs:
        wanted = _default_job_id(s)
        if wanted not in jobs:
            jobs[wanted] = dict(_plans()[wanted])
    job = jobs[wanted]
    job.setdefault("planif_id", wanted)
    job.setdefault("phase", "planned")
    return wanted, job


def _equipment(job: dict[str, Any]) -> dict[str, str] | None:
    return _fleet().get(_trim(job.get("equipement_id")))


def _equipment_label(job: dict[str, Any]) -> str:
    equipment = _equipment(job)
    if equipment:
        parts = [
            equipment.get("type", ""),
            equipment.get("marque", ""),
            equipment.get("modele", ""),
        ]
        label = " ".join(part for part in parts if part).strip()
        return f"{label} ({equipment['equipement_id']})"
    identifier = _trim(job.get("equipement_id")) or "machine sur place"
    return f"{identifier} (texte libre)"


def _is_return(job: dict[str, Any]) -> bool:
    return _trim(job.get("type")).lower() in {"revisite", "retour"}


def _coverage(
    job: dict[str, Any], day: date
) -> tuple[dict[str, str] | None, list[str], bool]:
    reasons: list[str] = []
    equipment = _equipment(job)
    if not equipment:
        return None, ["Machine en texte libre : couverture à vérifier"], False
    job_client = _trim(job.get("client_ref"))
    eq_client = _trim(equipment.get("client_ref"))
    if not job_client or (eq_client and eq_client != job_client):
        reasons.append("Client et machine incohérents : couverture à vérifier")
    contract_id = _trim(equipment.get("contrat_id"))
    if not contract_id:
        return None, reasons, True
    contract = _contracts().get(contract_id)
    if not contract:
        reasons.append(f"Contrat {contract_id} introuvable : couverture à vérifier")
        return None, reasons, True
    if _trim(contract.get("formule")) not in {"Essentiel", "Confort", "Premium"}:
        reasons.append(
            f"Formule du contrat {contract_id} inconnue : couverture à vérifier"
        )
        return None, reasons, True
    if (
        _trim(contract.get("client_ref")) != eq_client
        or _trim(contract.get("client_ref")) != job_client
    ):
        reasons.append(
            f"Contrat {contract_id} ne correspond pas au client : couverture à vérifier"
        )
        return None, reasons, True
    start = _parse_day(contract.get("date_debut"))
    end = _parse_day(contract.get("date_fin"))
    if (
        start is None
        or day < start
        or (end is not None and day > end)
        or _trim(contract.get("statut")) != "actif"
    ):
        reasons.append(
            f"Contrat {contract_id} expiré ou inactif au {_day_label(day)} : hors contrat à vérifier"
        )
        return None, reasons, True
    return contract, reasons, True


def _default_parts(job: dict[str, Any]) -> dict[str, int]:
    ref = _trim(job.get("piece_attendue")).upper()
    if ref and (
        job.get("picked") or (_is_return(job) and job.get("statut") == "planifiee")
    ):
        return {ref: 1}
    return {}


def _form_has_parts(f: dict[str, str]) -> bool:
    return "parts" in f or any(
        (key.startswith(("qty_", "extra_ref_")) or key == "part_ref") and _trim(value)
        for key, value in f.items()
    )


def _parse_parts_from_form(f: dict[str, str]) -> dict[str, int]:
    parts: dict[str, int] = {}

    def add(ref: str, qty: int) -> None:
        clean = ref.strip().upper()
        if not clean or qty == 0:
            return
        if qty < 0:
            raise ValueError(f"Quantité invalide pour {clean}.")
        parts[clean] = parts.get(clean, 0) + qty

    for key, value in f.items():
        if key.startswith("qty_"):
            ref = key[4:]
            raw = _trim(value)
            qty = _int(raw) if raw else 0
            if raw and str(qty) != raw.lstrip("+0") and raw not in {"0"}:
                try:
                    qty = int(raw)
                except ValueError as exc:
                    raise ValueError(f"Quantité invalide pour {ref}.") from exc
            if qty < 0:
                raise ValueError(f"Quantité invalide pour {ref}.")
            add(ref, qty)
    extra_refs = [key for key in f if key.startswith("extra_ref_")]
    for ref_key in extra_refs:
        suffix = ref_key[len("extra_ref_") :]
        ref = _trim(f.get(ref_key)).upper()
        if not ref:
            continue
        raw_qty = _trim(f.get(f"extra_qty_{suffix}", "1")) or "1"
        try:
            qty = int(raw_qty)
        except ValueError as exc:
            raise ValueError(f"Quantité invalide pour {ref}.") from exc
        add(ref, qty)
    if _trim(f.get("part_ref")):
        raw_qty = _trim(f.get("part_qty", "1")) or "1"
        try:
            qty = int(raw_qty)
        except ValueError as exc:
            raise ValueError("Quantité de pièce invalide.") from exc
        add(_trim(f.get("part_ref")), qty)
    if _trim(f.get("parts")):
        for chunk in _trim(f.get("parts")).replace(";", ",").split(","):
            if not chunk.strip():
                continue
            ref, sep, qty_text = chunk.partition(":")
            if not sep:
                raise ValueError("Format des pièces invalide.")
            try:
                add(ref, int(qty_text.strip()))
            except ValueError as exc:
                raise ValueError(f"Quantité invalide pour {ref.strip()}.") from exc
    for ref, qty in parts.items():
        if qty > 0 and ref not in _catalog():
            raise ValueError(f"Pièce inconnue : {ref}.")
    return parts


def _accepted_total(job: dict[str, Any]) -> int | None:
    price = job.get("price")
    if not isinstance(price, dict):
        return None
    for key in ("total_cents", "total_ht_cents"):
        if key in price:
            return _int(price[key], -1) if _int(price[key], -1) >= 0 else None
    for key in ("total", "amount_cents", "montant_ht_cents"):
        if key in price:
            value = price[key]
            if isinstance(value, int) and not isinstance(value, bool):
                return value
            return _cents_from_euros(value)
    return None


def _current_quote(
    s: dict[str, Any], job_id: str, job: dict[str, Any]
) -> dict[str, Any] | None:
    quotes = s.get("quotes", {})
    if not isinstance(quotes, dict):
        return None
    quote_id = _trim(job.get("quote_id")).split(":", 1)[0]
    if quote_id and quote_id in quotes:
        return quotes[quote_id]
    candidate = f"DEV-{job_id}"
    return quotes.get(candidate)


def _quote_current_version(q: dict[str, Any]) -> dict[str, Any]:
    versions = q.get("versions", [])
    return versions[-1] if versions else {}


def _approved_scope(s: dict[str, Any], job_id: str, job: dict[str, Any]) -> bool:
    q = _current_quote(s, job_id, job)
    if q:
        return (
            q["kind"] != "remplacement"
            and _quote_current_version(q).get("status") == "approved"
        )
    return job.get("approved") is True


def _service_day(s: dict[str, Any], job: dict[str, Any]) -> date:
    arrived = job.get("arrived")
    if isinstance(arrived, datetime):
        return arrived.date()
    return _parse_day(job.get("date_prevue")) or s["now"].date()


def _price_job(
    s: dict[str, Any],
    job_id: str,
    job: dict[str, Any],
    outcome: str,
    elapsed_min: int,
    parts: dict[str, int],
) -> dict[str, Any]:
    day = _service_day(s, job)
    branch = _branch_name(job.get("agence"))
    zone = _zone(branch)
    travel = 6900 if branch == VENISSIEUX else 7900
    hourly = 8600 if branch == VENISSIEUX else 9200
    price = job.get("booking_price") or job.get("price") or {}
    surcharge = bool(price.get("surcharge"))
    half_hour = hourly * 3 // 4 if surcharge else hourly // 2
    is_return = _is_return(job)
    contract, reasons, _known = _coverage(job, day)
    formule = _trim(contract.get("formule")) if contract else ""
    lines: dict[str, int] = {}
    calc: list[dict[str, Any]] = []
    price_details: dict[str, str] = {}

    def add_calc(label: str, amount: int | None, source: str) -> None:
        calc.append({"label": label, "amount": amount, "source": source})

    prequote = job.get("type") == "visite_devis"
    if outcome == "client_absent" or prequote:
        if prequote:
            add_calc(
                "Visite préalable au devis",
                0,
                "Grille tarifaire 2026 — visite gratuite",
            )
        elif contract:
            add_calc(
                f"Absence client — contrat {contract['contrat_id']} {formule}",
                0,
                "Conditions contrats 2026 : un client sous contrat ne paie rien pour une absence",
            )
        elif is_return:
            add_calc(
                "Déplacement du retour non refacturé",
                0,
                "Conditions contrats 2026 : le déplacement d'un retour n'est jamais refacturé",
            )
        else:
            label = f"Déplacement {zone}"
            lines[label] = travel
            add_calc(
                label,
                travel,
                f"Grille tarifaire 2026 — {zone}, client absent hors contrat",
            )
        pricing_reasons = list(reasons)
        if not prequote:
            if contract:
                pricing_reasons.append("Client absent sous contrat : aucun montant dû")
            elif lines:
                pricing_reasons.append(
                    "Client absent hors contrat : déplacement à confirmer"
                )
            else:
                pricing_reasons.append(
                    "Client absent hors contrat sur retour : aucun montant"
                )
        return {
            "lines": lines,
            "total": sum(lines.values()),
            "reasons": _dedupe(pricing_reasons),
            "calc": calc,
            "branch": branch,
            "zone": zone,
            "is_return": is_return,
            "contract": contract,
            "formule": formule or "Hors contrat",
            "travel_billed": any(label.startswith("Déplacement") for label in lines),
            "labor_units": 0,
            "elapsed_min": elapsed_min,
            "needs_scope_quote": False,
            "received_part_used": False,
            "scope_differs": False,
            "approved_scope": _approved_scope(s, job_id, job),
        }

    approved = _approved_scope(s, job_id, job)
    received_ref = _trim(job.get("piece_attendue")).upper()
    received_used = bool(is_return and received_ref and parts.get(received_ref, 0) > 0)
    service_type = "depannage" if outcome == "remplacement" else job.get("type")
    signed_quote = service_type == "devis" and price.get("kind") == "devis"
    inspection = service_type == "controle_etancheite"
    included = bool(contract and (inspection or service_type == "preventive"))
    for ref, qty in sorted(parts.items()):
        if qty <= 0:
            continue
        catalog = _catalog().get(ref)
        if not catalog:
            lines[ref] = 0
            add_calc(
                f"Pièce {ref}", None, "Référence absente du catalogue : prix à vérifier"
            )
            reasons.append(f"Pièce {ref} hors catalogue : prix à vérifier")
            continue
        unit = _cents_from_euros(_trim(catalog.get("prix_vente_ht"))) or 0
        label = f"Pièce {ref} — {catalog['libelle'].strip()}"
        if signed_quote:
            add_calc(label, None, "Vérifier la pièce dans le périmètre du devis signé")
            reasons.append(f"Pièce {ref} : vérifier le périmètre du devis signé")
        elif contract and formule == "Premium":
            add_calc(
                label, 0, f"Contrat {contract['contrat_id']} Premium : pièces incluses"
            )
        else:
            amount = unit * qty
            lines[label] = amount
            price_details[label] = f"{qty} × {_eur(unit)}"
            cover = (
                f"Contrat {contract['contrat_id']} {formule}"
                if contract
                else "Hors contrat"
            )
            add_calc(
                label, amount, f"Catalogue pièces — {_eur(unit)} HT × {qty} ({cover})"
            )

    if signed_quote:
        label = f"Devis accepté {price['quote_id']}"
        lines[label] = int(price["total"])
        add_calc(label, lines[label], "Montant HT accepté à la réservation")
    elif inspection and not contract:
        label = f"Contrôle d'étanchéité {zone}"
        lines[label] = 13500 if branch == VENISSIEUX else 14500
        add_calc(label, lines[label], "Grille tarifaire 2026 — forfait")
    elif contract:
        add_calc(
            f"Déplacement inclus — {formule}",
            0,
            f"Contrat {contract['contrat_id']} actif au {_day_label(day)}",
        )
    elif is_return:
        add_calc(
            "Déplacement du retour non refacturé",
            0,
            "Conditions contrats 2026 : le déplacement d'un retour n'est jamais refacturé",
        )
    else:
        label = f"Déplacement {zone}"
        lines[label] = travel
        add_calc(label, travel, f"Grille tarifaire 2026 — {zone}")

    units = max(2, (max(elapsed_min, 1) + 29) // 30)
    bill_labor = not (
        inspection
        or signed_quote
        or included
        or (contract and (is_return or formule != "Essentiel"))
    )
    if bill_labor:
        label = f"Main-d'œuvre {'retour ' if is_return else ''}({units} demi-heures)"
        if surcharge:
            label += " · astreinte +50 %"
        amount = units * half_hour
        lines[label] = amount
        price_details[label] = f"{units} × {_eur(half_hour)} par demi-heure"
        add_calc(
            label,
            amount,
            f"Grille tarifaire 2026 — {zone}, {_eur(half_hour)} HT par demi-heure entamée, minimum 2",
        )
    elif contract and not signed_quote:
        add_calc(
            f"Main-d'œuvre incluse — {formule}",
            0,
            f"Contrat {contract['contrat_id']} actif au {_day_label(day)}"
            + (" et main-d'œuvre de retour non facturée" if is_return else ""),
        )

    total = sum(lines.values())
    needs_part_quote = bool(parts and formule != "Premium" and not signed_quote)
    needs_scope_quote = bool(
        total > 0 and not approved and (needs_part_quote or not contract)
    )
    scope_differs = False
    q = _current_quote(s, job_id, job)
    current_q = _quote_current_version(q) if q else {}
    if (
        current_q.get("status") == "approved"
        and q
        and q.get("kind") in {"piece_recue", "hors_contrat"}
    ):
        if current_q.get("total") != total or current_q.get("lines") != lines:
            scope_differs = True
            needs_scope_quote = total > 0
    elif approved:
        accepted = _accepted_total(job)
        if accepted is not None and accepted != total:
            scope_differs = True
        if needs_part_quote and price.get("kind") in {"contrat", "hors_contrat"}:
            needs_scope_quote = True

    return {
        "lines": lines,
        "price_details": price_details,
        "total": total,
        "reasons": _dedupe(reasons),
        "calc": calc,
        "branch": branch,
        "zone": zone,
        "is_return": is_return,
        "contract": contract,
        "formule": formule or "Hors contrat",
        "travel_billed": any(label.startswith("Déplacement") for label in lines),
        "labor_units": units,
        "elapsed_min": elapsed_min,
        "needs_scope_quote": needs_scope_quote,
        "received_part_used": received_used,
        "scope_differs": scope_differs,
        "approved_scope": approved,
    }


def _evidence_reasons(
    job_id: str,
    job: dict[str, Any],
    total: int,
    service_day: date,
) -> list[str]:
    by_client, by_ref = _invoice_index()
    reasons: list[str] = []
    seen: set[str] = set()
    refs = {job_id, _trim(job.get("intervention_id"))}
    for ref in refs:
        if not ref:
            continue
        for inv in by_ref.get(ref, []):
            number = inv["number"]
            if number in seen:
                continue
            seen.add(number)
            reasons.append(
                f"Facture existante {number} pour ce bon : vérifier avant émission"
            )
            if inv.get("complaint"):
                reasons.append(f"Facture {number} contestée par le client : à vérifier")
    if total > 0:
        client = _trim(job.get("client_ref"))
        for inv in by_client.get(client, []):
            number = inv["number"]
            if (
                number in seen
                or inv.get("nature") == "contrat"
                or inv.get("amount") != total
            ):
                continue
            if abs((inv["day"] - service_day).days) > 45:
                continue
            seen.add(number)
            reasons.append(
                f"Facture récente {number} du même montant ({_eur(total)} HT) : doublon possible"
            )
            if inv.get("complaint"):
                reasons.append(f"Facture {number} contestée par le client : à vérifier")
    return reasons


def _draft_reasons(
    s: dict[str, Any],
    job_id: str,
    job: dict[str, Any],
    report: dict[str, Any],
    pricing: dict[str, Any],
) -> list[str]:
    outcome = _trim(report.get("outcome"))
    reasons = list(pricing.get("reasons", []))
    q = _current_quote(s, job_id, job)
    current_q = _quote_current_version(q) if q else {}
    status = current_q.get("status", "")
    if (
        outcome in {"repare", "piece_manquante", "remplacement"}
        and pricing["needs_scope_quote"]
    ):
        if status == "declined":
            reasons.append("Devis refusé par le client")
        elif pricing["received_part_used"]:
            reasons.append("Devis pièce reçue à valider")
        else:
            reasons.append("Prix hors contrat à faire accepter")
        if current_q.get("version", 1) > 1:
            reasons.append("Nouvelle version du devis à valider")
    if pricing["scope_differs"]:
        if (
            current_q.get("status") == "approved"
            and q
            and q.get("kind") in {"piece_recue", "hors_contrat"}
        ):
            reasons.append(
                f"Montant différent du devis accepté ({_eur(int(current_q.get('total', 0)))})"
            )
        else:
            accepted = _accepted_total(job)
            if accepted is not None:
                reasons.append(f"Montant différent du prix accepté ({_eur(accepted)})")
    if pricing["total"] > 0:
        reasons.extend(
            _evidence_reasons(job_id, job, pricing["total"], _service_day(s, job))
        )
    if report.get("disputed"):
        reasons.append("Rapport contesté par le client")
    for move in report.get("stock_moves", []):
        if any(a["type"] == "a_verifier" for a in move["allocations"]):
            reasons.append(f"Pièce {move['ref']} : origine du stock à vérifier")
    return _dedupe(reasons)


def _buyer_code(versions: list[dict[str, Any]]) -> str:
    used = {item["code"] for item in versions}
    while True:
        code = str(100000 + secrets.randbelow(900000))
        if code not in used:
            return code


def _sync_quote_mirror(q: dict[str, Any]) -> None:
    current = _quote_current_version(q)
    for key in ("version", "lines", "total", "status", "code", "code_used"):
        q[key] = current.get(key)


def _add_outbox(s: dict[str, Any], key: str, text: str) -> None:
    s["outbox"].setdefault(key, text)


def _add_alert(s: dict[str, Any], key: str, text: str) -> None:
    s["alerts"].setdefault(key, text)


def _quote_diagnosis(job: dict[str, Any], report: dict[str, Any]) -> str:
    diagnosis = (
        _trim(report.get("diagnosis"))
        or _trim(report.get("reason"))
        or _trim(report.get("note"))
    )
    if diagnosis:
        return diagnosis
    if _trim(report.get("outcome")) == "remplacement":
        return "Remplacement nécessaire signalé sur site."
    return f"Pièce reçue pour {_equipment_label(job)}."


def _new_quote_version(
    s: dict[str, Any],
    job_id: str,
    job: dict[str, Any],
    kind: str,
    lines: dict[str, int],
    total: int,
    diagnosis: str,
) -> dict[str, Any]:
    qid = f"DEV-{job_id}"
    q = s["quotes"].get(qid)
    if not isinstance(q, dict):
        q = {
            "id": qid,
            "job_id": job_id,
            "branch": _branch_name(job.get("agence")),
            "client": _trim(job.get("client_ref")),
            "kind": kind,
            "diagnosis": diagnosis,
            "versions": [],
            "current_version": 0,
        }
        s["quotes"][qid] = q
    versions: list[dict[str, Any]] = q["versions"]
    if versions:
        versions[-1]["status"] = "superseded"
    number = len(versions) + 1
    code = _buyer_code(versions)
    version = {
        "version": number,
        "kind": kind,
        "diagnosis": diagnosis,
        "lines": dict(lines),
        "total": total,
        "status": "pending",
        "code": code,
        "code_used": False,
        "created_at": s["now"].isoformat(timespec="minutes"),
        "decided_at": "",
    }
    versions.append(version)
    q["current_version"] = number
    q["kind"] = kind
    q["diagnosis"] = diagnosis
    q["branch"] = _branch_name(job.get("agence"))
    q["client"] = _trim(job.get("client_ref"))
    _sync_quote_mirror(q)
    _add_outbox(
        s,
        f"devis:{qid}:v{number}:code",
        f"Devis {qid} version {number} ({QUOTE_KIND_LABELS.get(kind, kind)}) : code acheteur {code}.",
    )
    if "price" in job and not versions[:-1]:
        job["booking_price"] = job["price"]
    if job.get("type") != "devis":
        job["quote_id"] = f"{qid}:v{number}"
    job["approved"] = False
    job.pop("price", None)
    return q


def _ensure_quote(
    s: dict[str, Any],
    job_id: str,
    job: dict[str, Any],
    kind: str,
    lines: dict[str, int],
    total: int,
    diagnosis: str,
) -> dict[str, Any]:
    q = s["quotes"].get(f"DEV-{job_id}")
    if isinstance(q, dict):
        current = _quote_current_version(q)
        same_scope = (
            q.get("kind") == kind
            and current.get("lines") == lines
            and current.get("total") == total
            and (kind != "remplacement" or q.get("diagnosis") == diagnosis)
        )
        if same_scope and current.get("status") in {"pending", "approved", "declined"}:
            return q
    return _new_quote_version(s, job_id, job, kind, lines, total, diagnosis)


def _find_quote(
    s: dict[str, Any], job_id: str, job: dict[str, Any], f: dict[str, str]
) -> dict[str, Any] | None:
    qid, _, version = _trim(f.get("quote_id")).partition(":")
    if not qid:
        qid = _trim(job.get("quote_id")).split(":", 1)[0] or f"DEV-{job_id}"
    q = s["quotes"].get(qid)
    if (
        not isinstance(q, dict)
        or q.get("job_id") != job_id
        or q.get("kind") == "remplacement"
    ):
        return None
    if version and version != f"v{q['current_version']}":
        raise ValueError("Version antérieure du devis.")
    return q


def _public_quote(q: dict[str, Any] | None) -> dict[str, Any] | None:
    if not q:
        return None
    current = _quote_current_version(q)
    versions = q.get("versions", [])
    return {
        "id": q["id"],
        "job_id": q["job_id"],
        "kind": q.get("kind", ""),
        "kind_label": QUOTE_KIND_LABELS.get(_trim(q.get("kind")), _trim(q.get("kind"))),
        "version": current.get("version", q.get("current_version", 0)),
        "lines": dict(current.get("lines", {})),
        "total": int(current.get("total", 0)),
        "total_label": _eur(int(current.get("total", 0))),
        "status": current.get("status", ""),
        "status_label": QUOTE_STATUS_LABELS.get(
            _trim(current.get("status")), _trim(current.get("status"))
        ),
        "code": current.get("code", ""),
        "code_used": bool(current.get("code_used")),
        "diagnosis": _trim(q.get("diagnosis")),
        "can_decide": current.get("status") == "pending"
        and not current.get("code_used"),
        "history": [
            {
                "version": item.get("version", 0),
                "total": int(item.get("total", 0)),
                "total_label": _eur(int(item.get("total", 0))),
                "status": item.get("status", ""),
                "status_label": QUOTE_STATUS_LABELS.get(
                    _trim(item.get("status")), _trim(item.get("status"))
                ),
            }
            for item in versions
        ],
    }


def _stock_used(ledger: dict[str, Any], source_key: str) -> int:
    total = 0
    for move in ledger.values():
        if not isinstance(move, dict):
            continue
        for allocation in move.get("allocations", []):
            if isinstance(allocation, dict) and allocation.get("key") == source_key:
                total += _int(allocation.get("qty"))
    return total


def _availability(s: dict[str, Any], job: dict[str, Any], ref: str) -> dict[str, Any]:
    branch = _branch_name(job.get("agence"))
    tech = _trim(job.get("technicien"))
    ledger = s.get("field_stock", {})
    if not isinstance(ledger, dict):
        ledger = {}
    van_base = _van_stock().get((tech, ref), 0)
    van_left = max(0, van_base - _stock_used(ledger, f"van:{tech}:{ref}"))
    store_base = _store_stock().get((branch, ref), 0)
    store_left = max(0, store_base - _stock_used(ledger, f"magasin:{branch}:{ref}"))
    catalog = _catalog().get(ref, {})
    return {
        "ref": ref,
        "label": _trim(catalog.get("libelle")) or ref,
        "unit_cents": _cents_from_euros(catalog.get("prix_vente_ht")) or 0,
        "van": van_left,
        "magasin": store_left,
        "branch": branch,
        "technicien": tech,
    }


def _consume_stock(
    s: dict[str, Any],
    job_id: str,
    job: dict[str, Any],
    report: dict[str, Any],
    now_iso: str,
) -> list[dict[str, Any]]:
    ledger = s["field_stock"]
    # Rebuild just this visit's movements after a signed correction, including removals.
    for move_id, old in list(ledger.items()):
        if old.get("job_id") == job_id:
            ledger.pop(move_id)
    tech = job["technicien"]
    moves: list[dict[str, Any]] = []
    for ref, qty in sorted(report.get("parts", {}).items()):
        move_id = f"{job_id}:{ref}"
        allocations: list[dict[str, Any]] = []
        remaining = qty
        if ref == job.get("piece_attendue") and job.get("picked"):
            # Operations already counted this pickup. It belongs exclusively to this job.
            allocations.append(
                {"type": "retrait", "key": f"retrait:{move_id}", "qty": 1, "after": 0}
            )
            remaining -= 1
        key = f"van:{tech}:{ref}"
        available = max(0, _van_stock().get((tech, ref), 0) - _stock_used(ledger, key))
        take = min(remaining, available)
        if take:
            allocations.append(
                {"type": "van", "key": key, "qty": take, "after": available - take}
            )
            remaining -= take
        if remaining:
            allocations.append(
                {"type": "a_verifier", "key": move_id, "qty": remaining, "after": 0}
            )
        move = {
            "id": move_id,
            "job_id": job_id,
            "ref": ref,
            "qty": qty,
            "allocations": allocations,
            "at": now_iso,
        }
        ledger[move_id] = move
        moves.append(move)
    return moves


def _release_reservation(
    s: dict[str, Any], job_id: str, job: dict[str, Any], consumed_refs: set[str]
) -> None:
    ref = _trim(job.get("piece_attendue")).upper()
    job["held"] = False
    job.pop("available", None)
    job.pop("provisional", None)
    for collection in ("reservations", "provisional_reservations"):
        reservations = s.get(collection)
        if isinstance(reservations, dict):
            for key, value in list(reservations.items()):
                if key == job_id or (
                    isinstance(value, dict) and value.get("job_id") == job_id
                ):
                    reservations.pop(key)
    if not ref:
        return
    if ref in consumed_refs:
        s.get("field_released", {}).pop(job_id, None)
        job["reservation_status"] = "consommee"
        return
    job["reservation_status"] = "liberee"
    released = s.setdefault("field_released", {})
    if isinstance(released, dict):
        released[job_id] = ref


def _summary(job: dict[str, Any], report: dict[str, Any]) -> str:
    machine = _equipment_label(job)
    outcome = _trim(report.get("outcome"))
    note = _trim(report.get("note"))
    reasons = _trim(report.get("reason"))
    if outcome == "repare":
        parts = [
            f"{catalog.get('libelle', ref).strip()} ({ref})"
            for ref, qty in sorted(report.get("parts", {}).items())
            if _int(qty) > 0
            for catalog in [_catalog().get(ref, {})]
        ]
        parts_sentence = f" Pièces utilisées : {', '.join(parts)}." if parts else ""
        note_sentence = f" Note : {note}." if note else ""
        return (
            f"Réparation effectuée sur {machine}.{parts_sentence}{note_sentence} "
            "Rapport signé par le technicien et le client."
        )
    if outcome == "piece_manquante":
        ref = _trim(report.get("missing_ref"))
        detail = ref if ref else "référence à identifier"
        return f"Pièce manquante constatée sur {machine} : {detail}. Une nouvelle visite sera planifiée dès réception."
    if outcome == "a_revoir":
        return f"Intervention à revoir sur {machine} : {reasons or note}."
    if outcome == "remplacement":
        diagnosis = _trim(report.get("diagnosis")) or reasons or note
        return f"Remplacement nécessaire sur {machine}. Diagnostic : {diagnosis}."
    if outcome == "client_absent":
        return f"Visite tentée sur {machine} : client absent. Une nouvelle visite sera proposée."
    return f"Intervention enregistrée sur {machine}."


def _signed_snapshot(report: dict[str, Any]) -> dict[str, Any]:
    return {
        key: copy.deepcopy(report.get(key))
        for key in (
            "job_id",
            "version",
            "outcome",
            "elapsed_min",
            "measured_min",
            "corrected_min",
            "labor_start",
            "labor_end",
            "parts",
            "note",
            "photo",
            "nameplate",
            "retained",
            "missing_ref",
            "missing_qty",
            "reason",
            "diagnosis",
            "tech_signature",
            "customer_signature",
            "tech_signed_at",
            "customer_signed_at",
            "signed_at",
            "disputed",
            "summary",
            "draft_id",
            "replacement_quote_id",
        )
    }


def _record_signed_version(report: dict[str, Any]) -> None:
    versions = report.setdefault("versions", [])
    if not isinstance(versions, list):
        versions = []
        report["versions"] = versions
    snapshot = _signed_snapshot(report)
    if not versions or versions[-1].get("version") != snapshot.get("version"):
        versions.append(snapshot)


def _upsert_draft(
    s: dict[str, Any],
    job_id: str,
    job: dict[str, Any],
    report: dict[str, Any],
    pricing: dict[str, Any],
    reasons: list[str],
) -> dict[str, Any]:
    draft_id = f"BRO-{job_id}"
    existing = s["drafts"].get(draft_id)
    if isinstance(existing, dict) and _trim(existing.get("status")) in {
        "issued",
        "sent",
    }:
        report["draft_id"] = draft_id
        return existing
    draft: dict[str, Any] = {
        "id": draft_id,
        "branch": _branch_name(job.get("agence")),
        "client": _trim(job.get("client_ref")),
        "lines": dict(pricing["lines"]),
        "price_details": dict(pricing.get("price_details", {})),
        "included": [
            item["label"]
            for item in pricing["calc"]
            if item["amount"] == 0 and item["label"] not in pricing["lines"]
        ],
        "total": int(pricing["total"]),
        "date": _service_day(s, job),
        "reason": "; ".join(reasons),
        "status": "ready" if not reasons else "review",
        "number": "",
    }
    s["drafts"][draft_id] = draft
    report["draft_id"] = draft_id
    return draft


def _refresh_draft(
    s: dict[str, Any], job_id: str, job: dict[str, Any]
) -> dict[str, Any] | None:
    report = s["reports"].get(job_id)
    if (
        not isinstance(report, dict)
        or report.get("status") != "signed"
        or report.get("service_only")
    ):
        return None
    draft_id = f"BRO-{job_id}"
    existing = s["drafts"].get(draft_id)
    if isinstance(existing, dict) and _trim(existing.get("status")) in {
        "issued",
        "sent",
    }:
        return existing
    pricing = _price_job(
        s,
        job_id,
        job,
        _trim(report.get("outcome")),
        _int(report.get("elapsed_min"), 60),
        dict(report.get("parts", {})),
    )
    reasons = _draft_reasons(s, job_id, job, report, pricing)
    return _upsert_draft(s, job_id, job, report, pricing, reasons)


def _start_replacement_quote(s: dict, job: dict, diagnosis: str) -> str:
    """The equipment price is unknown until sales prices the proposed replacement."""
    if not diagnosis:
        raise ValueError("Précisez le diagnostic du remplacement.")
    job_id = job["planif_id"]
    qid = f"REM-{job_id}"
    existing = s["quotes"].get(qid)
    if existing:
        if (
            existing["status"] == "draft"
            and existing["total"] is None
            and not existing["lines"]
        ):
            existing["diagnosis"] = diagnosis
        elif existing["diagnosis"] != diagnosis:
            s["alerts"][f"field:{job_id}:remplacement"] = (
                f"{job_id} · Diagnostic modifié. Vérifier le devis {qid} avant de poursuivre."
            )
        return qid
    s["quotes"][qid] = {
        "id": qid,
        "job_id": job_id,
        "client": job["client_ref"],
        "branch": _branch_name(job["agence"]),
        "equipment": job["equipement_id"],
        "kind": "remplacement",
        "diagnosis": diagnosis,
        "status": "draft",
        "lines": {},
        "total": None,
    }
    s["alerts"][f"field:{job_id}:remplacement"] = (
        f"{job_id} · Devis de remplacement {qid} à chiffrer avec le diagnostic."
    )
    return qid


def _ensure_report_quote(
    s: dict[str, Any],
    job_id: str,
    job: dict[str, Any],
    report: dict[str, Any],
    pricing: dict[str, Any],
) -> dict[str, Any] | None:
    outcome = _trim(report.get("outcome"))
    diagnosis = _quote_diagnosis(job, report)
    if (
        outcome in {"repare", "piece_manquante", "remplacement"}
        and pricing["needs_scope_quote"]
    ):
        kind = "piece_recue" if pricing["received_part_used"] else "hors_contrat"
        return _ensure_quote(
            s, job_id, job, kind, pricing["lines"], pricing["total"], diagnosis
        )
    return None


def _supply_task(s: dict, job: dict, ref: str, qty: int) -> dict:
    job_id = job["planif_id"]
    branch = _branch_name(job["agence"])
    item = _catalog().get(ref)
    sources: dict[str, int] = {}
    if item:
        for (tech, part), units in _van_stock().items():
            if (
                part == ref
                and (left := units - _stock_used(s["field_stock"], f"van:{tech}:{ref}"))
                > 0
            ):
                sources[f"Véhicule {tech}"] = left
        other = VENISSIEUX if branch == GENNEVILLIERS else GENNEVILLIERS
        for depot in (branch, other):
            units = _store_stock().get((depot, ref), 0)
            if units:
                sources[depot] = units
    missing = max(0, qty - sum(sources.values()))
    task = {
        "id": f"SUP-{job_id}",
        "job_id": job_id,
        "ref": ref,
        "qty": qty,
        "branch": branch,
        "sources": sources,
        "return_job_id": f"RET-{job_id}",
        "created_at": s["now"].isoformat(timespec="minutes"),
        "status": "a_identifier"
        if not item
        else "a_commander"
        if missing
        else "a_transferer",
    }
    if item and missing:
        task["purchase_qty"] = missing
        task["purchase_ht"] = missing * (_cents_from_euros(item["prix_achat_ht"]) or 0)
    return task


def _return_job(job: dict, ref: str = "") -> dict:
    job_id = job["planif_id"]
    return {
        **{
            key: job.get(key, "")
            for key in (
                "agence",
                "client_ref",
                "client_nom",
                "equipement_id",
                "priorite",
                "technicien",
                "competence",
                "machine_label",
            )
        },
        "planif_id": f"RET-{job_id}",
        "date_prevue": "",
        "creneau_prevu": "",
        "type": "revisite",
        "statut": "a_planifier",
        "phase": "planned",
        "piece_attendue": ref,
        "intervention_origine": job_id,
        "linked_from": job_id,
        "notes_dispatch": f"Retour lié à {job_id}.",
    }


@lru_cache(maxsize=1)
def _senior_trades() -> dict[str, str]:
    return {
        row["matricule"]: row["poste"]
        for row in read_csv("rh/salaries")
        if row["niveau_technique"] == "senior"
    }


def followup_slots(s: dict, job: dict) -> list[dict]:
    """Recheck real roster and travel feasibility on both display and confirmation."""
    job_id = job["planif_id"]
    request = s.get("reschedule_requests", {}).get(job_id)
    if (
        not request
        or request["status"] != "a_replanifier"
        or job.get("phase") != "signed"
    ):
        return []
    now = s["now"]
    deadline = request["deadline"]
    result: list[dict] = []
    trial = _return_job(job, request["ref"])
    if not trial["competence"]:
        site = {
            "branch": job["agence"],
            "id": job["client_ref"],
            "name": job["client_nom"],
        }
        trial["competence"] = booking._raw_job(
            trial["planif_id"],
            now.date(),
            "",
            site,
            job["equipement_id"],
            "depannage",
            job["priorite"],
            "",
        )["competence"]
    day = now.date()
    while day <= deadline.date():
        for slot in booking.SLOTS:
            start, end = booking._slot_bounds(day, slot)
            if start < now or end > deadline:
                continue
            trial.update(date_prevue=day.isoformat(), creneau_prevu=slot)
            candidates = dispatch.candidates(s, trial)
            if request["outcome"] == "a_revoir":
                trade = "frigoriste" if trial["competence"] == "froid" else "cuisine"
                candidates = [
                    c
                    for c in candidates
                    if c["tech"] != job["technicien"]
                    and trade in _senior_trades().get(c["tech"], "")
                ]
            if candidates:
                result.append(
                    {
                        "date": day.isoformat(),
                        "slot": slot,
                        "tech": candidates[0]["tech"],
                        "label": f"{booking._fr_date(day)} · {slot}",
                    }
                )
            if len(result) == 4:
                return result
        day += timedelta(days=1)
    return result


def _offer_slots(s: dict, job: dict, outcome: str, ref: str = "") -> None:
    job_id = job["planif_id"]
    contract, _, _ = _coverage(job, s["now"].date())
    deadline = booking._deadline_for(
        s["now"],
        job["priorite"],
        "depannage",
        contract["formule"] if contract else None,
    )
    request = {
        "id": f"RES-{job_id}",
        "job_id": job_id,
        "client": job["client_ref"],
        "branch": _branch_name(job["agence"]),
        "status": "a_replanifier",
        "attempted_at": s["now"].isoformat(timespec="minutes"),
        "deadline": deadline,
        "outcome": outcome,
        "ref": ref,
        "priority": job["priorite"],
    }
    s["reschedule_requests"][job_id] = request
    slots = followup_slots(s, job)
    if not slots:
        s["alerts"][f"field:{job_id}:slots"] = (
            f"{job_id} · Aucun créneau disponible dans le délai. Rappeler le client."
        )
        return
    if outcome == "a_revoir":
        s["field_followups"][job_id]["offered_to"] = slots[0]["tech"]
    message = "Pièce reçue. " if ref else ""
    labels = " / ".join(slot["label"] for slot in slots)
    _add_outbox(
        s,
        f"field:{job_id}:reschedule",
        f"{job_id} · {message}Choisissez votre prochain créneau : {labels}.",
    )


def _book_followup(s: dict, job: dict, f: dict) -> None:
    job_id = job["planif_id"]
    slot = next(
        (
            opt
            for opt in followup_slots(s, job)
            if opt["date"] == f.get("date") and opt["slot"] == f.get("slot")
        ),
        None,
    )
    if not slot:
        raise ValueError("Ce créneau n’est plus disponible.")
    request = s["reschedule_requests"][job_id]
    visit = _return_job(job, request["ref"])
    visit.update(
        date_prevue=slot["date"],
        creneau_prevu=slot["slot"],
        technicien=slot["tech"],
        statut="planifiee",
        deadline=request["deadline"],
    )
    s["jobs"][visit["planif_id"]] = visit
    request.update(status="planifiee", return_job_id=visit["planif_id"])
    _add_outbox(
        s,
        f"field:{job_id}:booked",
        f"{visit['planif_id']} · Visite confirmée le {slot['label']}.",
    )


def _finalize_report(
    s: dict[str, Any],
    job_id: str,
    job: dict[str, Any],
    report: dict[str, Any],
) -> None:
    now: datetime = s["now"]
    now_iso = now.isoformat(timespec="minutes")
    outcome = _trim(report.get("outcome"))
    report["updated_at"] = now_iso
    report["offline_pending"] = False
    tech_signed = bool(_trim(report.get("tech_signature")))
    if tech_signed and outcome == "repare":
        warranty.check(s, job, report, _equipment(job), _catalog())
    customer_signed = bool(_trim(report.get("customer_signature")))
    if tech_signed:
        report["tech_signed_at"] = report.get("tech_signed_at") or now_iso
    if customer_signed:
        report["customer_signed_at"] = report.get("customer_signed_at") or now_iso
    if tech_signed and (customer_signed or outcome == "client_absent"):
        s["alerts"].pop(f"field:{job_id}:signature", None)
    report["summary"] = _summary(job, report)

    if tech_signed:
        _add_outbox(
            s, f"field:{job_id}:outcome", f"{job_id} · {OUTCOMES[outcome]['label']}."
        )
    if not tech_signed or (outcome != "client_absent" and not customer_signed):
        report["status"] = "awaiting_signatures"
        missing = "technicien" if not tech_signed else "client"
        s["alerts"][f"field:{job_id}:signature"] = (
            f"Signature {missing} manquante pour {job_id} : facturation bloquée."
        )
        if tech_signed:
            _add_outbox(
                s,
                f"field:{job_id}:sign",
                f"{job_id} · Votre rapport est prêt à signer.",
            )
        if report.get("disputed"):
            _add_alert(
                s,
                f"field:{job_id}:dispute",
                f"Rapport {job_id} contesté par le client : à vérifier.",
            )
        return

    report["status"] = "signed"
    report["signed_at"] = now_iso
    job["phase"] = "signed"
    report["stock_moves"] = _consume_stock(s, job_id, job, report, now_iso)
    report["stock_done"] = True
    _release_reservation(s, job_id, job, set(report["parts"]))
    pricing = _price_job(
        s, job_id, job, outcome, report["elapsed_min"], report["parts"]
    )
    q = _ensure_report_quote(s, job_id, job, report, pricing)
    if q:
        report["quote_id"] = q["id"]
        pricing = _price_job(
            s, job_id, job, outcome, report["elapsed_min"], report["parts"]
        )
    if outcome == "a_revoir" or not pricing["total"]:
        report["service_only"] = True
        s["drafts"].pop(f"BRO-{job_id}", None)
    else:
        reasons = _draft_reasons(s, job_id, job, report, pricing)
        _upsert_draft(s, job_id, job, report, pricing, reasons)
    if report.get("disputed"):
        _add_alert(
            s,
            f"field:{job_id}:dispute",
            f"Rapport {job_id} contesté par le client : à vérifier.",
        )
    if outcome != "client_absent":
        _add_outbox(
            s, f"field:{job_id}:signed", f"{job_id} · Rapport d'intervention signé."
        )

    if outcome == "client_absent":
        _offer_slots(s, job, outcome)
    elif outcome == "piece_manquante":
        ref = report["missing_ref"]
        task = _supply_task(s, job, ref, report["missing_qty"])
        s["supply_tasks"][task["id"]] = task
        report.update(supply_task_id=task["id"], return_job_id=task["return_job_id"])
        s["jobs"][task["return_job_id"]] = _return_job(job, ref)
        _add_alert(
            s,
            f"field:{job_id}:piece",
            f"{job_id} · {ref or 'Référence à identifier'} · {task['id']} à traiter.",
        )
    elif outcome == "a_revoir":
        report["followup_id"] = f"FUP-{job_id}"
        s["field_followups"][job_id] = {
            "id": report["followup_id"],
            "job_id": job_id,
            "outcome": outcome,
            "reason": report["reason"] or report["note"],
            "assigned_role": "senior",
            "status": "ouvert",
            "created_at": now_iso,
        }
        _offer_slots(s, job, outcome)
        _add_alert(
            s,
            f"field:{job_id}:revoir",
            f"{job_id} · Reprise par un senior à confirmer.",
        )
    elif outcome == "remplacement":
        report["replacement_quote_id"] = _start_replacement_quote(
            s, job, report["diagnosis"]
        )
    _record_signed_version(report)
    job.pop("reservation", None)
    if outcome == "repare":
        warranty.check(s, job, report, _equipment(job), _catalog(), file=True)


def _labor_minutes(job: dict[str, Any]) -> int | None:
    start, end = job.get("labor_start"), job.get("labor_end")
    if not isinstance(start, datetime) or not isinstance(end, datetime):
        return None
    if end < start:
        raise ValueError("La fin d’intervention précède le début.")
    # Keep any started minute so 60 min 01 s correctly enters the third half hour.
    minutes, remainder = divmod(end - start, timedelta(minutes=1))
    return minutes + bool(remainder)


def _parse_report(
    job: dict[str, Any],
    f: dict[str, str],
    existing: dict[str, Any] | None,
) -> dict[str, Any]:
    raw_outcome = _trim(f.get("outcome"))
    if raw_outcome == "contre_visite":
        raw_outcome = _trim(f.get("subreason"))
        if raw_outcome not in {"piece_manquante", "a_revoir", "remplacement"}:
            raise ValueError("Indiquez le motif de la contre-visite.")
    if raw_outcome:
        outcome = OUTCOME_ALIASES.get(raw_outcome.lower(), raw_outcome)
        if outcome not in OUTCOMES:
            raise ValueError("Résultat d'intervention invalide.")
    elif existing and _trim(existing.get("outcome")):
        outcome = _trim(existing.get("outcome"))
    else:
        outcome = "repare"

    measured = _labor_minutes(job)
    corrected = None
    recording = f.get("action") in {
        "sign_technician",
        "sign_customer",
        "submit_report",
        "save_offline",
        "sync_offline",
    }
    if outcome == "client_absent":
        elapsed = 0
    elif measured is None:
        if recording:
            raise ValueError(
                "Enregistrez le début et la fin d’intervention avant de signer."
            )
        # A pre-work quote uses the one-hour minimum. It is never a service record.
        elapsed = _parse_minutes(f.get("elapsed_min") or "60")
    else:
        previous = existing.get("corrected_min") if existing else None
        elapsed = previous if previous is not None else measured
        if _trim(f.get("elapsed_min")):
            elapsed = _parse_minutes(f["elapsed_min"])
        if elapsed < 1 and recording:
            raise ValueError(
                "La durée est nulle. Corrigez et confirmez le temps sur place."
            )
        if elapsed != measured:
            if elapsed != previous and (
                f.get("action") == "sign_customer"
                or not _truthy(f.get("confirm_elapsed"))
            ):
                raise ValueError(
                    f"Chronomètre : {measured} min. Confirmez la correction de durée."
                )
            corrected = elapsed

    if outcome != "repare":
        parts: dict[str, int] = {}
    elif _form_has_parts(f):
        parts = _parse_parts_from_form(f)
    elif existing:
        parts = {
            ref: _int(qty)
            for ref, qty in dict(existing.get("parts", {})).items()
            if _int(qty) > 0
        }
    else:
        # A proposed quantity is useful for quoting but is not proof of installation.
        parts = (
            _default_parts(job)
            if f.get("action")
            in {
                None,
                "prepare_quote",
                "prepare_part_quote",
                "prepare_replacement_quote",
            }
            else {}
        )

    def pick(key: str, default: str = "") -> str:
        if key in f:
            return _trim(f.get(key))
        if existing and key in existing:
            value = existing.get(key)
            return str(value) if value is not None else default
        return default

    tech_signature = pick("tech_signature")
    customer_signature = pick("customer_signature")
    if "disputed" in f:
        disputed = _truthy(f.get("disputed"))
    else:
        disputed = bool(existing.get("disputed")) if existing else False
    note = pick("note")
    photo = pick("photo")
    missing_ref = pick("missing_ref").upper()
    reason = pick("reason")
    diagnosis = pick("diagnosis") or reason
    missing_qty = _int(existing.get("missing_qty"), 1) if existing else 1
    if "missing_qty" in f and _trim(f.get("missing_qty")):
        try:
            missing_qty = int(_trim(f.get("missing_qty")))
        except ValueError as exc:
            raise ValueError("Quantité manquante invalide.") from exc
        if missing_qty < 1:
            raise ValueError("Quantité manquante invalide.")

    if outcome == "a_revoir" and not (reason or note):
        raise ValueError("Indiquez le motif à revoir.")
    if outcome == "remplacement" and not diagnosis:
        raise ValueError("Précisez le diagnostic du remplacement.")

    report: dict[str, Any] = {
        "job_id": _trim(job.get("planif_id")),
        "version": _int(existing.get("version"), 1) if existing else 1,
        "status": _trim(existing.get("status")) if existing else "draft",
        "outcome": outcome,
        "elapsed_min": elapsed,
        "measured_min": measured,
        "corrected_min": corrected,
        "labor_start": job.get("labor_start"),
        "labor_end": job.get("labor_end"),
        "parts": parts,
        "note": note,
        "photo": photo,
        "nameplate": pick("nameplate")
        if "evidence_form" not in f
        else _trim(f.get("nameplate")),
        "retained": pick("retained")
        if "evidence_form" not in f
        else _trim(f.get("retained")),
        "missing_ref": missing_ref,
        "missing_qty": missing_qty,
        "reason": reason,
        "diagnosis": diagnosis,
        "tech_signature": tech_signature,
        "customer_signature": customer_signature,
        "disputed": disputed,
    }
    if existing:
        report["versions"] = existing.get("versions", [])
        changed = any(
            report[key] != existing.get(key)
            for key in (
                "outcome",
                "elapsed_min",
                "parts",
                "note",
                "photo",
                "nameplate",
                "retained",
                "missing_ref",
                "missing_qty",
                "reason",
                "diagnosis",
                "disputed",
            )
        )
        for role in ("tech", "customer"):
            signature = role + "_signature"
            timestamp = role + "_signed_at"
            if changed and existing.get(signature):
                if f.get("action") == "sign_customer":
                    raise ValueError(
                        "Rapport modifié : la signature du technicien doit être renouvelée."
                    )
                report[signature] = ""
            elif existing.get(signature) == report[signature]:
                report[timestamp] = existing.get(timestamp, "")
    return report


def _differs_from_signed(
    report: dict[str, Any], parsed: dict[str, Any], f: dict[str, str]
) -> bool:
    keys_present: list[str] = [
        key
        for key in (
            "outcome",
            "elapsed_min",
            "note",
            "photo",
            "nameplate",
            "retained",
            "missing_ref",
            "missing_qty",
            "reason",
            "diagnosis",
            "tech_signature",
            "customer_signature",
            "disputed",
        )
        if key in f
    ]
    if _form_has_parts(f):
        keys_present.append("parts")
    for key in keys_present:
        if key == "outcome":
            if parsed[key] != report.get(key):
                return True
        elif key == "elapsed_min":
            if _int(parsed[key]) != _int(report.get(key)):
                return True
        elif key == "disputed":
            if bool(parsed[key]) != bool(report.get(key)):
                return True
        elif parsed[key] != report.get(key):
            return True
    return False


def _arrived_required(job: dict[str, Any], report: dict[str, Any] | None) -> None:
    phase = _trim(job.get("phase"))
    if (
        report
        and _trim(report.get("status"))
        in {"submitted", "awaiting_signatures", "offline"}
        and phase == "arrived"
    ):
        return
    if phase != "arrived":
        raise ValueError(
            "L'intervention doit d'abord être marquée sur place avant le rapport."
        )


def _append_reasons(draft: dict[str, Any], reason: str) -> None:
    current = _trim(draft.get("reason"))
    if reason not in current:
        draft["reason"] = "; ".join(part for part in (current, reason) if part)
    if draft.get("status") == "ready":
        draft["status"] = "review"


def _report_for_pricing(
    job_id: str,
    job: dict[str, Any],
    f: dict[str, str],
    existing: dict[str, Any] | None,
) -> dict[str, Any]:
    parsed = _parse_report(job, f, existing)
    parsed["job_id"] = job_id
    return parsed


def _report_view(report: dict[str, Any] | None) -> dict[str, Any] | None:
    if not report:
        return None
    view = dict(report)
    view["versions"] = list(report.get("versions", []))
    view["part_rows"] = [
        {
            "ref": ref,
            "qty": _int(qty),
            "label": _trim(_catalog().get(ref, {}).get("libelle")) or ref,
        }
        for ref, qty in sorted(dict(report.get("parts", {})).items())
        if _int(qty) > 0
    ]
    view["status_label"] = {
        "draft": "Brouillon",
        "offline": "Hors ligne, à synchroniser",
        "awaiting_signatures": "En attente de signature",
        "submitted": "Transmis",
        "signed": "Signé",
    }.get(_trim(report.get("status")), _trim(report.get("status")))
    view["outcome_label"] = OUTCOMES.get(_trim(report.get("outcome")), {}).get(
        "label", _trim(report.get("outcome"))
    )
    return view


def _job_links(s: dict[str, Any], selected: str) -> list[dict[str, str]]:
    jobs = s.get("jobs", {})
    if not isinstance(jobs, dict):
        return []
    selected_job = jobs.get(selected, {})
    tech = _trim(selected_job.get("technicien"))
    links: list[dict[str, str]] = []
    rows = [
        (job_id, row)
        for job_id, row in jobs.items()
        if isinstance(row, dict)
        and _trim(row.get("technicien")) == tech
        and not job_id.startswith("RET-")
    ]
    rows.sort(
        key=lambda item: (
            _trim(item[1].get("date_prevue")),
            _trim(item[1].get("creneau_prevu")),
            item[0],
        )
    )
    for job_id, row in rows[:12]:
        links.append(
            {
                "id": job_id,
                "label": f"{row.get('client_nom', '')} — {_trim(row.get('date_prevue'))[5:]} {row.get('creneau_prevu', '')}",
                "selected": "1" if job_id == selected else "",
            }
        )
    if selected not in {link["id"] for link in links}:
        links.insert(
            0,
            {
                "id": selected,
                "label": f"{selected_job.get('client_nom', selected)}",
                "selected": "1",
            },
        )
    return links


def context(s: dict, args: dict) -> dict:
    """Construit le contexte de l'écran terrain sans modifier le dossier."""
    _ensure_state(s)
    requested_job = _trim(args.get("job")) if isinstance(args, dict) else ""
    job_id, job = _get_job(s, requested_job or None)
    day = _service_day(s, job)
    report = s["reports"].get(job_id)
    report = report if isinstance(report, dict) else None
    phase = _trim(job.get("phase")) or "planned"
    if report and report.get("status") == "signed":
        phase = "signed"

    preview_report = report
    if preview_report is None:
        preview_report = _parse_report(job, {}, None)
    outcome = _trim(preview_report.get("outcome")) or "repare"
    elapsed = _int(preview_report.get("elapsed_min"), 60)
    parts = dict(preview_report.get("parts", {}))
    pricing = _price_job(s, job_id, job, outcome, elapsed, parts)
    reasons = _draft_reasons(s, job_id, job, preview_report, pricing)
    contract = pricing.get("contract")
    equipment = _equipment(job)
    reserved_ref = _trim(job.get("piece_attendue")).upper()
    reserved = _availability(s, job, reserved_ref) if reserved_ref else None
    quote = _current_quote(s, job_id, job)
    quote_public = _public_quote(quote)
    q_needed = bool(pricing["needs_scope_quote"])
    q_current = _quote_current_version(quote) if quote else {}
    quote_pending = bool(quote and q_current.get("status") == "pending")
    if (
        quote
        and q_current.get("status") == "approved"
        and quote.get("kind") in {"piece_recue", "hors_contrat"}
    ):
        q_needed = False
    if not quote and q_needed and phase in {"arrived", "signed"}:
        quote_preview = {
            "kind": "piece_recue" if pricing["received_part_used"] else "hors_contrat",
            "kind_label": "",
            "lines": pricing["lines"],
            "total": pricing["total"],
            "total_label": _eur(pricing["total"]),
            "line_rows": [
                {"label": label, "amount": amount, "amount_label": _eur(amount)}
                for label, amount in pricing["lines"].items()
            ],
        }
        quote_preview["kind_label"] = QUOTE_KIND_LABELS.get(quote_preview["kind"], "")
    else:
        quote_preview = None

    draft = s["drafts"].get(f"BRO-{job_id}")
    draft = draft if isinstance(draft, dict) else None
    draft_view = None
    if draft:
        draft_view = dict(draft)
        draft_view["line_rows"] = [
            {"label": label, "amount": amount, "amount_label": _eur(amount)}
            for label, amount in dict(draft.get("lines", {})).items()
        ]
        draft_view["total_label"] = _eur(_int(draft.get("total")))
        draft_view["status_label"] = DRAFT_STATUS_LABELS.get(
            _trim(draft.get("status")), _trim(draft.get("status"))
        )

    quote_view = dict(quote_public) if quote_public else None
    if quote_view:
        quote_view["line_rows"] = [
            {"label": label, "amount": amount, "amount_label": _eur(amount)}
            for label, amount in quote_view["lines"].items()
        ]

    calc_rows = []
    for item in pricing["calc"]:
        amount = item["amount"]
        calc_rows.append(
            {
                "label": item["label"],
                "amount": amount,
                "amount_label": "" if amount is None else _eur(int(amount)),
                "source": item["source"],
            }
        )
    line_rows = [
        {"label": label, "amount": amount, "amount_label": _eur(amount)}
        for label, amount in pricing["lines"].items()
    ]
    stock_moves = [
        move
        for move in s.get("field_stock", {}).values()
        if isinstance(move, dict) and move.get("job_id") == job_id
    ]
    supply_task = s.get("supply_tasks", {}).get(f"SUP-{job_id}")
    return_job = s["jobs"].get(f"RET-{job_id}") if job_id else None
    followup = s.get("field_followups", {}).get(job_id)
    reschedule = s.get("reschedule_requests", {}).get(job_id)
    machine = equipment or {}
    brand = machine.get("marque", "")
    start = _parse_day(machine.get("date_mise_en_service"))
    years = warranty.YEARS.get(brand, 0)
    check_warranty = (
        bool(years)
        and machine.get("client_ref") == job.get("client_ref")
        and day <= s["now"].date() <= day + timedelta(days=60)
        and (
            not start
            or start <= day
            and (day.year, day.month, day.day)
            < (start.year + years, start.month, start.day)
        )
    )
    catalog_parts = [
        {
            "ref": ref,
            "label": row.get("libelle", ""),
            "warranty": check_warranty
            and row.get("marque") == brand
            and row.get("famille") not in warranty.CONSUMABLES,
            "price": _cents_from_euros(row.get("prix_vente_ht")) or 0,
        }
        for ref, row in sorted(_catalog().items())
    ]
    default_parts = report.get("parts") if report else _default_parts(job)
    if not isinstance(default_parts, dict):
        default_parts = {}
    reserved_qty = _int(default_parts.get(reserved_ref), 0) if reserved_ref else 0
    extra_rows = [
        {"ref": ref, "qty": qty}
        for ref, qty in sorted(default_parts.items())
        if ref != reserved_ref and qty
    ]
    extra_rows.extend([{"ref": "", "qty": ""}, {"ref": "", "qty": ""}])
    signature_ready = bool(
        report
        and _trim(report.get("tech_signature"))
        and _trim(report.get("customer_signature"))
    )
    is_signed = bool(report and report.get("status") == "signed")
    can_report = phase == "arrived" and not is_signed
    return {
        "job": job,
        "job_id": job_id,
        "default_job_id": _default_job_id(s),
        "job_links": _job_links(s, job_id),
        "client_name": _trim(job.get("client_nom")),
        "client_ref": _trim(job.get("client_ref")),
        "technicien": _trim(job.get("technicien")),
        "agence": _trim(job.get("agence")),
        "branch": pricing["branch"],
        "branch_label": "Lyon" if pricing["branch"] == VENISSIEUX else "Paris",
        "zone": pricing["zone"],
        "phase": phase,
        "phase_label": PHASE_LABELS.get(phase, phase),
        "is_arrived": phase in {"arrived", "signed"},
        "can_report": can_report,
        "is_signed": is_signed,
        "report": _report_view(report),
        "outcomes": [
            {"value": "repare", "label": "Résolu"},
            {"value": "contre_visite", "label": "Contre-visite"},
            {"value": "client_absent", "label": "Client absent"},
        ],
        "subreasons": [
            {"value": key, **OUTCOMES[key]}
            for key in ("piece_manquante", "a_revoir", "remplacement")
        ],
        "equipment": equipment,
        "equipment_label": _equipment_label(job),
        "contract": contract,
        "contract_label": (
            f"{contract['contrat_id']} — {contract['formule']} actif"
            if contract
            else (
                "Hors contrat"
                if pricing["formule"] == "Hors contrat"
                else pricing["formule"]
            )
        ),
        "coverage_label": pricing["formule"],
        "is_return": pricing["is_return"],
        "reserved_ref": reserved_ref,
        "reserved_part": reserved,
        "reserved_qty": reserved_qty,
        "reserved_selected": bool(reserved_qty > 0),
        "catalog_parts": catalog_parts,
        "extra_rows": extra_rows,
        "default_outcome": outcome
        if outcome in {"repare", "client_absent"}
        else "contre_visite",
        "default_subreason": outcome,
        "default_elapsed": elapsed,
        "measured_min": _labor_minutes(job),
        "default_note": _trim(report.get("note")) if report else "",
        "default_photo": _trim(report.get("photo")) if report else "",
        "default_reason": _trim(report.get("reason")) if report else "",
        "default_diagnosis": _trim(report.get("diagnosis")) if report else "",
        "default_missing_ref": _trim(report.get("missing_ref"))
        if report
        else reserved_ref,
        "default_tech_signature": _trim(report.get("tech_signature")) if report else "",
        "default_customer_signature": _trim(report.get("customer_signature"))
        if report
        else "",
        "default_disputed": bool(report.get("disputed")) if report else False,
        "signature_ready": signature_ready,
        "pricing": pricing,
        "calc_rows": calc_rows,
        "line_rows": line_rows,
        "preview_total": pricing["total"],
        "preview_total_label": _eur(pricing["total"]),
        "reasons": reasons,
        "draft": draft_view,
        "draft_status_label": draft_view["status_label"] if draft_view else "",
        "quote": quote_view,
        "quote_code": quote_view["code"] if quote_view else "",
        "quote_pending": quote_pending,
        "quote_needed": q_needed and not quote_pending,
        "quote_preview": quote_preview,
        "quote_replacement": outcome == "remplacement",
        "quote_history": quote_view["history"] if quote_view else [],
        "stock_moves": stock_moves,
        "supply_task": supply_task if isinstance(supply_task, dict) else None,
        "return_job": return_job if isinstance(return_job, dict) else None,
        "followup": followup if isinstance(followup, dict) else None,
        "reschedule": reschedule if isinstance(reschedule, dict) else None,
        "followup_slots": followup_slots(s, job),
        "service_day_label": _day_label(day),
        "arrived_label": _day_label(job["arrived"].date())
        if isinstance(job.get("arrived"), datetime)
        else "",
        "signed_versions": report.get("versions", []) if report else [],
        "draft_deadline_label": _day_label(day),
        "outbox_messages": [
            text
            for text in s["outbox"].values()
            if job_id in text or _trim(job.get("client_nom")) in text
        ],
    }


def handle(s: dict, f: dict) -> None:
    """Applique une action POST de l'écran terrain."""
    _ensure_state(s)
    action = _trim(f.get("action")) if isinstance(f, dict) else ""
    if not action:
        raise ValueError("Action manquante.")
    if f.get("job") and f["job"] not in s["jobs"]:
        raise ValueError("Intervention introuvable.")
    job_id, job = _get_job(s, _trim(f.get("job")) or None)
    if job.get("phase") == "cancelled" or job.get("statut") == "a_planifier":
        raise ValueError("Intervention annulée ou à planifier.")
    if f.get("tech") and f["tech"] != job["technicien"]:
        raise ValueError("Seul le technicien affecté peut agir.")
    now: datetime = s["now"]
    now_iso = now.isoformat(timespec="minutes")

    if action in {"start_labor", "end_labor"}:
        if job.get("phase") != "arrived" or (
            job_id in s["reports"] and s["reports"][job_id].get("status") != "draft"
        ):
            raise ValueError(
                "Le chronomètre est disponible à l’arrivée, avant le rapport."
            )
        if action == "start_labor":
            if job.get("labor_start"):
                raise ValueError("L’intervention a déjà commencé.")
            job["labor_start"] = now
            message = "Début d’intervention"
        else:
            if not job.get("labor_start") or job.get("labor_end"):
                raise ValueError("Aucune intervention en cours.")
            job["labor_end"] = now
            if job_id in s["reports"]:
                s["reports"][job_id].update(
                    labor_start=job["labor_start"],
                    labor_end=now,
                    measured_min=_labor_minutes(job),
                    elapsed_min=_labor_minutes(job),
                    corrected_min=None,
                )
            message = "Fin d’intervention"
        _add_outbox(
            s, f"field:{job_id}:{action}", f"{job_id} · {message} à {now:%H h %M}."
        )
        return

    if action == "approve_purchase":
        task = s["supply_tasks"].get(f"SUP-{job_id}")
        if not task or job.get("phase") != "signed" or task["status"] != "a_commander":
            raise ValueError("Aucun achat à valider.")
        try:
            expected = date.fromisoformat(f.get("expected", ""))
        except ValueError as exc:
            raise ValueError("Indiquez la date de livraison prévue.") from exc
        if expected < now.date():
            raise ValueError("La livraison prévue doit être à venir.")
        task.update(status="commandee", expected=expected, approved_at=now_iso)
        _add_outbox(
            s,
            f"field:{job_id}:order",
            f"{job_id} · Pièce commandée · Livraison prévue le {expected:%d/%m/%Y}.",
        )
        return

    if action == "receive_part":
        task = s["supply_tasks"].get(f"SUP-{job_id}")
        if not task or job.get("phase") != "signed":
            raise ValueError("Aucune pièce attendue.")
        if (
            task["status"] == "recue"
            or s["reschedule_requests"].get(job_id, {}).get("status") == "planifiee"
        ):
            return
        if task["status"] == "a_commander":
            raise ValueError("Validez la demande d’achat avant réception.")
        ref = _trim(f.get("missing_ref") or task["ref"]).upper()
        if ref not in _catalog() or (
            task["status"] != "a_identifier" and ref != task["ref"]
        ):
            raise ValueError("Confirmez la référence reçue dans le catalogue.")
        task.update(status="recue", ref=ref, received_at=now_iso)
        s["jobs"][task["return_job_id"]]["piece_attendue"] = ref
        s["alerts"].pop(f"field:{job_id}:piece", None)
        _offer_slots(s, job, "piece_manquante", ref)
        return

    if action == "book_followup":
        _book_followup(s, job, f)
        return

    if (
        job.get("labor_start")
        and not job.get("labor_end")
        and action
        in {"submit_report", "sign_technician", "save_offline", "sign_customer"}
    ):
        raise ValueError("Terminez l’intervention avant de signer le rapport.")

    if action == "arrive":
        if _trim(job.get("phase")) == "signed":
            return
        if job.get("statut") == "en_attente_piece" and not job.get("picked"):
            raise ValueError("Confirmez le retrait de la pièce.")
        job.pop("fix", None)
        job.pop("offer", None)
        job["phase"] = "arrived"
        if not isinstance(job.get("arrived"), datetime):
            job["arrived"] = now
        return

    if action == "reopen_report":
        report = s["reports"].get(job_id)
        if not isinstance(report, dict):
            raise ValueError("Aucun rapport signé à corriger.")
        if report.get("status") != "signed":
            raise ValueError("Le rapport n'est pas encore signé.")
        if s["drafts"].get(f"BRO-{job_id}", {}).get("status") in {"issued", "sent"}:
            raise ValueError("Facture déjà émise : contactez le service financier.")
        if s["reschedule_requests"].get(job_id, {}).get("status") == "planifiee":
            raise ValueError(
                "Le retour est déjà planifié. Contactez le planning avant de corriger."
            )
        warranty.withdraw(s, job_id)
        s["reschedule_requests"].pop(job_id, None)
        s["supply_tasks"].pop(f"SUP-{job_id}", None)
        s["field_followups"].pop(job_id, None)
        s["jobs"].pop(f"RET-{job_id}", None)
        s["quotes"].pop(f"REM-{job_id}", None)
        for key in ("slots", "piece", "revoir", "remplacement"):
            s["alerts"].pop(f"field:{job_id}:{key}", None)
        for key in ("reschedule", "outcome", "sign", "signed"):
            s["outbox"].pop(f"field:{job_id}:{key}", None)
        _record_signed_version(report)
        report["version"] = _int(report.get("version"), 1) + 1
        report["status"] = "draft"
        report["tech_signature"] = ""
        report["customer_signature"] = ""
        report["tech_signed_at"] = ""
        report["customer_signed_at"] = ""
        report["signed_at"] = ""
        report["summary"] = ""
        report["corrected_from"] = report["version"] - 1
        report["offline_pending"] = False
        job["phase"] = "arrived"
        draft = s["drafts"].get(f"BRO-{job_id}")
        if isinstance(draft, dict) and _trim(draft.get("status")) in {
            "ready",
            "review",
        }:
            _append_reasons(draft, "Rapport corrigé : nouvelles signatures requises")
        return

    if action == "approve_quote" or action == "decline_quote":
        quote = _find_quote(s, job_id, job, f)
        if not quote:
            raise ValueError("Aucun devis à valider.")
        current = _quote_current_version(quote)
        code = _trim(f.get("code"))
        if not code:
            raise ValueError("Saisissez le code acheteur.")
        if current.get("code") != code:
            for version in quote.get("versions", [])[:-1]:
                if version.get("code") == code:
                    raise ValueError("Code expiré : version antérieure du devis.")
            raise ValueError("Code acheteur invalide.")
        if action == "approve_quote" and current.get("status") == "approved":
            # Acknowledge the same decision only. Never apply the price a second time.
            return
        if current.get("code_used") or current.get("status") in {
            "approved",
            "declined",
        }:
            raise ValueError("Code déjà utilisé.")
        if current.get("status") != "pending":
            raise ValueError("Ce devis n'est plus en attente.")
        if action == "approve_quote":
            current["status"] = "approved"
            current["code_used"] = True
            current["decided_at"] = now_iso
            _sync_quote_mirror(quote)
            job["approved"] = True
            if job.get("type") != "devis":
                job["quote_id"] = f"{quote['id']}:v{current['version']}"
            job["price"] = {
                "lines": dict(current["lines"]),
                "total": int(current["total"]),
                "total_cents": int(current["total"]),
                "quote_id": quote["id"],
                "version": current["version"],
                "kind": quote.get("kind", ""),
            }
            _refresh_draft(s, job_id, job)
        else:
            current["status"] = "declined"
            current["code_used"] = True
            current["decided_at"] = now_iso
            _sync_quote_mirror(quote)
            job["approved"] = False
            if job.get("type") != "devis":
                job["quote_id"] = f"{quote['id']}:v{current['version']}"
            job.pop("price", None)
            draft = _refresh_draft(s, job_id, job)
            if isinstance(draft, dict):
                _append_reasons(draft, "Devis refusé par le client")
        return

    if action in {"revise_quote", "new_quote_version"}:
        quote = _find_quote(s, job_id, job, f)
        if not quote:
            raise ValueError("Aucun devis à réviser.")
        current = _quote_current_version(quote)
        diagnosis = (
            _trim(f.get("diagnosis"))
            or _trim(f.get("reason"))
            or _trim(quote.get("diagnosis"))
        )
        _new_quote_version(
            s,
            job_id,
            job,
            _trim(quote.get("kind")),
            dict(current.get("lines", {})),
            _int(current.get("total")),
            diagnosis,
        )
        draft = _refresh_draft(s, job_id, job)
        if isinstance(draft, dict):
            _append_reasons(draft, "Nouvelle version du devis à valider")
        return

    if action == "request_quote_code":
        quote = _find_quote(s, job_id, job, f)
        if not quote:
            raise ValueError("Aucun devis en attente.")
        current = _quote_current_version(quote)
        if current.get("status") != "pending" or current.get("code_used"):
            raise ValueError("Ce devis n'est plus en attente.")
        _add_outbox(
            s,
            f"devis:{quote['id']}:v{current['version']}:code",
            f"Devis {quote['id']} version {current['version']} ({QUOTE_KIND_LABELS.get(_trim(quote.get('kind')), '')}) : code acheteur {current['code']}.",
        )
        return

    if action in {"prepare_quote", "prepare_part_quote", "prepare_replacement_quote"}:
        if _trim(job.get("phase")) not in {"arrived", "signed"}:
            raise ValueError(
                "L'intervention doit d'abord être marquée sur place avant le devis."
            )
        existing = s["reports"].get(job_id)
        existing = existing if isinstance(existing, dict) else None
        base = _report_for_pricing(job_id, job, f, existing)
        if action == "prepare_replacement_quote":
            _start_replacement_quote(s, job, _trim(base.get("diagnosis")))
            return
        outcome = _trim(base.get("outcome")) or "repare"
        pricing = _price_job(
            s,
            job_id,
            job,
            outcome,
            _int(base.get("elapsed_min"), 60),
            dict(base.get("parts", {})),
        )
        kind = "piece_recue" if pricing["received_part_used"] else "hors_contrat"
        if pricing["total"] <= 0:
            raise ValueError("Aucun montant à faire valider.")
        if isinstance(existing, dict) and _trim(existing.get("status")) == "signed":
            report_for_quote: dict[str, Any] = existing
        else:
            report_for_quote = base
            report_for_quote["outcome"] = outcome
            if job.get("labor_end") and (_form_has_parts(f) or "elapsed_min" in f):
                # The technician is editing the quote, not signing the installation.
                report_for_quote.update(
                    status="draft", tech_signature="", customer_signature=""
                )
                s["reports"][job_id] = report_for_quote
        _ensure_quote(
            s,
            job_id,
            job,
            kind,
            pricing["lines"],
            pricing["total"],
            _quote_diagnosis(job, report_for_quote),
        )
        _refresh_draft(s, job_id, job)
        return

    if action == "save_offline":
        if "version" in f and str(s.get("version")) != str(f["version"]):
            raise ValueError(
                "Le dossier a changé. Comparez le brouillon avant de le reprendre."
            )
        existing = s["reports"].get(job_id)
        existing = existing if isinstance(existing, dict) else None
        if existing and existing.get("status") in {
            "signed",
            "awaiting_signatures",
            "submitted",
        }:
            raise ValueError(
                "Le rapport a déjà été transmis. Le brouillon reste sur cet appareil."
            )
        _arrived_required(job, existing)
        parsed = _parse_report(job, f, existing)
        parsed["job_id"] = job_id
        parsed["status"] = "offline"
        parsed["offline_pending"] = True
        parsed["offline_id"] = _trim(f.get("offline_id"))
        parsed["offline_form"] = {
            key: copy.deepcopy(parsed.get(key))
            for key in (
                "outcome",
                "elapsed_min",
                "parts",
                "note",
                "photo",
                "nameplate",
                "retained",
                "missing_ref",
                "missing_qty",
                "reason",
                "diagnosis",
                "tech_signature",
                "customer_signature",
                "disputed",
            )
        }
        parsed["updated_at"] = now_iso
        s["reports"][job_id] = parsed
        return

    if action == "sync_offline":
        existing = s["reports"].get(job_id)
        if not isinstance(existing, dict):
            raise ValueError("Aucun brouillon hors ligne à synchroniser.")
        if existing.get("status") == "signed":
            return
        if existing.get("status") != "offline" and not existing.get("offline_pending"):
            raise ValueError("Aucun brouillon hors ligne à synchroniser.")
        if existing.get("incomplete_reading"):
            raise ValueError("Complétez le relevé de fluide avant de signer.")
        offline_form = existing.get("offline_form", {})
        merged: dict[str, str] = {
            "action": "sync_offline",
            "outcome": _trim(offline_form.get("outcome")),
        }
        merged["elapsed_min"] = str(offline_form.get("elapsed_min", 60))
        merged["note"] = _trim(offline_form.get("note"))
        merged["photo"] = _trim(offline_form.get("photo"))
        for key in ("nameplate", "retained"):
            merged[key] = _trim(offline_form.get(key))
        merged["missing_ref"] = _trim(offline_form.get("missing_ref"))
        merged["missing_qty"] = str(offline_form.get("missing_qty", 1))
        merged["reason"] = _trim(offline_form.get("reason"))
        merged["diagnosis"] = _trim(offline_form.get("diagnosis"))
        merged["tech_signature"] = _trim(offline_form.get("tech_signature"))
        merged["customer_signature"] = _trim(offline_form.get("customer_signature"))
        merged["disputed"] = "1" if offline_form.get("disputed") else ""
        if not _form_has_parts(f):
            for ref, qty in dict(offline_form.get("parts", {})).items():
                merged[f"qty_{ref}"] = str(_int(qty))
        # Les champs explicitement fournis au moment de la synchronisation priment.
        for key, value in f.items():
            if key not in {"action", "job"}:
                merged[key] = value
        parsed = _parse_report(job, merged, existing)
        parsed["job_id"] = job_id
        parsed["status"] = "draft"
        parsed["offline_pending"] = False
        s["reports"][job_id] = parsed
        _finalize_report(s, job_id, job, parsed)
        return

    if action not in {"submit_report", "sign_technician", "sign_customer"}:
        raise ValueError("Action inconnue.")

    existing = s["reports"].get(job_id)
    existing = existing if isinstance(existing, dict) else None
    if existing and existing.get("status") == "signed":
        parsed_cmp = _parse_report(job, f, existing)
        if not _differs_from_signed(existing, parsed_cmp, f):
            return
        raise ValueError("Rapport signé immuable : rouvrez-le pour le corriger.")

    _arrived_required(job, existing)
    if action == "sign_customer":
        if not existing:
            raise ValueError("Enregistrez d'abord le rapport technicien.")
        if not _trim(existing.get("tech_signature")):
            raise ValueError(
                "La signature du technicien est requise avant celle du client."
            )
        signature = _trim(f.get("customer_signature"))
        if not signature:
            raise ValueError("Saisissez la signature du client.")
        parsed = _parse_report(job, f, existing)
        parsed["tech_signature"] = _trim(existing.get("tech_signature"))
        parsed["customer_signature"] = signature
        parsed["customer_signed_at"] = now_iso
        parsed["status"] = "draft"
        parsed["job_id"] = job_id
        s["reports"][job_id] = parsed
        _finalize_report(s, job_id, job, parsed)
        return

    parsed = _parse_report(job, f, existing)
    parsed["job_id"] = job_id
    if action == "sign_technician":
        signature = _trim(f.get("tech_signature"))
        if not signature:
            raise ValueError("Saisissez la signature du technicien.")
        parsed["tech_signature"] = signature
        parsed["tech_signed_at"] = now_iso
    elif _trim(parsed.get("tech_signature")) and not (
        existing and _trim(existing.get("tech_signed_at"))
    ):
        parsed["tech_signed_at"] = now_iso
    if _trim(parsed.get("customer_signature")) and not (
        existing and _trim(existing.get("customer_signed_at"))
    ):
        parsed["customer_signed_at"] = now_iso
    parsed["status"] = "draft"
    parsed["offline_pending"] = False
    s["reports"][job_id] = parsed
    _finalize_report(s, job_id, job, parsed)
