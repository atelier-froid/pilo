"""Office verification and private slot selection for a single incoming request."""

import re
from datetime import timedelta
from secrets import token_urlsafe

import booking
from dispatch import BRANCHES

PAGE_SIZE = 12


def _requests(s: dict) -> dict:
    return {
        ref: row
        for ref, row in s.get("booking_requests", {}).items()
        if row.get("type") == "inconnue"
    }


def context(s: dict, args: dict) -> dict:
    rows = _requests(s)
    selected = rows.get(args.get("ref")) or next(iter(rows.values()), None)
    query = args.get("q", "").strip()
    branch = args["branch"] if args.get("branch") in BRANCHES else ""
    clients = booking._clients()
    cities = sorted({site["city"] for site in clients.values() if site["city"]})
    city = args["city"] if args.get("city") in cities else ""
    searching = bool(query or branch or city)
    sites = [
        site
        for site in clients.values()
        if searching
        and (not branch or site["branch"] == branch)
        and (not city or site["city"] == city)
        and query.casefold()
        in " ".join(
            site[k] for k in ("id", "name", "city", "address", "postal")
        ).casefold()
    ]
    offset = (
        int(args["offset"])
        if re.fullmatch(r"[0-9]{1,5}", args.get("offset", ""))
        else 0
    )
    if offset >= len(sites) or offset % PAGE_SIZE:
        offset = 0
    page = sites[offset : offset + PAGE_SIZE]
    client = args.get("client", "")
    if searching and clients.get(client) not in page:
        client = ""
    return {
        "requests": list(rows.values()),
        "selected": selected,
        "query": query,
        "branch": branch,
        "city": city,
        "cities": cities,
        "searching": searching,
        "offset": offset,
        "page_size": PAGE_SIZE,
        "matches": len(sites),
        "sites": page,
        "site": clients.get(client),
        "machines": booking._equipment_by_client().get(client, []),
    }


def _active(s: dict, record: dict, link: dict) -> bool:
    if link.get("scope") == "slots":
        site = record.get("client")
        data = record.get("booking", {})
        if not (
            site
            and site in booking._clients()
            and site == link.get("client")
            and data.get("verified")
            and data.get("site") == site
            and site in data.get("allowed_sites", [])
            and data.get("contact_norm") == link.get("contact")
        ):
            return False
    elif link.get("scope") != "status":
        return False
    return (
        record.get("link") is link
        and link["contact"] == record["contact_norm"]
        and link["contact"] == booking._norm_contact(record["contact"])[1]
        and link["reference"] == record["reference"]
    )


def lookup(s: dict, token: str) -> dict | None:
    for row in _requests(s).values():
        link = row.get("link")
        if (
            link
            and token == link["token"]
            and _active(s, row, link)
            and s["now"] < link["expires"]
        ):
            return link
    return None


def _session(s: dict, row: dict) -> dict:
    """Reuse the booking engine without reading or replacing the guest's other booking."""
    data = row["booking"]
    return {
        **s,
        "booking": data,
        "booked": data.get("booked_planif_id", ""),
        "booking_rights": {row["contact_norm"]: [row["client"]]},
    }


def _record_event(s: dict, ref: str, event: str) -> None:
    s["version"] = s.get("version", 0) + 1
    s.setdefault("audit", []).append(
        (s["now"], "customer", event, ref, s["version"], "")
    )


def _withdraw(s: dict, row: dict) -> None:
    row.pop("link", None)
    data = row.get("booking", {})
    data.pop("price_code", None)
    s["outbox"].pop(data.pop("price_outbox_key", ""), None)
    s["outbox"].pop("request:" + row["reference"], None)
    if "tracking" in row:
        key = data["booked_planif_id"] + ":tracking"
        if s["links"].get(key) is row.pop("tracking"):
            s["links"].pop(key)
            s.get("inbox", {}).pop(key, None)


def _issue(s: dict, row: dict) -> None:
    _withdraw(s, row)
    row["link"] = booking.request_link(row, s["now"], "slots")
    row["link"]["client"] = row["client"]
    ref = row["reference"]
    row["status"] = "Lien envoyé"
    s["outbox"]["request:" + ref] = (
        f"{ref} · Lien de réservation envoyé au contact vérifié (simulation)."
    )


def renew(s: dict, token: str) -> bool:
    for row in _requests(s).values():
        link = row.get("link")
        if (
            link
            and link["token"] == token
            and link["scope"] == "slots"
            and _active(s, row, link)
            and s["now"] >= link["expires"]
            and not row["booking"].get("booked_planif_id")
        ):
            _issue(s, row)
            _record_event(s, row["reference"], "Renouvellement du lien privé")
            return True
    return False


