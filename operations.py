"""Replay-only decisions, applied under the caller's per-visitor transaction."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from typing import Any

import dispatch
import predictions
import roads

Row = dict[str, Any]
Form = Mapping[str, str]
MIN = timedelta(minutes=1)
LIMIT = {"P1": 5, "P2": 30, "P3": 720}
CIRCLE_DELAY = {"P1": 2, "P2": 10, "P3": 120}


def _slot(job: Row) -> tuple[datetime, datetime]:
    start, end = job["creneau_prevu"].split("-")
    day = job["date_prevue"] + "T"
    return datetime.fromisoformat(day + start), datetime.fromisoformat(day + end)


def _route(s: Row, job: Row) -> list[Row]:
    if not job["technicien"]:
        return []
    return sorted(
        (
            other
            for other in s["jobs"].values()
            if other["technicien"] == job["technicien"]
            and other["date_prevue"] == job["date_prevue"]
            and other.get("creneau_prevu")
            and other.get("phase") != "cancelled"
        ),
        key=lambda j: (j["creneau_prevu"], j["priorite"], j["planif_id"]),
    )


def _window(now: datetime, job: Row, prior: list[Row]) -> tuple[datetime, datetime]:
    # Replay assumptions: 12 min reserved for turnover, 3 min for closeout.
    # A recorded departure replaces the whole approach to the previous stop.
    start, _ = _slot(job)
    if job.get("phase") == "driving":
        leave: datetime = job.get("earliest_departure") or job["departed"]
    else:
        leave = now
        # Carry overruns through consecutive visits, consuming any gap first.
        finish = None
        for stop in prior:
            begin, end = _slot(stop)
            if stop.get("phase") == "signed":
                finish = None
                continue
            slip = max(timedelta(), finish - begin) if finish else timedelta()
            work_end = stop.get("work_end", end - 12 * MIN)
            finish = work_end + slip + (12 + stop.get("delay", 0)) * MIN
        if finish:
            leave = max(now, finish - 12 * MIN) + 3 * MIN
    center = max(start, leave + roads.minutes(job, prior) * MIN)
    return max(start, center - 5 * MIN), center + 5 * MIN


def _predecessors(route: list[Row], job: Row) -> list[Row]:
    """Only the protected stop can run in a contested slot."""
    prior: list[Row] = []
    for stop in route:
        if stop["planif_id"] == job["planif_id"]:
            break
        if not prior or stop["creneau_prevu"] != prior[-1]["creneau_prevu"]:
            prior.append(stop)
    return prior


def info(s: Row, job: Row) -> Row:
    """Derive both views from the same clock, without mutating on a read."""
    now = s["now"]
    if not job.get("creneau_prevu"):
        return {
            "status": "À planifier",
            "eta": "Horaire à confirmer",
            "marker": False,
            "source": "Retour non planifié",
            "ready": False,
            "previous": "",
            "offer": None,
            "risk": True,
            "minutes": 0,
        }
    phase = job.get("phase", "planned")
    route = _route(s, job)
    prior = _predecessors(route, job) if phase != "cancelled" else []
    same = [j for j in route if j["creneau_prevu"] == job["creneau_prevu"]]
    conflict = bool(same and same[0] != job)
    fix = job.get("fix")
    marker = (
        phase == "driving"
        and fix is not None
        and 0 <= (now - fix).total_seconds() < 120
    )
    status = {
        "driving": "En route",
        "arrived": "Sur place",
        "signed": "Rapport signé",
        "cancelled": "Annulée",
    }.get(phase, "Planifiée")
    reservation = job.get("reservation") or {}
    firm = bool(reservation and not reservation["provisional"])
    waiting = job["statut"] == "en_attente_piece" and not (
        job.get("held") or job.get("picked") or firm
    )
    if phase == "planned":
        if not job["technicien"]:
            status = "En attente d’acceptation" if job.get("offer") else "À attribuer"
        elif conflict:
            status = "À replanifier"
        elif waiting:
            status = "En attente de pièce"
        elif job.get("piece_attendue") and not job.get("picked"):
            status = "Pièce réservée" if job.get("held") or firm else "Retrait à confirmer"
    ready = status == "Planifiée"
    eta = "En attente de pièce" if waiting and phase == "planned" else status
    source = "Départ estimé depuis " + ("la visite précédente" if prior else "le dépôt")
    risk = False
    if ready or phase == "driving":
        low, high = _window(now, job, prior)
        eta = f"{low:%H h %M} – {high:%H h %M}"
        risk = high > _slot(job)[1]
    elif phase == "planned" and not waiting:
        eta = "Horaire à confirmer"
    if phase == "driving":
        if marker:
            source = f"Position simulée à {fix:%H h %M}"
        else:
            source += f" · dernière estimation à {job['departed']:%H h %M}"
    elif phase != "planned":
        source = "Partage arrêté"
    return {
        "eta": eta,
        "status": status,
        "marker": marker,
        "source": source,
        "ready": ready,
        "previous": prior[-1]["planif_id"] if prior else "",
        "offer": job.get("offer"),
        "difficult": predictions.difficult(job),
        "suggestions": predictions.suggestions(job),
        "duration": dispatch.duration(job),
        "firm": firm,
        "minutes": roads.minutes(job, prior),
        "leg": roads.leg(job, prior),
        "risk": risk,
    }


def _notify(s: Row, job: Row, event: str, message: str) -> None:
    key = job["planif_id"]
    if job.get("mobile"):
        s["outbox"].setdefault(f"{key}:{event}", f"{key} · {message}")
    else:
        s["alerts"][f"callback:{key}"] = (
            f"{key} · Rappeler le client, mobile non confirmé."
        )


def _allocate(s: Row, ref: str, quantity: int, available: datetime) -> None:
    """A picked unit stays consumed even on cancellation or reassignment."""
    remaining = quantity - s.get("consumed", {}).get(ref, 0)
    if remaining < 0:
        raise ValueError("Quantité inférieure aux retraits déjà confirmés.")
    for job in s["jobs"].values():
        hold = job.get("reservation", {})
        if hold.get("ref") == ref:
            predictions.release(s, job)
            if hold["provisional"]:
                s["alerts"]["suggestion:" + job["planif_id"]] = f"{ref} · Réservation provisoire libérée après inventaire."
            else:
                job["statut"] = "en_attente_piece"
    claims = [
        j
        for j in s["jobs"].values()
        if j.get("piece_attendue") == ref and j["statut"] == "en_attente_piece"
    ]
    # Rebuild uncollected holds against the latest delivery and the current routes.
    for claim in claims:
        if claim.get("held"):
            claim["held"] = False
            claim.pop("available", None)
    free = remaining
    selected = (
        dispatch.allocate(s, ref, remaining, max(available, s["now"])) if free else []
    )
    s.setdefault("supply", {})[ref] = (quantity, available)
    for key in selected:
        job = s["jobs"][key]
        if (
            free
            and not job.get("held")
            and not job.get("picked")
            and job.get("phase", "planned") == "planned"
        ):
            job.update(held=True, available=available)
            free -= 1
    for job in claims:
        key = job["planif_id"]
        alert = f"part:{key}"
        if job.get("held") or job.get("picked") or job.get("reservation") or job.get("phase") == "cancelled":
            s["alerts"].pop(alert, None)
        else:
            s["alerts"][alert] = (
                f"{job['priorite']} · {key} · {ref} indisponible à temps, arbitrage requis."
            )


def _hold(s: Row, job: Row, f: Form) -> None:
    ref = job.get("piece_attendue")
    if not ref or not any(
        j.get("piece_attendue") == ref and j["statut"] == "en_attente_piece"
        for j in s["jobs"].values()
    ):
        raise ValueError("Aucune livraison en attente pour cette visite.")
    try:
        quantity = int(f.get("quantity", ""))
        available = datetime.strptime(f.get("available", ""), "%Y-%m-%dT%H:%M")
    except ValueError as exc:
        raise ValueError(
            "Confirmer la quantité et l’heure de disponibilité à Paris."
        ) from exc
    if quantity < 1:
        raise ValueError("Confirmer au moins une unité libre.")
    _allocate(s, ref, quantity, available)


def _escalate(s: Row, job: Row, reason: str) -> None:
    job.pop("offer", None)
    key = job["planif_id"]
    s.setdefault("alerts", {})[f"offer:{key}"] = f"{key} · {reason}. Arbitrage requis."


def _update_offer(s: Row, job: Row) -> None:
    offer = job["offer"]
    now = s["now"]
    if now >= offer["expires"]:
        _escalate(s, job, "Offre expirée")
        return
    options = [
        c for c in dispatch.candidates(s, job)
        if c["tech"] != job["technicien"] and c["tech"] not in offer["refused"]
    ]
    if not options:
        _escalate(s, job, "Aucun technicien disponible dans le délai")
        return
    latest = _slot(job)[1]
    deadline = min(latest, job.get("deadline") or latest)
    offer["expires"] = min(offer["expires"], deadline - min(c["minutes"] for c in options) * MIN)
    if now >= offer["expires"]:
        _escalate(s, job, "Trajet devenu impossible")
        return
    expanded = now >= offer["opens"]
    offer["circle"] = 2 if expanded and offer["priority"] else 1
    offer["techs"] = [
        c["tech"] for c in options
        if expanded or not offer["priority"] or (c.get("senior") and c.get("matching"))
    ]
    if not offer["techs"] and offer["opens"] >= offer["expires"]:
        _escalate(s, job, "Aucun technicien confirmé avant la fin du délai")


def propose(s: Row, job: Row) -> None:
    """Offer the slot to the eligible circle, keeping existing commitments intact."""
    if job.get("offer"):
        raise ValueError("Offre en cours.")
    priority = job["priorite"]
    delay = s.get("circle_delay", {}).get(priority, CIRCLE_DELAY[priority])
    if not 0 < delay < LIMIT[priority]:
        raise ValueError("Le délai du second cercle doit précéder l’expiration.")
    job["offer"] = {
        "priority": predictions.difficult(job) or bool(job.get("blocking")),
        "opens": s["now"] + delay * MIN,
        "expires": s["now"] + LIMIT[priority] * MIN,
        "refused": [],
    }
    s.setdefault("alerts", {}).pop("offer:" + job["planif_id"], None)
    _update_offer(s, job)


def tick(s: Row) -> None:
    """Expire outstanding offers and simulated fixes on replay clock changes."""
    for job in s["jobs"].values():
        if job.get("fix") and s["now"] - job["fix"] >= 2 * MIN:
            job.pop("fix")
        if job.get("phase") == "driving":
            _, high = _window(s["now"], job, [])
            remaining = high - 5 * MIN - s["now"]
            if 0 < remaining.total_seconds() <= 15 * 60 and not job.get("nearby"):
                _notify(s, job, "nearby", "Arrivée prévue d’ici environ 15 minutes.")
                job["nearby"] = True
        if job.get("offer"):
            _update_offer(s, job)


def _delay(s: Row, job: Row, minutes: str) -> None:
    previous = s["jobs"].get(info(s, job)["previous"])
    if not previous or previous.get("phase") == "signed" or minutes not in ("15", "30"):
        raise ValueError("Vérifier la visite précédente et la durée du retard.")
    later = [
        j
        for j in _route(s, job)
        if j["creneau_prevu"] >= job["creneau_prevu"] and info(s, j)["ready"]
    ]
    before = {j["planif_id"]: info(s, j)["eta"] for j in later}
    _, end = _slot(previous)
    delay = previous.get("delay", 0)
    previous["work_end"] = max(
        s["now"] - delay * MIN, previous.get("work_end", end - 12 * MIN)
    )
    previous["delay"] = delay + int(minutes)
    for stop in later:
        view = info(s, stop)
        key = stop["planif_id"]
        if view["eta"] != before[key]:
            _notify(
                s,
                stop,
                "delay:" + view["eta"],
                "Retard, arrivée estimée entre " + view["eta"].replace(" – ", " et "),
            )
        if view["risk"]:
            s["alerts"][f"late:{key}"] = f"{key} · Créneau menacé, rappeler le client."


def handle(s: Row, f: Form) -> None:
    """Validate a single action against the current assignment and replay time."""
    job = s["jobs"].get(f.get("job", ""))
    if not job or job.get("phase") in ("arrived", "signed", "cancelled"):
        raise ValueError("Cette visite est introuvable ou déjà terminée.")
    if not job.get("creneau_prevu"):
        raise ValueError("Confirmez le créneau du retour au préalable.")
    action, tech = f.get("action"), f.get("tech")
    now, offer = s["now"], job.get("offer")
    driving = job.get("phase") == "driving"
    ref = job.get("piece_attendue")
    if (
        action in ("pickup", "delay", "depart", "arrive", "stop")
        and (not tech or tech != job["technicien"])
    ):
        raise ValueError("Seul le technicien affecté peut agir.")
    if action == "hold":
        _hold(s, job, f)
    elif action == "offer":
        propose(s, job)
    elif action in ("accept", "decline", "cancel"):
        if action != "cancel":
            if not offer and job.get("accepted_by"):
                raise ValueError("Mission déjà prise")
            if offer:
                _update_offer(s, job)
            if not job.get("offer") or tech not in job["offer"]["techs"]:
                raise ValueError("Offre expirée ou remplacée, actualisez la tournée.")
            if action == "decline":
                job["offer"]["refused"].append(tech)
                _update_offer(s, job)
                return
            predictions.release(s, job)
            job.update(phase="planned", technicien=tech, accepted_by=tech)
            job["minutes"] = job.get("travel_minutes", dispatch.TRAVEL_MINUTES)
        else:
            predictions.release(s, job)
            job.update(phase="cancelled")
        s["alerts"].pop("offer:" + job["planif_id"], None)
        for field in ("fix", "offer", "available", "capacity_tech", "nearby", "departed", "earliest_departure", "drive_origin", "drive_depot", "drive_minutes"):
            job.pop(field, None)
        job.update(held=False, picked=False)
        if ref in s.get("supply", {}):
            _allocate(s, ref, *s["supply"][ref])
        if action == "accept":
            predictions.reserve(s, job)
            if job.get("reservation"):
                s["alerts"].pop("part:" + job["planif_id"], None)
                s["alerts"].pop("purchase:" + job["planif_id"], None)
            _notify(s, job, f"assigned:{tech}", "Un technicien a accepté votre intervention.")
    elif action == "pickup" and not driving:
        firm = job.get("reservation") and not job["reservation"]["provisional"]
        if (
            not ref
            or job.get("picked")
            or (job["statut"] == "en_attente_piece" and not job.get("held") and not firm)
        ):
            raise ValueError("Aucune pièce confirmée à retirer.")
        if job.get("held"):
            if now < job["available"]:
                raise ValueError("Le transfert n’est pas encore arrivé.")
            consumed = s.setdefault("consumed", {})
            consumed[ref] = consumed.get(ref, 0) + 1
        elif firm:
            predictions.collect(s, job)
        job.update(held=False, picked=True)
    elif action == "delay" and not driving:
        _delay(s, job, f.get("minutes", ""))
    elif action == "depart" and info(s, job)["ready"]:
        if f.get("location") not in ("manual", "simulated"):
            raise ValueError("Choisir le mode de localisation.")
        prior = _predecessors(_route(s, job), job)
        leg = roads.leg(job, prior)
        duration = roads.minutes(job, prior)
        earliest = now
        if any(j.get("delay") and j.get("phase") != "signed" for j in prior):
            _, high = _window(now, job, prior)
            earliest = max(now, high - (5 + duration) * MIN)
        job.update(phase="driving", departed=now, earliest_departure=earliest,
                   drive_minutes=duration, drive_origin=leg["origin"], drive_depot=leg["depot"])
        if f["location"] == "simulated":
            job["fix"] = now
        view = info(s, job)
        job["nearby"] = _window(now, job, [])[1] <= now + 20 * MIN
        _notify(s, job, "depart", "Technicien en route · " + view["eta"])
        if view["risk"]:
            key = job["planif_id"]
            s["alerts"][f"late:{key}"] = f"{key} · Créneau menacé, rappeler le client."
    elif action in ("arrive", "stop") and driving:
        job.pop("fix", None)
        if action == "arrive":
            job.pop("offer", None)
            job.update(phase="arrived", arrived=now)
            _notify(s, job, "arrive", "Le technicien est sur place.")
    else:
        raise ValueError("Action incompatible avec l’état actuel de la visite.")
