"""Office replay. Shared source records are immutable, decisions belong to a guest."""

import re
from datetime import date, timedelta
from decimal import Decimal
from functools import cache

from dispatch import BRANCHES
from evidence import AS_OF, parse_day, read_csv
from messages import Alert
from reconcile import quotes, visits

QUEUES = {
    "quotes": ("Devis", "Commerce", "Valeur des offres"),
    "billing": ("Facturation", "Finance", "À rapprocher ou vérifier"),
    "claims": ("Réclamations pièces", "Finance", "Avoirs potentiels"),
}
DEADLINES = {"late": "En retard", "week": "D’ici 7 jours", "later": "Après 7 jours"}
CHANNELS = {
    "Polarys": "Portail en ligne",
    "Glacéo": "Formulaire PDF par courriel et photo de la plaque signalétique",
    "Vulcane": "Formulaire PDF par courriel et retour de la pièce défectueuse",
    "Frigonord": "Courriel au distributeur avec numéro de série",
    "Thermaline": "Courriel au distributeur avec numéro de série",
    "Inoxa": "Portail distributeur, rétablir l’accès du service",
    "Kalda": "Formulaire PDF par courriel",
}
TICKETS = {
    "Polarys": "Dépôt manuel sur le portail",
    "Inoxa": "Accès au portail à rétablir avant dépôt manuel",
    "Glacéo": "Photo de la plaque signalétique manquante",
    "Vulcane": "Pièce défectueuse à rapporter au dépôt",
}


@cache
def _records() -> dict:
    customers = {r["Code"]: r["Nom"] for r in read_csv("crm/clients_lyon_ebp")}
    customers.update(
        {
            r["id_client"]: r["raison_sociale"]
            for r in read_csv("crm/clients_idf_sellsy")
        }
    )
    offers = quotes()
    bills, claims = visits()
    records: dict = {}
    for row in read_csv("commerce/devis"):
        key = row["devis_id"]
        if key not in offers:
            continue
        q = offers[key]
        left = 3 - q.request_age if q.sent_age is None else 7 - q.sent_age
        records[key] = {
            "group": "quotes",
            "client": row["client_ref"],
            "quote": q,
            "title": row["objet"],
            "cents": q.cents,
            "left": left,
            "reason": "Offre concurrente"
            if q.warning
            else {
                "en_attente": "Réponse à vérifier",
                "a_envoyer": "Devis à préparer",
                "sans_reponse": "Intérêt à vérifier",
            }[q.status],
        }
    machines = {r["equipement_id"]: r for r in read_csv("parc/parc_equipements")}
    parts = {key: part for key, part in claims}
    for branch in ("lyon", "idf"):
        lyon = branch == "lyon"
        for job in read_csv("interventions/interventions_" + branch):
            key = job["N° bon" if lyon else "intervention_id"]
            if key not in bills and key not in parts:
                continue
            machine = machines[job["Matériel" if lyon else "equipement_id"]]
            task = {
                "client": machine["client_ref"],
                "machine": machine,
                "title": machine["type"],
                "day": parse_day(
                    job["Date interv"] if lyon else job["debut_intervention"][:10]
                ),
                "report": job["Observations" if lyon else "compte_rendu"],
            }
            if key in bills:
                b = bills[key]
                task.update(
                    group="billing",
                    cents=b.cents,
                    left=b.days_left,
                    candidates=b.candidates,
                    reason="Rapprocher les factures"
                    if b.candidates
                    else "Facture à rechercher",
                )
            else:
                part = parts[key]
                claim = claims[key, part]
                task.update(
                    group="claims",
                    cents=claim.cents,
                    left=claim.days_left,
                    part=part,
                    channel=CHANNELS[machine["marque"]],
                    reason="Garantie " + machine["marque"],
                )
            records[key] = task
    for key, task in records.items():
        lyon = task["client"].startswith("411LY")
        task.update(
            key=key,
            name=customers.get(task["client"]) or task["client"],
            branch="Vénissieux" if lyon else "Gennevilliers",
            city="Lyon" if lyon else "Paris",
            deadline=AS_OF + timedelta(days=task["left"]),
        )
    return records


def _view(s: dict, key: str) -> dict:
    task = _records()[key]
    state = s.get("followup", {}).get(key, {})
    group = task["group"]
    today = s["now"].date()
    left = (task["deadline"] - today).days
    status = state.get("closed", "")
    if not status:
        if (group == "claims" and left < 0) or (group == "billing" and left <= 0):
            status = "Délai dépassé"
        elif (
            group == "quotes" and task["quote"].status == "sans_reponse" and left < -23
        ):
            status = "Offre archivée"
        elif state.get("until", today) > today:
            status = "Reporté au " + state["until"].strftime("%d/%m/%Y")
    view = {
        **task,
        "left": left,
        "status": status,
        "state": state,
        "owner": state.get("owner", QUEUES[group][1]),
    }
    if group == "claims":
        machine = task["machine"]
        brand = machine["marque"]
        missing = TICKETS.get(brand, "")
        serial = state.get("serial", machine["numero_serie"])
        if brand in {"Frigonord", "Thermaline"} and not serial:
            missing = "Numéro de série manquant"
        stage = "ticket" if missing else "ready"
        if status:
            stage = "closed"
        if state.get("pending"):
            stage = "credit" if state.get("credit") else "pending"
        view.update(
            stage=stage,
            serial=serial,
            note=status or missing or "Courriel automatique à la clôture",
            credit=state.get("credit", 0),
            credit_ref=state.get("credit_ref", ""),
        )
    return view