def handle(s: dict, form: dict) -> None:
    ref = form.get("job", "")
    row = _requests(s).get(ref)
    if not row:
        raise ValueError("Demande introuvable.")
    if form["action"] == "revoke_request":
        _withdraw(s, row)
        row["status"] = "Accès révoqué"
        return
    if row.get("booking", {}).get("booked_planif_id"):
        raise ValueError("Le rendez-vous est déjà confirmé.")
    if form["action"] == "reissue_request":
        if row.get("link", {}).get("scope") != "slots" or not _active(
            s, row, row["link"]
        ):
            raise ValueError("Vérifiez à nouveau les droits du contact.")
        _issue(s, row)
        return
    if (
        form["action"] != "confirm_request"
        or row.get("link", {}).get("scope") == "slots"
        or form.get("site_confirmed") != "yes"
        or form.get("authorized") != "yes"
        or booking._norm_contact(row["contact"])[1] != row["contact_norm"]
    ):
        raise ValueError("Confirmez le site et les droits du contact avant l’envoi.")
    client, machine = form.get("client", ""), form.get("machine", "")
    if client not in booking._clients() or (
        machine != "autre"
        and booking._equipments().get(machine, {}).get("client_ref") != client
    ):
        raise ValueError("Choisissez une machine de ce site.")
    row["client"] = client
    row["booking"] = {
        "verified": True,
        "contact_norm": row["contact_norm"],
        "allowed_sites": [client],
        "site": client,
        "requested_at": row["requested_at"],
    }
    scoped = _session(s, row)
    booking.handle(
        scoped,
        {
            "action": "describe",
            "reason": "depannage",
            "machine": machine,
            "machine_type": row["machine_type"],
            "machine_brand": row["machine_brand"],
            "symptom": row["description"],
            "photo": row["photo"],
        },
    )
    row["booking"] = scoped["booking"]
    _issue(s, row)
    s["alerts"].pop(f"booking-unknown-{ref}", None)


def _resolve(s: dict, link: dict | None) -> dict:
    if not link or lookup(s, link["token"]) is not link:
        raise ValueError("Lien indisponible.")
    return s["booking_requests"][link["reference"]]


def request_context(s: dict, link: dict) -> dict:
    row = _resolve(s, link)
    if link["scope"] == "status":
        return {"received": True}
    data = row["booking"]
    jid = data.get("booked_planif_id")
    if jid:
        current = s["links"].get(jid + ":tracking", {})
        can_track = (
            current
            and s["now"] < current["expires"]
            and current["assignment"] == s["jobs"][jid].get("assignment", 0)
            and current["client"] == s["jobs"][jid]["client_ref"] == row["client"]
            and row.get("tracking") is current
        )
        job = s["jobs"][jid]
        day = "/".join(reversed(job["date_prevue"].split("-")))
        return {
            "confirmed": True,
            "appointment": f"{day} · {job['creneau_prevu']}",
            "tracking": current["token"] if can_track else None,
        }
    view = booking.context(_session(s, row), {})
    return {
        "reference": row["reference"],
        "machine": view["machine_summary"],
        "site_name": view["site"]["name"],
        "goods_question": view["show_goods_question"],
        "price_lines": view["price_lines"],
        "price_accepted": view["price_accepted"],
        "on_call": (view["price"] or {}).get("on_call"),
        "code_sent": view["price_code_sent"],
        "no_slots": view["no_slots"],
        "slots": [
            {
                "label": slot["label"],
                "value": f"{slot['date']}|{slot['slot']}",
                "surcharge": slot["surcharge"],
            }
            for slot in view["slots"]
            if view["price_accepted"]
        ],
    }


def request_handle(s: dict, link: dict | None, form: dict) -> None:
    row = _resolve(s, link)
    if not link or link["scope"] != "slots" or row["booking"].get("booked_planif_id"):
        raise ValueError("Réservation indisponible.")
    action = form.get("action")
    scoped = _session(s, row)
    if action == "goods" and booking.context(scoped, {})["show_goods_question"]:
        if form.get("goods") not in {"oui", "non"}:
            raise ValueError("Précisez si la marchandise est en jeu.")
        booking.handle(scoped, {"action": "describe", "goods": form["goods"]})
    elif action in {"request_price_code", "accept_price"}:
        booking.handle(scoped, {"action": action, "code": form.get("code", "")})
    elif action == "book":
        booking.handle(
            scoped,
            {
                "action": action,
                "date": form.get("date", ""),
                "slot": form.get("slot", ""),
            },
        )
        jid = scoped["booked"]
        s["jobs"][jid]["request_ref"] = row["reference"]
        key = jid + ":tracking"
        row["tracking"] = s.setdefault("links", {})[key] = {
            "token": token_urlsafe(),
            "job": jid,
            "scope": "tracking",
            "assignment": 0,
            "client": row["client"],
            "expires": s["now"] + timedelta(days=7),
        }
        row["status"] = "Rendez-vous confirmé"
        s["outbox"][key] = f"Confirmation simulée · {jid}"
    else:
        raise ValueError("Action indisponible.")
    row["booking"] = scoped["booking"]
    _record_event(s, row["reference"], action)
