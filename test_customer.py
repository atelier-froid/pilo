"""Verify remote actions against the field workflow and the replay inbox."""

from datetime import datetime, timedelta

import pytest
from flask import Flask, render_template

import customer
import field
import i18n
from evidence import read_csv

JID = "PLAN-2026-0031"


@pytest.fixture
def replay() -> dict:
    job = next(
        row
        for row in read_csv("interventions/interventions_planifiees")
        if row["planif_id"] == JID
    )
    now = datetime(2026, 12, 4, 8)
    links: dict = {
        f"{JID}:{scope}": {
            "job": JID,
            "scope": scope,
            "contact": "0612345678",
            "masked": "•••• 78",
            "channel": "SMS",
            "messages": [],
            "assignment": 0,
            "client": job["client_ref"],
            "expires": now + timedelta(days=7),
        }
        for scope in ("tracking", "documents")
    }
    return {
        "now": now,
        "jobs": {
            JID: dict(
                job,
                phase="arrived",
                picked=True,
                arrived=now - timedelta(minutes=65),
                labor_start=now - timedelta(minutes=65),
                labor_end=now,
            )
        },
        "links": links,
        "inbox": {},
        "audit": [],
        "version": 1,
        "alerts": {},
        "outbox": {},
    }


def act(s: dict, action: str, **fields: str) -> None:
    field.handle(s, {"job": JID, "action": action, **fields})


def request(s: dict, link: dict, target: str, **fields: str) -> str:
    customer.handle(s, link, {"action": "customer_code", "target": target, **fields})
    return s["inbox"][f"{JID}:{link['scope']}"].split()[-1]


def page(s: dict, link: dict) -> str:
    app = Flask(__name__)
    app.context_processor(i18n.context)
    app.jinja_env.filters["money"] = str
    with app.test_request_context():
        return render_template("customer.html", **customer.context(s, link))


@pytest.mark.parametrize(
    ("action", "status"),
    [
        ("customer_approve_quote", "approved"),
        ("customer_decline_quote", "declined"),
        ("customer_revise_quote", "revision_requested"),
    ],
)
def test_only_the_buyer_can_decide_once(replay: dict, action: str, status: str) -> None:
    act(replay, "prepare_quote", diagnosis="Privé")
    quote = replay["quotes"][f"DEV-{JID}"]
    buyer = replay["links"][JID + ":documents"]
    tracker = replay["links"][JID + ":tracking"]
    assert "devis" not in page(replay, tracker).lower()
    with pytest.raises(ValueError):
        request(replay, tracker, action)
    code = request(replay, buyer, action)
    assert quote["code"] == code
    assert list(replay["inbox"]) == [JID + ":documents"]
    assert not replay["outbox"]
    html = page(replay, buyer)
    assert "REGUL-KAL-100" in html and code not in html and "Privé" not in html
    form = {"action": action, "code": code, "reason": "Revoir le prix"}
    customer.handle(replay, buyer, form)
    assert quote["status"] == status and quote["code_used"]
    assert not replay["inbox"] and code not in str(replay["audit"])
    with pytest.raises(ValueError):
        customer.handle(replay, buyer, form)


def test_revision_invalidates_previous_decision(replay: dict) -> None:
    buyer = replay["links"][JID + ":documents"]
    act(replay, "prepare_quote")
    code = request(replay, buyer, "customer_approve_quote")
    act(replay, "revise_quote")
    with pytest.raises(ValueError):
        customer.handle(
            replay, buyer, {"action": "customer_approve_quote", "code": code}
        )
    assert not replay["jobs"][JID]["approved"]


def test_unsigned_report_can_be_acknowledged_but_not_edited(replay: dict) -> None:
    link = replay["links"][JID + ":tracking"]
    act(
        replay,
        "sign_technician",
        tech_signature="Technicien",
        note="Privé",
        elapsed_min="65",
    )
    code = request(replay, link, "customer_sign")
    html = page(replay, link)
    assert "65 min" in html and "Privé" not in html and code not in html
    customer.handle(
        replay,
        link,
        {
            "action": "customer_sign",
            "signature": "Client",
            "code": code,
            "elapsed_min": "5",
            "job": "Autre",
            "outcome": "client_absent",
        },
    )
    report = replay["reports"][JID]
    assert report["status"] == "signed" and report["elapsed_min"] == 65
    assert report["customer_signature"] == "Client" and len(replay["drafts"]) == 1
    assert not replay["outbox"] and JID + ":tracking" not in replay["inbox"]


def test_blank_signature_does_not_consume_the_code(replay: dict) -> None:
    key = JID + ":tracking"
    link = replay["links"][key]
    act(replay, "sign_technician", tech_signature="Technicien")
    form = {"action": "customer_sign", "code": request(replay, link, "customer_sign")}
    for fields in ({}, {"signature": " \t "}):
        with pytest.raises(ValueError, match="signature"):
            customer.handle(replay, link, {**form, **fields})
        assert replay["inbox"][key].endswith(form["code"])
        assert replay["reports"][JID]["status"] == "awaiting_signatures"
    customer.handle(replay, link, {**form, "signature": "Client"})
    assert replay["reports"][JID]["status"] == "signed"
    assert key not in replay["inbox"]


