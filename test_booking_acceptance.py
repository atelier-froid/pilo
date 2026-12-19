"""Replay the customer booking scenarios from SPEC.md against the pinned export."""

from copy import deepcopy
from datetime import datetime, timedelta

import pytest

import booking
from evidence import read_csv

ICE = {"machine": "EQ-275562", "symptom": "Ne fait plus de glaçons"}
LEAK = "Fuite ou flaque au sol"


def visit(site: str = "411LY1886") -> dict:
    contact = {
        "411LY1886": "premium@example.invalid",
        "411LY2132": "devis@example.invalid",
        "411LY1704": "morel@example.invalid",
        "411LY2090": "lycee@example.invalid",
    }[site]
    state: dict = {
        "booking_rights": {contact: [site]},
        "now": datetime(2026, 12, 1, 7, 30),
        "jobs": {
            row["planif_id"]: row
            for row in read_csv("interventions/interventions_planifiees")
        },
    }
    booking.handle(state, {"action": "send_code", "contact": contact})
    booking.handle(state, {"action": "verify_code", "code": state["booking"]["code"]})
    booking.handle(state, {"action": "select_site", "site": site})
    return state


def approve_price(state: dict) -> None:
    booking.handle(state, {"action": "request_price_code"})
    booking.handle(
        state, {"action": "accept_price", "code": state["booking"]["price_code"]}
    )


def describe(state: dict, reason: str = "depannage", **fields: str) -> dict:
    booking.handle(state, {"action": "describe", "reason": reason, **fields})
    return booking.context(state, {})


def reserve(state: dict, view: dict) -> dict:
    first = view["slots"][0]
    booking.handle(
        state, {"action": "book", "date": first["date"], "slot": first["slot"]}
    )
    return state["jobs"][state["booked"]]


@pytest.mark.parametrize("authorized", ["CLI-10106", "CLI-10111"])
def test_shared_email_only_shows_confirmed_site(authorized: str) -> None:
    email = "gerance@fournilmorandparis-20e.fr"
    state: dict = {"booking_rights": {email: [authorized]}}
    booking.handle(state, {"action": "send_code", "contact": email})
    assert not booking.context(state, {})["sites"]
    booking.handle(state, {"action": "verify_code", "code": state["booking"]["code"]})
    view = booking.context(state, {})
    assert [site["id"] for site in view["sites"]] == [authorized]
    assert not view["machines"]
    booking.handle(state, {"action": "select_site", "site": authorized})
    assert {machine["id"] for machine in booking.context(state, {})["machines"]} == {
        machine["equipement_id"]
        for machine in read_csv("parc/parc_equipements")
        if machine["client_ref"] == authorized
    }


def test_premium_breakdown_requires_context_and_respects_four_hours() -> None:
    state = visit()
    initial = describe(state, **ICE)
    assert initial["show_goods_question"] and not initial["slots"]
    assert ICE["symptom"] in initial["symptoms"] and len(initial["symptoms"]) == 6
    view = describe(state, **ICE, goods_at_risk="oui")
    assert [(slot["date"], slot["slot"]) for slot in view["slots"]] == [
        ("2026-12-01", "08:00-10:00")
    ]
    job = reserve(state, view)
    assert job["deadline"] == datetime(2026, 12, 1, 11, 30)
    assert job["competence"] == "froid"
    assert job["priorite"] == "P1" and job["contrat_id"] == "CT-LY-1501"
    assert "priorite" not in booking.context(state, {})["booked_job"]


def test_deadline_does_not_move_while_customer_decides() -> None:
    state = visit()
    describe(state, **ICE)
    state["now"] += timedelta(minutes=45)
    view = describe(state, **ICE, goods_at_risk="oui")
    assert not view["slots"] and view["dispatch_requested"]


def test_price_code_is_fresh_and_single_use() -> None:
    state = visit("411LY1704")
    describe(state, machine="EQ-272478", symptom=LEAK)
    booking.handle(state, {"action": "request_price_code"})
    code = state["booking"]["price_code"]
    assert code in booking.context(state, {})["simulated_price_message"]
    state["now"] += timedelta(minutes=10)
    with pytest.raises(ValueError):
        booking.handle(state, {"action": "accept_price", "code": code})
    booking.handle(state, {"action": "request_price_code"})
    action = {"action": "accept_price", "code": state["booking"]["price_code"]}
    booking.handle(state, action)
    with pytest.raises(ValueError):
        booking.handle(state, action)
    before = deepcopy(state)
    booking.context(
        state,
        {"machine": "EQ-272486", "reason": "etancheite", "quote_id": "DLY-260388"},
    )
    assert state == before


def test_contact_without_explicit_rights_goes_to_dispatch() -> None:
    state: dict = {"booking_rights": {}}
    booking.handle(
        state, {"action": "send_code", "contact": "gerance@fournilmorandparis-20e.fr"}
    )
    booking.handle(state, {"action": "verify_code", "code": state["booking"]["code"]})
    assert booking.context(state, {})["step"] == "unknown"