def claims(s: dict) -> list[dict]:
    """Finance view of the historical cohort. Values are in cents before VAT."""
    rows = [_view(s, k) for k, task in _records().items() if task["group"] == "claims"]
    return sorted(rows, key=lambda row: (row["left"], row["key"]))


def context(s: dict, args: dict) -> dict:
    tasks = {k: _view(s, k) for k in _records()}
    selected = tasks.get(args.get("job"))
    group = args.get("queue", selected["group"] if selected else "claims")
    if group not in QUEUES:
        group = "claims"
    metrics = {}
    for name in QUEUES:
        active = [t for t in tasks.values() if t["group"] == name and not t["status"]]
        metrics[name] = (len(active), sum(t["cents"] for t in active))
    query = args.get("q", "").strip()
    branch = args["branch"] if args.get("branch") in BRANCHES else ""
    deadline = args["deadline"] if args.get("deadline") in DEADLINES else ""
    archive = args.get("archive") == "1"
    if selected and "queue" not in args and "archive" not in args:
        archive = bool(selected["status"])
    rows = [
        t
        for t in tasks.values()
        if t["group"] == group
        and bool(t["status"]) == archive
        and (not branch or t["branch"] == branch)
        and (deadline != "late" or t["left"] < 0)
        and (deadline != "week" or 0 <= t["left"] <= 7)
        and (deadline != "later" or t["left"] > 7)
        and query.casefold()
        in " ".join((t["key"], t["name"], t["client"], t.get("part", ""))).casefold()
    ]
    rows.sort(
        key=lambda t: (
            not bool(getattr(t.get("quote"), "warning", None)),
            t["left"],
            t["key"],
        )
    )
    return {
        "queues": QUEUES,
        "metrics": metrics,
        "group": group,
        "rows": rows,
        "focus": selected if selected in rows else next(iter(rows), None),
        "archive": archive,
        "elapsed": (s["now"].date() - AS_OF).days,
        "query": query,
        "branch": branch,
        "deadline": deadline,
        "deadlines": DEADLINES,
        "tomorrow": s["now"].date() + timedelta(days=1),
        "claim_rows": [row for row in tasks.values() if row["group"] == "claims"],
    }


def _quote(task: dict, state: dict, f: dict, s: dict) -> str:
    action, key, q = f["action"], task["key"], task["quote"]
    if action in {"reply", "won", "lost"} and q.sent_age is not None:
        if action == "won":
            s["alerts"]["schedule:" + key] = Alert(
                "{job} · Devis accepté, planifier une intervention.", job=key
            )
        return {
            "reply": "Réponse reçue",
            "won": "Accepté, transmis au planning",
            "lost": "Refusé",
        }[action]
    if action != "prepare":
        raise ValueError("Action incompatible avec le devis.")
    if q.cents > 2_000_000 and not f.get("approved"):
        raise ValueError("Validation de la direction requise au-delà de 20 000 € HT.")
    if q.sent_age is None:
        state["draft"] = (
            f"{key} · {task['title']} · Vérifier le détail des prix avant envoi."
        )
        return ""
    if (q.warning and not f.get("thread")) or (
        not q.outbound and not f.get("delivery")
    ):
        raise ValueError("Vérifiez le fil de discussion et la remise de l’offre.")
    if not f.get("current"):
        raise ValueError(
            "Vérifiez la validité du devis, le besoin et l’absence de réponse ou de litige."
        )
    state["draft"] = (
        f"Bonjour, avez-vous pu étudier le devis {key} concernant « {task['title']} » ? Nous restons à votre disposition."
    )
    return ""


def _billing(task: dict, f: dict, s: dict) -> str:
    action, key = f["action"], task["key"]
    if (
        action == "link"
        and f.get("invoice") in task["candidates"]
        and f.get("verified")
    ):
        return "Facture vérifiée et associée · " + f["invoice"]
    if task["candidates"]:
        raise ValueError(
            "Rapprochez la facture possible avant toute nouvelle facturation."
        )
    if action != "verify" or not all(
        f.get(k, "").strip() for k in ("operator", "reason", "proof", "signed")
    ):
        raise ValueError(
            "Opérateur, motif, preuve de facturabilité et rapport signé requis."
        )
    if key in s["drafts"]:
        raise ValueError("Un brouillon existe déjà.")
    travel = 6900 if task["city"] == "Lyon" else 7900
    s["drafts"][key] = {
        "id": key,
        "branch": task["machine"]["agence"],
        "client": task["client"],
        "lines": {"Déplacement": travel, "Main-d’œuvre": task["cents"] - travel},
        "total": task["cents"],
        "date": task["day"],
        "status": "review",
        "number": "",
        "reason": "Contrôler le bon signé et les justificatifs · " + f["proof"][:160],
    }
    return "Transmis à Finance pour vérification · " + f["operator"][:60]


