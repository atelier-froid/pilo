"""Simulated delivery to the confirmed recipient of one work order."""

from datetime import timedelta
from secrets import token_urlsafe

from messages import Alert


def _callback(s: dict, jid: str) -> None:
    s["alerts"]["callback:" + jid] = Alert(
        "{job} · Rappeler le client, vérifier le destinataire du suivi.", job=jid
    )


def _send(s: dict, link: dict, key: str, message: str) -> None:
    if key in s["outbox"]:
        return
    s["outbox"][key] = (
        f"{link['channel']} simulé · {link['masked']} · {link['job']} · {message}"
    )
    # Revocation or replacement must also withdraw the links from prior messages.
    link["messages"].append(key)


def issue(s: dict, job: dict, scope: str, contact: str, message: str) -> None:
    jid = job["planif_id"]
    if "@" in contact:
        channel, masked = "E-mail", contact[:1] + "••••@••••"
    elif len(contact) == 10 and contact.startswith(("06", "07")) and contact.isdigit():
        channel, masked = "SMS", "•••• " + contact[-2:]
    else:
        _callback(s, jid)
        return
    if scope == "tracking":
        s["alerts"].pop("callback:" + jid, None)
    key = jid + ":" + scope
    s.setdefault("inbox", {}).pop(key, None)
    link = s.setdefault("links", {})[key] = {
        "token": token_urlsafe(),
        "job": jid,
        "assignment": job.get("assignment", 0),
        "scope": scope,
        "client": job["client_ref"],
        "expires": s["now"] + timedelta(days=7),
        "contact": contact,
        "channel": channel,
        "masked": masked,
        "messages": [],
    }
    s["outbox"].pop(key, None)
    _send(s, link, key, message)


def active(s: dict, job: dict) -> dict | None:
    """Only an active tracking link authorizes updates, never a documents link."""
    jid = job["planif_id"]
    link = s.get("links", {}).get(jid + ":tracking")
    if (
        not link
        or link["client"] != job["client_ref"]
        or link["assignment"] != job.get("assignment", 0)
        or s["now"] >= link["expires"]
    ):
        _callback(s, jid)
        return None
    return link


def notify(s: dict, job: dict, key: str, message: str) -> None:
    link = active(s, job)
    if link:
        if link["assignment"]:
            key += f":assignment:{link['assignment']}"
        _send(s, link, key, message)