def test_disruptive_fault_skips_question_and_uses_24_hours() -> None:
    state = visit()
    state["now"] = datetime(2026, 12, 1, 11)
    view = describe(state, machine=ICE["machine"], symptom=LEAK)
    assert not view["show_goods_question"]
    assert [(slot["date"], slot["slot"]) for slot in view["slots"]] == [
        ("2026-12-01", "13:30-15:30"),
        ("2026-12-01", "15:30-17:30"),
        ("2026-12-02", "08:00-10:00"),
    ]
    assert reserve(state, view)["priorite"] == "P2"


def test_lyon_price_requires_acceptance_before_booking() -> None:
    state = visit("411LY1704")
    view = describe(state, machine="EQ-272478", symptom=LEAK)
    assert not view["quotes"] and view["price_required"]
    assert {item["value"] for item in view["reasons"]} == {"depannage", "etancheite"}
    price = view["price"]
    rates = price["travel"], price["labor_hourly"], price["half_hour"]
    assert rates == (6900, 8600, 4300)
    assert price["minimum_minutes"] == 60 and price["parts"] == "catalogue"
    with pytest.raises(ValueError):
        reserve(state, view)
    assert len(state["jobs"]) == 190
    approve_price(state)
    assert reserve(state, view)["price"] == price


@pytest.mark.parametrize(("day", "expected"), [("04", 15500), ("05", 19800)])
def test_mixed_tariffs_follow_the_selected_slot(day: str, expected: int) -> None:
    state = visit("411LY1704")
    state["now"] = datetime(2026, 12, 4, 12)
    view = describe(state, machine="EQ-272478", symptom=LEAK)
    assert (
        view["price"]["total"] == 15500 and view["price"]["on_call"]["total"] == 19800
    )
    approve_price(state)
    option = next(item for item in view["slots"] if item["date"].endswith(day))
    booking.handle(
        state, {"action": "book", "date": option["date"], "slot": option["slot"]}
    )
    assert state["jobs"][state["booked"]]["price"]["total"] == expected


def test_saturday_surcharge_only_applies_to_labor() -> None:
    state = visit("411LY1704")
    state["now"] = datetime(2026, 12, 5, 7, 30)
    view = describe(state, machine="EQ-272478", symptom=LEAK)
    assert view["price"]["surcharge"] and view["price"]["minimum_total"] == 6900 + 12900
    on_call = {
        row["matricule"]
        for row in read_csv("rh/planning_techniciens")
        if row["date"] == "2026-12-05"
        and row["statut"] == "travail"
        and row["astreinte"] == "oui"
    }
    cold = {
        row["matricule"]
        for row in read_csv("rh/salaries")
        if "frigoriste" in row["poste"]
    }
    assert view["slots"] and all(
        slot["tech"] in on_call & cold for slot in view["slots"]
    )


def test_changed_service_requires_accepting_the_new_price() -> None:
    state = visit("411LY1704")
    describe(state, machine="EQ-272478", symptom=LEAK)
    approve_price(state)
    check = describe(state, "etancheite", machine="EQ-272478")
    assert check["price"]["total"] == 13500 and not check["price_accepted"]
    with pytest.raises(ValueError):
        reserve(state, check)
    assert len(state["jobs"]) == 190


def test_expired_machine_link_requires_review() -> None:
    state = visit("411LY2090")
    view = describe(state, machine="EQ-279388", symptom=LEAK)
    assert view["price_required"] and "CT-LY-1398" in view["review_warning"]
    approve_price(state)
    job = reserve(state, view)
    assert job["needs_review"] and not job.get("contrat_id")
    assert "CT-LY-1398" in job["review_reason"]


def test_signed_quote_creates_only_one_appointment() -> None:
    state = visit("411LY2132")
    view = describe(state, "devis", machine="EQ-280161", quote_id="DLY-260388")
    assert view["price"]["total"] == 180762 and not view["price_required"]
    job = reserve(state, view)
    assert job["type"] == "devis"
    assert job["priorite"] == "P3" and job["quote_id"] == "DLY-260388"
    booking.handle(state, {"action": "reset"})
    booking.handle(state, {"action": "send_code", "contact": "devis@example.invalid"})
    booking.handle(state, {"action": "verify_code", "code": state["booking"]["code"]})
    booking.handle(state, {"action": "select_site", "site": "411LY2132"})
    repeated = describe(state, "devis", machine="EQ-280161", quote_id="DLY-260388")
    assert repeated["existing_job"]["id"] == job["planif_id"]
    assert reserve(state, view)["planif_id"] == job["planif_id"]
    assert len(state["jobs"]) == 191


def test_confirmation_rechecks_capacity_and_escalates_once() -> None:
    state = visit()
    view = describe(state, **ICE, goods_at_risk="oui")
    for row in read_csv("rh/salaries"):
        if row["site"] == "Vénissieux" and row["poste"].startswith("Technicien"):
            ref = f"TEST-{row['matricule']}"
            state["jobs"][ref] = {
                **state["jobs"]["PLAN-2026-0031"],
                "planif_id": ref,
                "technicien": row["matricule"],
                "date_prevue": "2026-12-01",
                "creneau_prevu": "09:30-11:30",
            }
    initial_count = len(state["jobs"])
    with pytest.raises(ValueError):
        reserve(state, view)
    updated = booking.context(state, {})
    assert updated["dispatch_requested"] and not updated["slots"]
    assert len(state["alerts"]) == 1 and len(state["jobs"]) == initial_count
    assert updated["request_ref"] in next(iter(state["alerts"].values()))
