"""Replay an unknown contact from intake through the separate phone link."""

from datetime import timedelta

import pytest

import access
from app import app
from test_app import post, state


@pytest.fixture
def office():
    app.config["TESTING"] = True
    staff = app.test_client()
    staff.get("/booking")
    post(staff, "send_code", "/booking", contact="lyon@example.invalid")
    post(staff, "verify_code", "/booking", code=state(staff)["booking"]["code"])
    post(
        staff,
        "submit_unknown",
        "/booking",
        name="Camille",
        site_address="Lyon",
        machine_type="Machine à glaçons",
        machine_brand="Frigonord",
        description="Ne fait plus de glaçons",
    )
    return staff


def record(office) -> dict:
    s = state(office)
    return s["booking_requests"][s["booking"]["unknown_ref"]]


def confirm(office, **fields: str) -> str:
    form = {
        "job": record(office)["reference"],
        "client": "411LY1886",
        "machine": "EQ-275562",
        "site_confirmed": "yes",
        "authorized": "yes",
    }
    s = state(office)
    office.post(
        "/access",
        data={
            **form,
            **fields,
            "action": "confirm_request",
            "guard": s["guard"],
            "version": s["version"],
        },
    )
    return "/demande/" + record(office)["link"]["token"]


def test_office_match_and_single_job_on_separate_phone(office) -> None:
    phone = app.test_client()
    ref = record(office)["reference"]
    status = "/demande/" + record(office)["link"]["token"]
    assert status in office.get("/booking").text
    received = phone.get(status).text
    assert "Demande reçue" in received
    for text in ("Camille", "411LY", "EQ-", "créneau", "Frigonord", "Premium"):
        assert text not in received
    assert "EQ-275562" in office.get(f"/access?ref={ref}&client=411LY1886").text
    assert confirm(office, authorized="") == status
    assert confirm(office, site_confirmed="") == status
    assert confirm(office, machine="EQ-272478") == status
    phone.post(status, data={"action": "book", "slot": "2026-12-01|08:00-10:00"})
    assert not record(office).get("booking")
    state(office)["now"] += timedelta(minutes=5)
    private = confirm(office)
    assert private != status and phone.get(status).status_code == 410
    assert "marchandise" in phone.get(private).text
    slots = phone.post(
        private, data={"action": "goods", "goods": "oui"}, follow_redirects=True
    )
    assert "08:00-10:00" in slots.text and "10:00-12:00" not in slots.text
    for text in ("E093", "P1", "411LY1704", "EQ-272478", "premium@example.invalid"):
        assert text not in slots.text
    selected = {
        "action": "book",
        "slot": "2026-12-01|08:00-10:00",
        "machine": "EQ-272478",
    }
    done = phone.post(private, data=selected, follow_redirects=True)
    assert "Mon intervention" in done.text
    phone.post(private, data=selected)
    s = state(office)
    matches = [job for job in s["jobs"].values() if job.get("request_ref") == ref]
    assert len(matches) == 1 and matches[0]["equipement_id"] == "EQ-275562"
    assert matches[0]["deadline"] == record(office)["requested_at"] + timedelta(hours=4)
    assert "lyon@example.invalid" not in s["booking_rights"]
    assert private.split("/")[-1] not in str(s["audit"])
    assert "booked" not in s


def test_tariff_code_does_not_survive_link_replacement(office) -> None:
    phone = app.test_client()
    path = confirm(office, client="411LY1704", machine="EQ-272478")
    phone.post(path, data={"action": "goods", "goods": "non"})
    book = {"action": "book", "slot": "2026-12-01|08:00-10:00"}
    phone.post(path, data=book)
    assert not record(office)["booking"].get("booked_planif_id")
    phone.post(path, data={"action": "request_price_code"})
    old_code = record(office)["booking"]["price_code"]
    assert old_code not in phone.get(path).text
    post(office, "reissue_request", "/access", job=record(office)["reference"])
    assert phone.get(path).status_code == 410
    path = "/demande/" + record(office)["link"]["token"]
    phone.post(path, data={"action": "accept_price", "code": old_code})
    assert "Choisir un créneau" not in phone.get(path).text
    phone.post(path, data={"action": "request_price_code"})
    code = record(office)["booking"]["price_code"]
    phone.post(path, data={"action": "accept_price", "code": code})
    assert "Choisir un créneau" in phone.get(path).text
    assert (
        "Rendez-vous confirmé"
        in phone.post(path, data=book, follow_redirects=True).text
    )


def test_reissue_needs_verified_site_and_slot_authority(office):
    item = record(office)
    form = {"action": "reissue_request", "job": item["reference"]}
    with pytest.raises(ValueError):
        access.handle(state(office), form)
    assert item["link"]["scope"] == "status"
    path = confirm(office)
    record(office)["booking"]["verified"] = False
    with pytest.raises(ValueError):
        access.handle(state(office), form)
    assert app.test_client().get(path).status_code == 410


def test_expired_link_can_only_be_replaced_for_a_current_recipient(office) -> None:
    phone = app.test_client()
    path = confirm(office)
    assert access.lookup({}, path.split("/")[-1]) is None
    state(office)["now"] += timedelta(days=7)
    assert phone.get(path).status_code == 410
    response = phone.post(path, data={"action": "renew"})
    new = "/demande/" + record(office)["link"]["token"]
    assert "renouvellement reçue" in response.text and new not in response.text
    assert new in office.get("/access").text and phone.get(path).status_code == 410
    assert new != path and phone.get(new).status_code == 200
    post(office, "revoke_request", "/access", job=record(office)["reference"])
    assert phone.post(new, data={"action": "renew"}).status_code == 410
    assert "link" not in record(office)
