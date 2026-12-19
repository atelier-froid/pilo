"""Contract leak checks, dispatch proposals and the signed refrigerant register."""

import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal

import booking
import operations
from dispatch import BRANCHES
from evidence import parse_day

GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397, "R290": 3, "R744": 1}
CHECK = "controle_etancheite"
RESULTS = {
    "clear": "Aucune fuite détectée",
    "leak": "Fuite détectée",
    "fixed": "Fuite réparée",
}
WINDOW = 30
PAGE_SIZE = 40


def tonnes(fluid: str, kg: str) -> Decimal:
    return Decimal(kg.replace(",", ".")) * GWP[fluid] / 1000


def period(total: Decimal) -> int:
    return 6 if total >= 50 else 12 if total >= 5 else 0


def _due(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, monthrange(year, month + 1)[1]))


def _machines(s: dict) -> dict:
    fleet = booking._equipments().copy()
    for row in sorted(s.get("refrigerants", {}).values(), key=lambda r: r["day"]):
        key = row["equipment"]
        machine = {**fleet[key], "fluide": row["fluid"], "charge_kg": row["kg"]}
        if row["result"]:
            machine["dernier_controle_etancheite"] = row["day"].isoformat()
        fleet[key] = machine
    return fleet


def scan(s: dict) -> dict:
    today = s["now"].date()
    jobs = {
        j["equipement_id"]: key
        for key, j in s["jobs"].items()
        if j.get("type") == CHECK and j.get("phase") not in {"cancelled", "signed"}
    }
    rows = {}
    clients = booking._clients()
    for key, machine in _machines(s).items():
        fluid, kg = machine["fluide"], machine["charge_kg"]
        if fluid not in GWP or (kg and not machine["contrat_id"]):
            continue
        total = tonnes(fluid, kg) if kg else None
        months = period(total) if total is not None else 0
        if kg and not months:
            continue
        raw = machine["dernier_controle_etancheite"]
        last = parse_day(raw) if raw else None
        due = _due(last, months) if last and months else None
        if due and due > today + timedelta(days=WINDOW) and key not in jobs:
            continue
        client = machine["client_ref"]
        contract, _, warning = booking._equipment_contract(machine, client, today)
        if not kg:
            group = "missing"
        elif not contract:
            if due and due > today:
                continue
            group = "review"
        elif due and due > today:
            group = "soon"
        else:
            group = "due"
        rows[key] = {
            "id": key,
            "machine": machine,
            "name": clients.get(client, {}).get("name") or client,
            "city": "Lyon" if machine["agence"] == "Vénissieux" else "Paris",
            "group": group,
            "total": total,
            "months": months,
            "last": last,
            "due": due,
            "contract": contract,
            "warning": warning,
            "job": jobs.get(key),
            "display": f"{total:.1f}".replace(".", ",") if total is not None else "",
        }
    return rows


def _slots(s: dict, row: dict) -> list[dict]:
    if row["job"] or row["group"] not in {"due", "soon"}:
        return []
    client = row["machine"]["client_ref"]
    site = booking._clients().get(client)
    if not site:
        return []
    slots = booking._find_slots(
        {**s, "booking": {}},
        site,
        "etancheite",
        "P3",
        row["contract"]["formule"],
        row["id"],
    )
    return [
        slot
        for slot in slots
        if booking._contract_valid(row["contract"], client, parse_day(slot["date"]))
        and (row["group"] == "due" or parse_day(slot["date"]) <= row["due"])
    ]


def context(s: dict, args: dict) -> dict:
    rows = scan(s)
    counts = {}
    for group in ("due", "soon", "review", "missing", "linked"):
        cohort = [
            r
            for r in rows.values()
            if r["group"] == group
            or (
                group == "linked"
                and r["group"] in {"due", "review"}
                and (not r["due"] or r["due"] <= s["now"].date())
            )
        ]
        lyon = sum(r["city"] == "Lyon" for r in cohort)
        counts[group] = {
            "total": len(cohort),
            "paris": len(cohort) - lyon,
            "lyon": lyon,
        }
    selected = rows.get(args.get("equipment", ""))
    query = args.get("q", "").strip()
    branch = args["branch"] if args.get("branch") in BRANCHES else ""
    fluid = args["fluid"] if args.get("fluid") in GWP else ""
    # Text search spans all lists. A filter alone refines the current list.
    default_group = selected["group"] if selected else "due"
    group = args.get("group", "" if query else args.get("scope") or default_group)
    if group not in ("", "due", "soon", "review", "missing"):
        group = "due"
    filtered = [
        r
        for r in rows.values()
        if (not group or group == r["group"])
        and (not branch or r["machine"]["agence"] == branch)
        and (not fluid or r["machine"]["fluide"] == fluid)
        and query.casefold()
        in " ".join(
            (
                r["name"],
                r["id"],
                r["machine"]["client_ref"],
                r["machine"]["contrat_id"],
                r["city"],
            )
        ).casefold()
    ]
    filtered.sort(key=lambda r: (bool(r["job"]), r["due"] or date.max, r["id"]))
    offset = (
        int(args["offset"])
        if re.fullmatch(r"[0-9]{1,5}", args.get("offset", ""))
        else 0
    )
    if selected and selected in filtered:
        offset = filtered.index(selected) // PAGE_SIZE * PAGE_SIZE
    elif offset >= len(filtered) or offset % PAGE_SIZE:
        offset = 0
    page = filtered[offset : offset + PAGE_SIZE]
    focus = selected if selected in page else next(iter(page), None)
    return {
        "counts": counts,
        "rows": page,
        "focus": focus,
        "group": group,
        "offset": offset,
        "page_size": PAGE_SIZE,
        "matches": len(filtered),
        "query": query,
        "branch": branch,
        "fluid": fluid,
        "fluids": sorted(GWP),
        "window": WINDOW,
        "slots": _slots(s, focus)[:4] if focus else [],
        "register": sorted(
            s.get("refrigerants", {}).values(), key=lambda r: r["day"], reverse=True
        ),
    }


