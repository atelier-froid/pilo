"""Regles metier du dispatch Pilo, sans etat global mutable."""

from __future__ import annotations

import re
from collections import defaultdict
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from typing import Any, cast

from evidence import parse_day, read_csv

Job = dict[str, Any]
State = dict[str, Any]

BRANCHES = ("Gennevilliers", "Vénissieux")
OTHER_BRANCH = {"Gennevilliers": "Vénissieux", "Vénissieux": "Gennevilliers"}
WAITING_LABELS = {
    "local_depot": "Dépôt local",
    "local_van": "Véhicule local",
    "other_depot": "Dépôt de l'autre agence",
    "other_van": "Véhicule de l'autre agence",
    "none": "Aucun stock enregistré",
}

# Hypotheses de replay explicitees dans les motifs et la documentation.
DEFAULT_NOW = datetime(2026, 12, 1, 7, 30)
TRAVEL_MINUTES = 14
PICKUP_MINUTES = 15

SLOT_RE = re.compile(r"^(\d{1,2}):(\d{2})\s*[-–]\s*(\d{1,2}):(\d{2})$")


@lru_cache(maxsize=1)
def _staff() -> dict[str, dict[str, str]]:
    return {row["matricule"]: row for row in read_csv("rh/salaries")}


@lru_cache(maxsize=1)
def _technicians() -> tuple[dict[str, str], ...]:
    return tuple(
        row
        for row in _staff().values()
        if row.get("poste", "").strip().lower().startswith("technicien")
    )


@lru_cache(maxsize=1)
def _staff_periods() -> dict[str, tuple[date | None, date | None]]:
    periods: dict[str, tuple[date | None, date | None]] = {}
    for tech, row in _staff().items():
        start = parse_day(row["date_entree"]) if row.get("date_entree") else None
        end = parse_day(row["date_sortie"]) if row.get("date_sortie") else None
        periods[tech] = (start, end)
    return periods


@lru_cache(maxsize=1)
def _tech_branch() -> dict[str, str]:
    return {tech: row.get("site", "") for tech, row in _staff().items()}


@lru_cache(maxsize=1)
def _roster() -> dict[tuple[str, str], dict[str, str]]:
    return {
        (row["date"], row["matricule"]): row
        for row in read_csv("rh/planning_techniciens")
    }


@lru_cache(maxsize=1)
def _warehouse() -> dict[str, tuple[int, int]]:
    return {
        row["ref"]: (
            int(row.get("stock_gennevilliers") or 0),
            int(row.get("stock_venissieux") or 0),
        )
        for row in read_csv("stock/stock_magasins")
    }


@lru_cache(maxsize=1)
def _vans() -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = defaultdict(dict)
    for row in read_csv("stock/stock_vehicules"):
        result[row["ref"]][row["technicien"]] = int(row.get("quantite") or 0)
    return dict(result)


def _nonnegative_int(value: Any, default: int) -> int:
    if isinstance(value, bool) or value is None:
        return default
    if isinstance(value, (int, float)):
        return max(0, int(value))
    if isinstance(value, str):
        try:
            return max(0, int(float(value.strip().replace(",", "."))))
        except ValueError:
            return default
    return default


def _jobs(state: State) -> dict[str, Any]:
    raw = state.get("jobs")
    return cast(dict[str, Any], raw) if isinstance(raw, dict) else {}


def _branch(job: Job) -> str:
    branch = str(job.get("agence") or "").strip()
    if branch not in BRANCHES:
        raise ValueError("Agence invalide pour le dispatch.")
    return branch