def _claim(s: dict, task: dict, state: dict, f: dict) -> str:
    key, part, machine = task["key"], task["part"], task["machine"]
    action, brand = f["action"], machine["marque"]
    if action == "credit":
        ref = f.get("credit_ref", "").strip()
        amount = f.get("amount", "").strip().replace(",", ".")
        if not (task["stage"] == "pending" and f.get("verified") and ref):
            raise ValueError("Vérifiez l’avoir reçu, le bon et la pièce.")
        if any(row["credit_ref"].casefold() == ref.casefold() for row in claims(s)):
            raise ValueError("Cet avoir est déjà rapproché.")
        if not re.fullmatch(r"[0-9]{1,7}(?:\.[0-9]{1,2})?", amount):
            raise ValueError("Montant HT invalide.")
        cents = int(Decimal(amount) * 100)
        if not 0 < cents <= task["cents"]:
            raise ValueError("Vérifiez le montant reçu par rapport à la demande.")
        state.update(credit_ref=ref, credit=cents)
        return "Avoir rapproché · " + ref
    if action == "pending":
        state["pending"] = True
        return "Demande importée · 0 € d’avoir réalisé"
    if action not in {"prepare", "close", "file"}:
        raise ValueError("Action incompatible avec la réclamation.")
    if action == "file" and not state.get("draft"):
        raise ValueError("Préparez la demande avant le dépôt.")
    amount = f"{task['cents'] // 100},{task['cents'] % 100:02d} € HT"
    details = [
        key,
        part,
        machine["equipement_id"],
        brand,
        machine["modele"],
        task["day"].strftime("%d/%m/%Y"),
        amount,
        task["channel"],
    ]
    if task["stage"] == "ticket" and action != "file":
        state["draft"] = " · ".join(details)
        if brand == "Vulcane":
            s["alerts"][f"return:{key}:{part}"] = Alert(
                "{job} · Rapporter {part} au dépôt.", job=key, part=part
            )
        return ""
    if brand in {"Polarys", "Inoxa"}:
        if not f.get("portal"):
            raise ValueError("Confirmez le dépôt manuel sur le portail.")
        result = "Dépôt manuel confirmé"
    else:
        if brand == "Glacéo":
            if not f.get("photo"):
                raise ValueError("Photo de la plaque signalétique requise.")
            details.append("Photo de plaque jointe (simulation)")
        elif brand in {"Frigonord", "Thermaline"}:
            serial = machine["numero_serie"] or f.get("serial", "").strip()
            if not serial:
                raise ValueError("Numéro de série requis.")
            state["serial"] = serial
            details.append("Série " + serial)
        elif brand == "Vulcane":
            if not f.get("returned"):
                raise ValueError("Confirmez le retour de la pièce défectueuse.")
            details.append("Retour confirmé")
        result = "Courriel automatique simulé"
        s["outbox"].setdefault(f"claim:{key}:{part}", " · ".join([result, *details]))
    state["pending"] = True
    return result + " · Avoir attendu · 0 € d’avoir réalisé"


def handle(s: dict, f: dict) -> None:
    key, action = f.get("job", ""), f.get("action", "")
    if key not in _records():
        raise ValueError("Dossier inconnu.")
    task = _view(s, key)
    state = dict(task["state"])
    group = task["group"]
    if (
        group == "claims"
        and state.get("pending")
        and action in {"pending", "close", "prepare", "file"}
    ):
        return
    if task["status"] and not (group == "claims" and action == "credit"):
        raise ValueError("Dossier déjà traité, reporté ou hors délai.")
    reason = f.get("reason", "").strip()[:250]
    closed = ""
    if action == "assign" and f.get("owner", "").strip():
        state["owner"] = f["owner"].strip()[:60]
        label = "Confié à " + state["owner"]
    elif action == "defer":
        try:
            until = date.fromisoformat(f.get("until", ""))
        except ValueError:
            raise ValueError("Date de reprise requise.") from None
        if until <= s["now"].date():
            raise ValueError("Choisissez une date ultérieure.")
        state["until"] = until
        label = "Report au " + until.strftime("%d/%m/%Y")
    elif action == "dismiss" and reason:
        closed = label = "Écarté"
    elif group == "quotes":
        closed = _quote(task, state, f, s)
        label = closed or "Brouillon préparé"
    elif group == "billing":
        closed = label = _billing(task, f, s)
    else:
        closed = _claim(s, task, state, f)
        label = closed or "Ticket Finance · " + task["note"]
    if closed:
        state["closed"] = closed
        state.pop("draft", None)
        if group == "claims" and task["machine"]["marque"] == "Vulcane":
            s["alerts"].pop(f"return:{key}:{task['part']}", None)
    state.setdefault("history", []).append((s["now"], label, reason))
    s.setdefault("followup", {})[key] = state
