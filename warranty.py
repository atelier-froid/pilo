"""Validate technician evidence and stage simulated manufacturer claims per visit."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import cache

from evidence import parse_day, read_csv
from messages import Alert

YEARS = {
    "Polarys": 2,
    "Glacéo": 2,
    "Vulcane": 2,
    "Inoxa": 1,
    "Kalda": 1,
    "Thermaline": 1,
    "Frigonord": 1,
}
CONSUMABLES = {"FLUID", "FILTR", "JOINT", "SONDE", "THERM", "CONTA", "CONDO"}
SERIAL = {"Frigonord", "Thermaline"}
MANUAL = {
    "Polarys": "Dépôt manuel sur le portail",
    "Inoxa": "Accès au portail distributeur à rétablir",
    "Vulcane": "Retour de la pièce défectueuse à confirmer",
}


@cache
def _filed() -> set[tuple[str, str]]:
    return {
        (r["intervention_id"], r["ref_piece"])
        for r in read_csv("stock/garanties_constructeur")
    }


def _date(value: str) -> date | None:
    try:
        return parse_day(value) if value else None
    except ValueError:
        return None


def check(
    s: dict,
    job: dict,
    report: dict,
    machine: dict | None,
    catalog: dict,
    *,
    file: bool = False,
) -> None:
    """The first pass checks evidence without creating a ticket or sending a claim."""
    if report.get("outcome") != "repare" or not report.get("parts"):
        return
    key = job["planif_id"]
    today = s["now"].date()
    arrived = job.get("arrived")
    day = (
        arrived.date()
        if isinstance(arrived, datetime)
        else _date(job.get("date_prevue", "")) or today
    )
    deadline = day + timedelta(days=60)
    if day > today or today > deadline:
        return
    machine = machine or {}
    matched = bool(
        job.get("client_ref")
        and job["client_ref"] == machine.get("client_ref")
        and job.get("equipement_id")
        and job["equipement_id"] == machine.get("equipement_id")
    )
    start = _date(machine.get("date_mise_en_service", "")) if matched else None
    serial = (machine.get("numero_serie") or "").strip() if matched else ""
    photo = (report.get("nameplate") or "").strip()
    staged: dict[str, dict] = {}
    for ref, count in report["parts"].items():
        part = catalog.get(ref, {})
        brand = part.get("marque", "")
        identity = f"{key}:{ref}"
        if (
            count < 1
            or brand not in YEARS
            or part.get("famille") in CONSUMABLES
            or (key, ref) in _filed()
            or identity in s.get("live_claims", {})
        ):
            continue
        if matched and machine.get("marque") != brand:
            continue
        if start and (
            day < start
            or (day.year, day.month, day.day)
            >= (start.year + YEARS[brand], start.month, start.day)
        ):
            continue
        if (
            matched
            and (not start or brand == "Glacéo" or (brand in SERIAL and not serial))
            and not photo
        ):
            raise ValueError(
                f"{ref} · Ajoutez une photo de la plaque signalétique avant de signer."
            )
        if matched and brand == "Vulcane" and report.get("retained") != "yes":
            raise ValueError(
                f"{ref} · Confirmez que vous avez conservé la pièce défectueuse."
            )
        if not file:
            continue
        ticket = MANUAL.get(brand, "")
        if not matched:
            ticket = "Vérifier la machine, son propriétaire et la compatibilité"
        elif not start:
            ticket = "Vérifier la mise en service avec la plaque signalétique"
        elif brand in SERIAL and not serial:
            ticket = "Relever le numéro de série sur la plaque signalétique"
        elif report.get("disputed"):
            ticket = "Rapport contesté à vérifier"
        channel = (
            "Courriel au distributeur"
            if brand in SERIAL
            else "Formulaire PDF par courriel"
        )
        if brand in {"Inoxa", "Polarys"}:
            channel = "Portail du fabricant"
        cents = int(Decimal(part["prix_achat_ht"]) * 100) * count + 6500
        staged[identity] = {
            "key": key,
            "part": ref,
            "brand": brand,
            "qty": count,
            "name": job.get("client_nom") or job.get("client_ref", ""),
            "city": "Lyon" if job.get("agence") == "Vénissieux" else "Paris",
            "owner": "Finance",
            "machine": job.get("equipement_id", ""),
            "serial": serial,
            "nameplate": photo,
            "retained": report.get("retained") == "yes",
            "day": day,
            "deadline": deadline,
            "channel": channel,
            "stage": "ticket" if ticket else "pending",
            "note": ticket or "Courriel automatique simulé · Avoir attendu",
            "cents": cents,
            "credit": 0,
            "credit_ref": "",
        }
    for identity, row in staged.items():
        s.setdefault("live_claims", {})[identity] = row
        reference = "claim:" + identity
        if row["stage"] == "ticket":
            s.setdefault("alerts", {})[reference] = Alert(
                "Finance · Réclamations pièces · {job} · {part} · {label} · Échéance le {deadline}.",
                job=key,
                part=row["part"],
                label=row["note"],
                deadline=deadline.strftime("%d/%m/%Y"),
            )
            if row["brand"] == "Vulcane" and row["retained"]:
                s["alerts"]["return:" + identity] = Alert(
                    "{job} · Rapporter {part} au dépôt.", job=key, part=row["part"]
                )
        else:
            amount = row["cents"]
            details = [
                row["note"],
                key,
                row["part"],
                row["machine"],
                row["brand"],
                f"{day:%d/%m/%Y}",
                row["channel"],
                f"{amount // 100},{amount % 100:02d} € HT",
            ]
            if row["brand"] in SERIAL:
                details.append("Série " + row["serial"])
            if row["nameplate"]:
                details.append("Photo de plaque jointe (simulation)")
            s.setdefault("outbox", {}).setdefault(reference, " · ".join(details))


def withdraw(s: dict, job_id: str) -> None:
    """Archive this visit's previous submissions before a corrected signature."""
    claims_by_id = s.get("live_claims", {})
    for identity, claim in list(claims_by_id.items()):
        if claim["key"] != job_id:
            continue
        if claim.get("credit") or claim.get("credit_ref"):
            raise ValueError("Avoir déjà rapproché. Contactez le service financier.")
        prior = claims_by_id.pop(identity)
        reference = f"claim:{identity}"
        message = s.get("outbox", {}).pop(reference, None)
        s.get("alerts", {}).pop(reference, None)
        s.get("alerts", {}).pop(f"return:{identity}", None)
        s.setdefault("claim_history", []).append(
            {
                "claim": prior,
                "withdrawn": s["now"],
                "message": message,
            }
        )


def claims(s: dict) -> list[dict]:
    """Return a fresh countdown without modifying an issued request."""
    rows = []
    for item in s.get("live_claims", {}).values():
        left = (item["deadline"] - s["now"].date()).days
        row = {**item, "left": left}
        if row["stage"] == "ticket" and left < 0:
            row.update(stage="closed", note="Délai dépassé")
        rows.append(row)
    return sorted(rows, key=lambda r: (r["left"], r["key"], r["part"]))
