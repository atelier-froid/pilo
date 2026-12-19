"""Job-scoped customer decisions, under the same replay lock as field actions."""

from datetime import timedelta
from secrets import compare_digest, randbelow

import field
from messages import Alert

BUYER = {
    "customer_approve_quote": "Accepter le devis",
    "customer_decline_quote": "Refuser le devis",
    "customer_revise_quote": "Demander une révision",
}


def _view(s: dict, link: dict) -> dict:
    jid, scope = link["job"], link["scope"]
    job = s["jobs"].get(jid)
    if (
        not job
        or job["planif_id"] != jid
        or scope not in ("tracking", "documents")
        or s["links"].get(f"{jid}:{scope}") is not link
        or s["now"] >= link["expires"]
        or job.get("phase") == "cancelled"
        or link.get("assignment", 0) != job.get("assignment", 0)
        or not job.get("client_ref")
        or link.get("client") != job["client_ref"]
    ):
        return {}
    view: dict = {"actions": {}}
    if scope == "documents":
        quote = s.get("quotes", {}).get(f"DEV-{jid}")
        if (
            quote
            and quote["id"] == f"DEV-{jid}"
            and quote["client"] == job["client_ref"]
            and quote["job_id"] == jid
        ):
            current = quote["versions"][-1]
            view["quote"] = {
                "id": quote["id"],
                "version": current["version"],
                "lines": dict(current["lines"]),
                "total": current["total"],
                "status": current["status"],
            }
            if current["status"] == "pending" and not current["code_used"]:
                view["actions"] = BUYER
        return view

    report = s.get("reports", {}).get(jid, {})
    if job.get("phase", "planned") == "planned":
        change = s.get("change_requests", {}).get(jid, {})
        if change.get("client") == job["client_ref"] and change.get(
            "assignment"
        ) == job.get("assignment", 0):
            view["message"] = "Demande transmise. Votre rendez-vous reste confirmé."
        else:
            view["actions"]["customer_change"] = "Demander un changement"
    elif (
        job.get("phase") == "arrived"
        and report.get("status") == "awaiting_signatures"
        and report.get("tech_signature")
        and not report.get("customer_signature")
        and report.get("job_id") == jid
    ):
        if report.get("disputed"):
            view["message"] = "Désaccord enregistré. Le bureau vous recontactera."
        else:
            view["report"] = {
                "outcome": field.OUTCOMES[report["outcome"]]["label"],
                "minutes": report["elapsed_min"],
                "parts": dict(report["parts"]),
                "version": report["version"],
            }
            view["actions"] = {
                "customer_sign": "Signer le compte rendu",
                "customer_dispute": "Signaler un désaccord",
            }
    elif job.get("phase") == "signed":
        view["message"] = "Compte rendu signé."
        if report.get("job_id") == jid:
            view["outcome"] = field.OUTCOMES[report["outcome"]]["label"]
            if report.get("replacement_quote_id"):
                view["next_step"] = "Devis de remplacement en préparation."
            task = s.get("supply_tasks", {}).get(report.get("supply_task_id"))
            if task and task["status"] == "commandee":
                view["next_step"] = Alert(
                    "Pièce commandée · Livraison prévue le {date}.",
                    date=task["expected"].strftime("%d/%m/%Y"),
                )
            elif task and task["status"] == "recue":
                view["next_step"] = "Pièce reçue."
        request = s.get("reschedule_requests", {}).get(jid)
        if (
            request
            and request["client"] == job["client_ref"]
            and request["job_id"] == jid
        ):
            if request["status"] == "planifiee":
                visit = s["jobs"].get(request["return_job_id"])
                if (
                    visit
                    and visit["client_ref"] == job["client_ref"]
                    and visit.get("phase") != "cancelled"
                ):
                    day = "/".join(reversed(visit["date_prevue"].split("-")))
                    view["message"] = (
                        f"Visite confirmée le {day} · {visit['creneau_prevu']}."
                    )
            else:
                view["slots"] = {
                    f"{opt['date']}|{opt['slot']}": opt["label"]
                    for opt in field.followup_slots(s, job)
                }
                if view["slots"]:
                    view["actions"]["customer_followup"] = "Confirmer le créneau"
                else:
                    view["message"] = (
                        "Le bureau vous rappellera pour convenir d’un créneau."
                    )
    return view


