"""Read-only views of the dispatch schedule for a single replay."""

import unicodedata
from datetime import date

COLUMNS = {
    "attention": "À traiter",
    "stock": "Pièce attendue",
    "planned": "Planifiées",
    "active": "En cours",
    "done": "Clôturées",
}
KINDS = {
    "controle_etancheite": "Contrôle d’étanchéité",
    "depannage": "Dépannage",
    "devis": "Devis",
    "preventive": "Maintenance préventive",
    "revisite": "Revisite",
}


def _column(job: dict, conflict: bool, waiting: bool) -> str:
    phase = job.get("phase")
    if phase in ("signed", "cancelled"):
        return "done"
    if phase in ("driving", "arrived") or job["statut"] == "en_cours":
        return "active"
    if waiting:
        return "stock"
    if conflict or not job["technicien"] or not job["date_prevue"]:
        return "attention"
    return "planned"


def _fold(text: str) -> str:
    letters = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in letters if not unicodedata.combining(c))


def _search_text(job: dict, staff: dict[str, str]) -> str:
    fields = (
        "planif_id",
        "client_nom",
        "client_ref",
        "technicien",
        "piece_attendue",
        "equipement_id",
        "intervention_origine",
    )
    values = [str(job.get(key) or "") for key in fields]
    values.append(staff.get(job["technicien"], ""))
    return _fold(" ".join(values))


def context(
    jobs: dict[str, dict],
    ordered: list[str],
    args: dict[str, str],
    staff: dict[str, str],
    conflicts: set[str],
    waiting: dict[str, str],
) -> dict:
    """Keep warnings from the full schedule even if another visit is filtered out."""
    days = sorted({j["date_prevue"] for j in jobs.values() if j["date_prevue"]})
    day_options = {d: date.fromisoformat(d).strftime("%d/%m/%Y") for d in days}
    kinds = {j["type"] for j in jobs.values()}
    kind_options = {k: label for k, label in KINDS.items() if k in kinds}
    techs: set[str] = {j["technicien"] for j in jobs.values() if j["technicien"]}
    assignees = {"none": "À attribuer"}
    for code in sorted(techs, key=lambda t: (_fold(staff.get(t, "")), t)):
        assignees[code] = f"{staff[code]} · {code}" if code in staff else code

    choices = {
        "branch": ("Gennevilliers", "Vénissieux"),
        "show": ("overlap", "stock"),
        "day": day_options,
        "priority": ("P1", "P2", "P3"),
        "kind": kind_options,
        "assignee": assignees,
        "status": COLUMNS,
    }
    filters = {
        k: v.strip()
        for k, v in args.items()
        if k in choices and v.strip() in choices[k]
    }
    query = args.get("q", "").strip()
    if query:
        filters["q"] = query
    needle = _fold(query)
    show = filters.get("show")
    ids = []
    lanes: dict[str, list[str]] = {k: [] for k in COLUMNS}
    for jid in ordered:
        job = jobs[jid]
        if show == "overlap" and jid not in conflicts:
            continue
        if show == "stock" and jid not in waiting:
            continue
        column = _column(job, jid in conflicts, jid in waiting)
        values = {
            "branch": job["agence"],
            "day": job["date_prevue"],
            "priority": job["priorite"],
            "kind": job["type"],
            "assignee": job["technicien"] or "none",
            "status": column,
        }
        if any(k in filters and filters[k] != v for k, v in values.items()):
            continue
        if needle and needle not in _search_text(job, staff):
            continue
        ids.append(jid)
        lanes[column].append(jid)

    view = "list" if args.get("view") == "list" else "board"
    if "job" in args and args.get("view") != "board":
        view = "detail"
    return {
        "view": view,
        "ids": ids,
        "cols": COLUMNS,
        "lanes": lanes,
        "day_options": day_options,
        "kind_options": kind_options,
        "assignee_options": assignees,
        "filters": filters,
    }