def test_reopened_absence_allows_a_new_slot_offer(replay: dict) -> None:
    for version in (1, 2):
        if version == 2:
            act(replay, "reopen_report")
        act(replay, "sign_technician", outcome="client_absent", tech_signature="Technicien")
        assert len(replay["outbox"]) == version
        assert f"field:{JID}:reschedule:v{version}" in replay["outbox"]


def test_wrong_action_or_stale_scope_cannot_authorize_signature(replay: dict) -> None:
    link = replay["links"][JID + ":tracking"]
    act(replay, "sign_technician", tech_signature="Technicien")
    code = request(replay, link, "customer_dispute")
    with pytest.raises(ValueError):
        customer.handle(
            replay,
            link,
            {"action": "customer_sign", "code": code, "signature": "Client"},
        )
    code = request(replay, link, "customer_dispute")
    customer.handle(
        replay, link, {"action": "customer_dispute", "reason": "Durée", "code": code}
    )
    assert replay["reports"][JID]["disputed"] and not replay["drafts"]
    assert "Durée" in str(replay["alerts"])
    assert not customer.context(replay, dict(link))["customer"]
    replay["jobs"][JID]["assignment"] = 1
    assert not customer.context(replay, link)["customer"]


def test_change_preserves_appointment_and_checks_expiry(replay: dict) -> None:
    link = replay["links"][JID + ":tracking"]
    replay["jobs"][JID]["phase"] = "planned"
    initial = replay["jobs"][JID].copy()
    form = {"action": "customer_change", "reason": "Demain matin"}
    code = request(replay, link, form["action"])
    replay["now"] += timedelta(minutes=10)
    with pytest.raises(ValueError):
        customer.handle(replay, link, {**form, "code": code})
    code = request(replay, link, form["action"])
    customer.handle(replay, link, {**form, "code": code})
    assert replay["jobs"][JID] == initial and JID in replay["change_requests"]


@pytest.mark.parametrize("changed", [{"client_ref": "411LY1886"}, {"assignment": 1}])
def test_change_request_stays_with_its_client_and_assignment(
    replay: dict, changed: dict
) -> None:
    key = JID + ":tracking"
    link = replay["links"][key]
    job = replay["jobs"][JID]
    job["phase"] = "planned"
    action = "customer_change"
    form = {"action": action, "reason": "Demain", "code": request(replay, link, action)}
    customer.handle(replay, link, form)
    assert action not in customer.context(replay, link)["customer"]["actions"]
    job.update(changed)
    assert not customer.context(replay, link)["customer"]
    renewed = dict(link, client=job["client_ref"], assignment=job.get("assignment", 0))
    replay["links"][key] = renewed
    view = customer.context(replay, renewed)["customer"]
    assert action in view["actions"] and "message" not in view
    code = request(replay, renewed, action)
    customer.handle(replay, renewed, {**form, "code": code, "reason": "Vendredi"})
    assert replay["change_requests"][JID]["reason"] == "Vendredi"


@pytest.mark.parametrize("outcome", ["client_absent", "piece_manquante"])
def test_followup_rechecks_availability_and_preserves_choice(
    replay: dict, outcome: str
) -> None:
    link = replay["links"][JID + ":tracking"]
    act(
        replay,
        "submit_report",
        outcome=outcome,
        missing_ref="REGUL-KAL-100",
        tech_signature="Technicien",
        customer_signature="Client" if outcome == "piece_manquante" else "",
    )
    if outcome == "piece_manquante":
        assert not customer.context(replay, link)["customer"].get("slots")
        act(replay, "receive_part")
    action = "customer_followup"
    slots = customer.context(replay, link)["customer"]["slots"]
    choice = next(iter(slots))
    replay["now"] = datetime.fromisoformat(choice.replace("|", "T")[:16])
    code = request(replay, link, action, choice=choice)
    replay["now"] += timedelta(minutes=1)
    with pytest.raises(ValueError):
        customer.handle(replay, link, {"action": action, "code": code})
    choice = next(iter(customer.context(replay, link)["customer"]["slots"]))
    code = request(replay, link, action, choice=choice)
    customer.handle(
        replay, link, {"action": action, "code": code, "slot": "00:00-01:00"}
    )
    booked = replay["jobs"][replay["reschedule_requests"][JID]["return_job_id"]]
    assert choice == f"{booked['date_prevue']}|{booked['creneau_prevu']}"
    assert list(replay["outbox"]) == [
        f"field:{JID}:reschedule:v1", booked["planif_id"] + ":tracking"
    ]