def _revision(s: dict, link: dict, view: dict, choice: str) -> tuple:
    jid = link["job"]
    job = s["jobs"][jid]
    request = s.get("reschedule_requests", {}).get(jid, {})
    report = s.get("reports", {}).get(jid, {})
    return (
        job["date_prevue"],
        job["creneau_prevu"],
        job.get("assignment", 0),
        job.get("equipement_id"),
        job["client_ref"],
        report.get("tech_signed_at"),
        view.get("quote"),
        view.get("report"),
        request.get("attempted_at"),
        choice,
        view.get("slots", {}).get(choice),
    )


def context(s: dict, link: dict) -> dict:
    view = _view(s, link)
    pending = link.get("customer_challenge")
    if (
        pending
        and pending["target"] in view.get("actions", {})
        and s["now"] < pending["until"]
        and pending["revision"] == _revision(s, link, view, pending["choice"])
    ):
        view["pending"] = pending["target"]
        view["choice"] = pending["choice"]
    return {"customer": view}


def handle(s: dict, link: dict, form: dict) -> None:
    view = context(s, link)["customer"]
    action = form.get("action")
    sending = action == "customer_code"
    target = form.get("target") if sending else action
    if target not in view.get("actions", {}):
        raise ValueError("Action indisponible pour cette intervention.")
    jid, now = link["job"], s["now"]
    key = f"{jid}:{link['scope']}"
    label = view["actions"][target]
    if sending:
        choice = form.get("choice", "")
        if target == "customer_followup" and choice not in view["slots"]:
            raise ValueError("Ce créneau n’est plus disponible.")
        if target in BUYER:
            quote = s["quotes"][view["quote"]["id"]]
            code = field._buyer_code(quote["versions"])
            quote["versions"][-1]["code"] = quote["code"] = code
            link.pop("challenge", None)
            s["inbox"].pop(quote["id"], None)
        else:
            code = f"{randbelow(1_000_000):06d}"
        link["customer_challenge"] = {
            "target": target,
            "choice": choice,
            "code": code,
            "revision": _revision(s, link, view, choice),
            "until": min(link["expires"], now + timedelta(minutes=10)),
        }
        s["inbox"][key] = f"{jid} · {label} · Code à usage unique {code}"
        label = "Code envoyé · " + label
    else:
        signature = form.get("signature", "").strip()[:100]
        if target == "customer_sign" and not signature:
            raise ValueError("Saisissez votre signature.")
        challenge = link.pop("customer_challenge", None)
        s["inbox"].pop(key, None)
        code = form.get("code", "").strip()
        if (
            not challenge
            or view.get("pending") != target
            or not code.isascii()
            or not compare_digest(challenge["code"], code)
        ):
            raise ValueError("Code invalide ou expiré. Demandez un nouveau code.")
        reason = form.get("reason", "").strip()[:500]
        if target in ("customer_approve_quote", "customer_decline_quote"):
            quote = view["quote"]
            field.handle(
                s,
                {
                    "action": target.removeprefix("customer_"),
                    "job": jid,
                    "code": code,
                    "quote_id": f"{quote['id']}:v{quote['version']}",
                },
            )
        elif target == "customer_sign":
            field.handle(
                s,
                {
                    "action": "sign_customer",
                    "job": jid,
                    "customer_signature": signature,
                },
            )
        elif target == "customer_followup":
            day, slot = challenge["choice"].split("|")
            field.handle(
                s, {"action": "book_followup", "job": jid, "date": day, "slot": slot}
            )
        else:
            if not reason:
                raise ValueError("Précisez le motif de votre demande.")
            if target == "customer_change":
                job = s["jobs"][jid]
                s.setdefault("change_requests", {})[jid] = {
                    "at": now,
                    "reason": reason,
                    "client": job["client_ref"],
                    "assignment": job.get("assignment", 0),
                }
            elif target == "customer_dispute":
                s["reports"][jid]["disputed"] = True
            elif target == "customer_revise_quote":
                quote = s["quotes"][view["quote"]["id"]]
                quote["versions"][-1].update(
                    status="revision_requested", code_used=True
                )
                field._sync_quote_mirror(quote)
            s["alerts"][f"{jid}:{target}"] = Alert(
                "{job} · {label} · {reason}", job=jid, label=label, reason=reason
            )
    s["version"] += 1
    s["audit"].append((now, "customer", label, jid, s["version"], ""))