def handle(s: dict, form: dict) -> None:
    key = form.get("equipment", "")
    row = scan(s).get(key)
    if (
        form.get("action") != "schedule"
        or not row
        or row["group"] not in {"due", "soon"}
    ):
        raise ValueError("Contrôle indisponible. Vérifiez le contrat et la charge.")
    if row["job"]:
        return
    if form.get("confirmed") != "yes":
        raise ValueError("Confirmez auprès du client que le contrôle reste à faire.")
    choice = form.get("choice") or f"{form.get('date')}|{form.get('slot')}"
    slot = next(
        (item for item in _slots(s, row) if f"{item['date']}|{item['slot']}" == choice),
        None,
    )
    if not slot:
        raise ValueError("Créneau indisponible. Actualisez le planning.")
    contract = row["contract"]
    site = booking._clients()[row["machine"]["client_ref"]]
    jid = booking._next_plan_id(s)
    job: dict = booking._raw_job(
        jid,
        parse_day(slot["date"]),
        slot["slot"],
        site,
        key,
        "etancheite",
        "P3",
        "",
        "Contrôle d’étanchéité inclus · Besoin confirmé après vérification du registre.",
    )
    job.update(
        requested_at=s["now"],
        deadline=booking._deadline_for(
            s["now"], "P3", "etancheite", contract["formule"]
        ),
        phase="planned",
        capacity_tech=slot["tech"],
        approved=True,
        price=booking._contract_price(contract),
        contrat_id=contract["contrat_id"],
        formule=contract["formule"],
        machine_brand=row["machine"]["marque"],
        inspection_due=row["due"],
        inspection_confirmed=s["now"],
    )
    s["jobs"][jid] = job
    operations.propose(s, job)


def record(s: dict, job: dict, report: dict | None, form: dict) -> None:
    """Keep the technician's measurements until countersignature, including offline sync."""
    if not report:
        return
    jid, key = job["planif_id"], job.get("equipement_id", "")
    action = form.get("action", "sign_customer")
    if action == "reopen_report":
        s.get("refrigerants", {}).pop(jid, None)
        s.get("fluid_drafts", {}).pop(jid, None)
        report.pop("refrigerant", None)
        return
    if action not in {
        "save_offline",
        "sync_offline",
        "sign_technician",
        "sign_customer",
        "submit_report",
    }:
        return
    machine = _machines(s).get(key)
    if (
        not machine
        or machine["client_ref"] != job["client_ref"]
        or not machine["fluide"]
    ):
        return
    if report.get("outcome") == "client_absent" or jid in s.get("refrigerants", {}):
        return
    check = job["type"] == CHECK and report.get("outcome") == "repare"
    if machine["charge_kg"] and not check:
        return
    pending = s.setdefault("fluid_drafts", {})
    if action in {"sign_technician", "save_offline", "submit_report"}:
        fluid = form.get("fluid", machine["fluide"])
        kg = form.get("charge_kg", machine["charge_kg"]).strip().replace(",", ".")
        if not kg and not check:
            pending.pop(jid, None)
            return
        result = RESULTS.get(form.get("leak_result", ""), "") if check else ""
        valid_charge = (
            fluid in GWP
            and re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,4})?", kg)
            and Decimal(kg) > 0
        )
        if action == "save_offline" and (not valid_charge or (check and not result)):
            # An unfinished reading can be resumed, but cannot carry signatures.
            pending.pop(jid, None)
            report.update(
                incomplete_reading=True,
                refrigerant={"fluid": fluid, "kg": kg, "result": result},
                tech_signature="",
                customer_signature="",
            )
            report.pop("offline_form", None)
            return
        if not valid_charge:
            raise ValueError("Vérifiez le fluide et la charge en kg.")
        if check and not result:
            raise ValueError("Précisez le résultat du contrôle d’étanchéité.")
        report.pop("incomplete_reading", None)
        pending[jid] = {"fluid": fluid, "kg": kg, "result": result}
    if jid not in pending:
        if check and report.get("tech_signature"):
            raise ValueError("Le relevé du technicien est manquant.")
        return
    reading = pending[jid]
    report["refrigerant"] = reading.copy()
    if report["status"] != "signed" or not all(
        report.get(k) for k in ("tech_signature", "customer_signature")
    ):
        return
    arrived = job.get("arrived")
    day = (
        arrived.date()
        if isinstance(arrived, datetime)
        else parse_day(job["date_prevue"])
    )
    summary = f"{reading['fluid']} · {reading['kg']} kg · {reading['result'] or 'Charge relevée'}"
    report["summary"] = (report.get("summary", "") + " " + summary).strip()
    if report.get("versions"):
        report["versions"][-1].update(
            summary=report["summary"], refrigerant=reading.copy()
        )
    s.setdefault("refrigerants", {})[jid] = {
        **pending.pop(jid),
        "job": jid,
        "equipment": key,
        "day": day,
        "tech": job["technicien"],
        "client": job["client_ref"],
        "version": report.get("version", 1),
    }