def _day(value: Any) -> date:
    try:
        return parse_day(str(value).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("Date invalide pour le dispatch.") from exc


def _slot_bounds(job: Job) -> tuple[datetime, datetime]:
    day_value = job.get("date_prevue") or job.get("date")
    slot_value = job.get("creneau_prevu") or job.get("creneau")
    slot_text = slot_value.strip() if isinstance(slot_value, str) else ""
    match = SLOT_RE.fullmatch(slot_text)
    if not match:
        raise ValueError("Créneau invalide pour le dispatch.")
    day = _day(day_value)
    start_hour, start_minute, end_hour, end_minute = map(int, match.groups())
    start = datetime.combine(day, time(start_hour, start_minute))
    end = datetime.combine(day, time(end_hour, end_minute))
    if end <= start:
        raise ValueError("Créneau invalide pour le dispatch.")
    return start, end


def _active(job: Job) -> bool:
    phase = str(job.get("phase") or "").strip().lower()
    status = str(job.get("statut") or "").strip().lower()
    return phase not in ("signed", "cancelled") and status not in {
        "annulee",
        "annulée",
        "terminee",
        "terminée",
    }


def _priority_rank(job: Job) -> int:
    return {"P1": 0, "P2": 1, "P3": 2}.get(str(job.get("priorite") or "").upper(), 3)


def _delay_minutes(job: Job) -> int:
    value = job.get("delay", 0)
    return _nonnegative_int(value, 0)


def _van_has_stock(ref: str, branch: str) -> bool:
    return any(
        quantity > 0 and _tech_branch().get(tech) == branch
        for tech, quantity in _vans().get(ref, {}).items()
    )


def _warehouse_count(ref: str, branch: str) -> int:
    paris, lyon = _warehouse().get(ref, (0, 0))
    return paris if branch == "Gennevilliers" else lyon


def _waiting_label(job: Job) -> str:
    ref = str(job.get("piece_attendue") or "").strip()
    branch = _branch(job)
    other = OTHER_BRANCH[branch]
    if _warehouse_count(ref, branch) > 0:
        return WAITING_LABELS["local_depot"]
    if _van_has_stock(ref, branch):
        return WAITING_LABELS["local_van"]
    if _warehouse_count(ref, other) > 0:
        return WAITING_LABELS["other_depot"]
    if _van_has_stock(ref, other):
        return WAITING_LABELS["other_van"]
    return WAITING_LABELS["none"]


def scan(jobs: dict[str, Any]) -> dict[str, Any]:
    """Detecte chevauchements, attentes de pieces et stocks de depot."""
    grouped: defaultdict[tuple[str, str, str], list[str]] = defaultdict(list)
    waiting: dict[str, str] = {}
    refs: set[str] = set()

    for key, raw in jobs.items():
        job = cast(Job, raw)
        planif_id = str(job.get("planif_id") or key)
        if not _active(job):
            continue
        tech = str(job.get("technicien") or "").strip()
        day = str(job.get("date_prevue") or "").strip()
        slot = str(job.get("creneau_prevu") or "").strip()
        if tech and day and slot:
            grouped[(tech, day, slot)].append(planif_id)

        ref = str(job.get("piece_attendue") or "").strip()
        status = str(job.get("statut") or "en_attente_piece").strip().lower()
        if (
            ref
            and status == "en_attente_piece"
            and not job.get("held")
            and not job.get("picked")
        ):
            waiting[planif_id] = _waiting_label(job)
            refs.add(ref)

    overlaps = [
        sorted(ids)
        for ids in sorted(
            grouped.values(),
            key=lambda ids: (
                str(jobs[ids[0]].get("date_prevue") or ""),
                str(jobs[ids[0]].get("creneau_prevu") or ""),
                str(jobs[ids[0]].get("technicien") or ""),
                ids,
            ),
        )
        if len(ids) > 1
    ]

    stock = {
        ref: {"Gennevilliers": paris, "Vénissieux": lyon}
        for ref, (paris, lyon) in sorted(_warehouse().items())
    }
    for ref in refs:
        stock.setdefault(ref, {"Gennevilliers": 0, "Vénissieux": 0})

    return {
        "overlaps": overlaps,
        "waiting": dict(sorted(waiting.items())),
        "stock": dict(sorted(stock.items())),
    }


def _required_skill(job: Job) -> str:
    return str(job.get("competence") or job.get("skill") or "").strip().lower()


def _skill_matches(staff: dict[str, str], required: str) -> bool:
    if not required:
        return True
    text = f"{staff.get('poste', '')} {staff.get('niveau_technique', '')}".lower()
    aliases = {
        "froid": "frigoriste",
        "frigo": "frigoriste",
        "frigoriste": "frigoriste",
        "cuisine": "cuisine",
        "restauration": "cuisine",
    }
    needle = aliases.get(required, required)
    return needle in text


def _travel_minutes(job: Job) -> int:
    return _nonnegative_int(job.get("travel_minutes"), TRAVEL_MINUTES)


def _pickup_minutes(job: Job, state: Job) -> int:
    part = str(job.get("piece_attendue") or job.get("piece") or "").strip()
    picked = bool(job.get("picked", state.get("picked", False)))
    if not part or picked:
        return 0
    return _nonnegative_int(job.get("pickup_minutes"), PICKUP_MINUTES)


def _local_stock_positive(ref: str, branch: str) -> bool:
    return _warehouse_count(ref, branch) > 0 or _van_has_stock(ref, branch)


def _schedule_slot(
    day: date,
    slot_start: datetime,
    slot_end: datetime,
    minutes: int,
    existing: list[tuple[datetime, datetime, str, Job]],
    now: datetime,
    target_priority: int,
    target_assigned_here: bool,
) -> tuple[datetime, int, str] | None:
    blockers: list[tuple[datetime, datetime, str, Job]] = []
    for job_start, job_end, job_id, job in existing:
        if (
            target_assigned_here
            and _priority_rank(job) > target_priority
            and job.get("statut") == "en_attente_piece"
            and job_start == slot_start
        ):
            continue
        blockers.append((job_start, job_end, job_id, job))

    for job_start, job_end, _, _ in blockers:
        if slot_start < job_end and job_start < slot_end:
            return None

    previous_end: datetime | None = None
    previous_id = ""
    upcoming: list[tuple[datetime, datetime, str, Job]] = []
    for job_start, job_end, job_id, job in blockers:
        if job_end <= slot_start:
            if previous_end is None or job_end > previous_end:
                previous_end = job_end
                previous_id = job_id
        elif slot_end <= job_start:
            upcoming.append((job_start, job_end, job_id, job))
        else:
            return None

    arrival = slot_start
    if previous_end is not None:
        arrival = max(arrival, previous_end + timedelta(minutes=minutes))
    if now.date() == day:
        arrival = max(arrival, now + timedelta(minutes=minutes))
    if arrival >= slot_end:
        return None

    disruption = 0
    for job_start, job_end, _, job in sorted(upcoming, key=lambda item: item[0]):
        travel_next = _nonnegative_int(job.get("travel_minutes"), TRAVEL_MINUTES)
        next_arrival = max(job_start, slot_end + timedelta(minutes=travel_next))
        if next_arrival > job_end:
            return None
        if next_arrival > job_start:
            disruption += 1
    return arrival, disruption, previous_id


def candidates(s: State, job: Job) -> list[dict[str, Any]]:
    """Classe les techniciens eligibles selon le planning et des hypotheses de replay."""
    branch = _branch(job)
    slot_start, slot_end = _slot_bounds(job)
    day = slot_start.date()
    now_value = s.get("now", DEFAULT_NOW)
    now = now_value if isinstance(now_value, datetime) else DEFAULT_NOW
    if now.tzinfo is not None:
        now = now.replace(tzinfo=None)
    if day < now.date():
        return []

    jobs_map = _jobs(s)
    target_id = str(job.get("planif_id") or "")
    target_state = cast(Job, jobs_map.get(target_id, {})) if target_id else {}
    target_priority = _priority_rank(job)
    required_skill = _required_skill(job)
    business_hours = (
        slot_start.weekday() < 5
        and slot_start.time() >= time(8, 0)
        and slot_end.time() <= time(17, 30)
    )

    existing: defaultdict[str, list[tuple[datetime, datetime, str, Job]]] = defaultdict(
        list
    )
    for key, raw in jobs_map.items():
        item = cast(Job, raw)
        if not _active(item):
            continue
        item_id = str(item.get("planif_id") or key)
        if target_id and item_id == target_id:
            continue
        try:
            item_day = _day(item.get("date_prevue") or item.get("date"))
            item_start, item_end = _slot_bounds(item)
        except ValueError:
            continue
        if item_day != day:
            continue
        tech = str(item.get("technicien") or "").strip()
        if not tech:
            continue
        item_end += timedelta(minutes=_delay_minutes(item))
        existing[tech].append((item_start, item_end, item_id, item))

    travel = _travel_minutes(job)
    pickup = _pickup_minutes(job, target_state)
    minutes = travel + pickup
    part = str(job.get("piece_attendue") or job.get("piece") or "").strip()
    picked = bool(job.get("picked", target_state.get("picked", False)))
    held = bool(job.get("held", target_state.get("held", False)))
    part_ready = 0
    if part and not picked and not held and not _local_stock_positive(part, branch):
        part_ready = 1

    ranked: list[tuple[datetime, int, int, int, str, dict[str, Any]]] = []
    for staff in _technicians():
        tech = staff["matricule"]
        if staff.get("site") != branch:
            continue
        entry, exit_day = _staff_periods()[tech]
        if (entry is not None and entry > day) or (
            exit_day is not None and exit_day < day
        ):
            continue
        roster_row = _roster().get((day.isoformat(), tech))
        if not roster_row or roster_row.get("statut", "").strip().lower() != "travail":
            continue
        if (
            not business_hours
            and roster_row.get("astreinte", "").strip().lower() != "oui"
        ):
            continue
        if not _skill_matches(staff, required_skill):
            continue

        assigned_here = bool(
            target_id
            and target_id in jobs_map
            and str(cast(Job, jobs_map[target_id]).get("technicien") or "") == tech
        )
        slot = _schedule_slot(
            day,
            slot_start,
            slot_end,
            minutes,
            existing.get(tech, []),
            now,
            target_priority,
            assigned_here,
        )
        if slot is None:
            continue
        arrival, disruption, previous_id = slot

        travel_label = "trajet confirmé" if "travel_minutes" in job else "trajet estimé"
        if pickup:
            travel_detail = f"{travel} min + {pickup} min de retrait"
        else:
            travel_detail = f"{travel} min"
        if arrival > slot_start:
            timing = f"Arrivée estimée {arrival.strftime('%H h %M')}"
            if previous_id:
                timing += f" après {previous_id}"
        else:
            timing = "Disponible sur le créneau"
        if required_skill:
            qualification = "compétence confirmée"
            assumptions = ["trajet"] if travel_label == "trajet estimé" else []
        else:
            qualification = "compétence supposée confirmée"
            assumptions = ["compétence"]
            if travel_label == "trajet estimé" or pickup:
                assumptions.append("trajet")
        assumption_text = (
            f" (hypothèse de replay · {', '.join(assumptions)})" if assumptions else ""
        )
        reason = (
            f"{timing} · {travel_label} {travel_detail}, "
            f"{qualification}{assumption_text}."
        )
        ranked.append(
            (
                arrival,
                minutes,
                part_ready,
                disruption,
                tech,
                {"tech": tech, "minutes": minutes, "reason": reason},
            )
        )

    ranked.sort(key=lambda item: item[:5])
    return [item[5] for item in ranked]


def allocate(s: State, ref: str, quantity: int, available: datetime) -> list[str]:
    """Retourne les visites a reserver, sans muter l'etat."""
    if not isinstance(ref, str) or not ref.strip():
        raise ValueError("Référence de pièce invalide.")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
        raise ValueError("Quantité de pièce invalide.")
    if not isinstance(available, datetime) or available.tzinfo is not None:
        raise ValueError("Date de disponibilité invalide : heure locale requise.")
    ref = ref.strip()
    if quantity == 0:
        return []

    jobs_map = _jobs(s)
    held_count = 0
    for raw in jobs_map.values():
        job = cast(Job, raw)
        if (
            _active(job)
            and bool(job.get("held"))
            and str(job.get("piece_attendue") or "").strip() == ref
        ):
            held_count += 1
    remaining = quantity - held_count
    if remaining <= 0:
        return []

    eligible: list[tuple[int, datetime, str, Job, datetime]] = []
    for key, raw in jobs_map.items():
        job = cast(Job, raw)
        if not _active(job) or job.get("held") or job.get("picked"):
            continue
        if str(job.get("piece_attendue") or "").strip() != ref:
            continue
        status = str(job.get("statut") or "en_attente_piece").strip().lower()
        if status != "en_attente_piece":
            continue
        start, end = _slot_bounds(job)
        planif_id = str(job.get("planif_id") or key)
        eligible.append((_priority_rank(job), start, planif_id, job, end))
    eligible.sort(key=lambda item: item[:3])

    holds: list[str] = []
    # The confirmed instant is at the receiving depot, not the sending branch.
    for _, _, planif_id, job, slot_end in eligible:
        arrival = available + timedelta(
            minutes=_pickup_minutes(job, job) + _travel_minutes(job)
        )
        if arrival >= slot_end:
            continue
        options = candidates(s, job)
        if not any(option["tech"] == job.get("technicien") for option in options):
            continue
        holds.append(planif_id)
        if len(holds) == remaining:
            break
    return holds
