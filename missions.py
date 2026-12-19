"""Technician's assigned visits, derived from the current replay."""

from datetime import date, datetime

import operations
from planning import KINDS

DEFAULT_TECH = "E099"
WEEKDAYS = ("Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche")
MONTHS = (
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


def _day_label(day: str, today: str) -> str:
    value = date.fromisoformat(day)
    title = "Aujourd’hui" if day == today else WEEKDAYS[value.weekday()]
    return f"{title} {value.day} {MONTHS[value.month - 1]}"


def _upcoming(job: dict, now: datetime) -> bool:
    if not job["date_prevue"] or not job["creneau_prevu"]:
        return False
    if job.get("phase") in ("signed", "cancelled"):
        return False
    end = job["creneau_prevu"].split("-")[1]
    return datetime.fromisoformat(job["date_prevue"] + "T" + end) > now


def context(s: dict, args: dict, staff: dict, directory: dict) -> dict:
    jobs = s["jobs"].values()
    viewer = args.get("tech") or DEFAULT_TECH
    codes = {j["technicien"] for j in jobs if j["technicien"]}
    # A reassignment may remove the viewer's last visit.
    codes.add(viewer)
    technicians = {
        code: f"{staff[code]} · {code}" if code in staff else code
        for code in sorted(codes)
    }
    today = s["now"].date().isoformat()
    dates = {j["date_prevue"] for j in jobs if j["date_prevue"]} | {today}
    days = {day: _day_label(day, today) for day in sorted(dates)}
    day = args.get("day") if args.get("day") in days else None
    assigned = sorted(
        (
            j
            for j in jobs
            if j["technicien"] == viewer and (not day or j["date_prevue"] == day)
        ),
        key=lambda j: (
            not j["date_prevue"] or j["date_prevue"] < today,
            j["date_prevue"] or "9999-12-31",
            j["creneau_prevu"] or "24:00",
            j["priorite"],
            j["planif_id"],
        ),
    )
    current = next(
        (j for j in assigned if j.get("phase") in ("driving", "arrived")), None
    )
    lead = current or next((j for j in assigned if _upcoming(j, s["now"])), None)
    groups: dict[str, list[dict]] = {}
    statuses = {}
    for job in assigned:
        statuses[job["planif_id"]] = operations.info(s, job)["status"]
        if job is not lead:
            groups.setdefault(job["date_prevue"] or "", []).append(job)

    return {
        "viewer": viewer,
        "technicians": technicians,
        "days": days,
        "day": day,
        "lead": lead,
        "groups": groups,
        "statuses": statuses,
        "kinds": KINDS,
        "directory": directory,
    }
