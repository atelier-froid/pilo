from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from jinja2 import Environment, FileSystemLoader, select_autoescape

import booking
from evidence import parse_day, read_csv

State = dict[str, Any]


def fresh_state(now: datetime | None = None) -> State:
    jobs = {
        row["planif_id"]: dict(row)
        for row in read_csv("interventions/interventions_planifiees")
    }
    return {
        "now": now or datetime(2026, 12, 1, 7, 30),
        "jobs": jobs,
        "outbox": {},
        "drafts": {},
        "reports": {},
        "alerts": {},
        "booking_rights": {
            "premium@example.invalid": ["411LY1886"],
            "devis@example.invalid": ["411LY2132"],
            "morel@example.invalid": ["411LY1704"],
            "lycee@example.invalid": ["411LY2090"],
            "gerance@fournilmorandparis-20e.fr": ["CLI-10106"],
        },
    }


def dispatch_available(s: State, job: dict[str, str]) -> list[dict[str, Any]]:
    return [
        {
            "tech": "E092" if job["agence"] == "Vénissieux" else "E048",
            "minutes": 60,
            "reason": "Disponible",
        }
    ]


def extract_code(s: State) -> str:
    messages = [
        text for key, text in s["outbox"].items() if key.startswith("booking-code-")
    ]
    assert messages
    match = re.search(r"\b(\d{6})\b", messages[-1])
    assert match
    return match.group(1)


def approve_price(state: dict) -> None:
    booking.handle(state, {"action": "request_price_code"})
    booking.handle(
        state, {"action": "accept_price", "code": state["booking"]["price_code"]}
    )


def verify_site(s: State, contact: str, site: str | None = None) -> None:
    booking.handle(s, {"action": "send_code", "contact": contact})
    booking.handle(s, {"action": "verify_code", "code": extract_code(s)})
    if site is not None:
        booking.handle(s, {"action": "select_site", "site": site})


@pytest.fixture()
def available(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(booking, "candidates", dispatch_available)


def render(s: State, args: dict[str, str] | None = None) -> str:
    env = Environment(
        loader=FileSystemLoader("templates"),
        autoescape=select_autoescape(["html"]),
    )
    env.filters["money"] = booking.money
    template = env.get_template("booking.html")
    ctx = booking.context(s, args or {})
    return template.render(
        **ctx, s=s, guard=lambda: '<input type="hidden" name="csrf" value="test">'
    )


def test_money_formats_integer_cents() -> None:
    assert booking.money(6900) == "69,00 €"
    assert booking.money(180762) == "1807,62 €"
    assert booking.money(0) == "0,00 €"
    assert booking.money(-9205) == "-92,05 €"


def test_template_forms_have_guard_and_action() -> None:
    raw = Path("templates/booking.html").read_text()
    forms = re.findall(r"<form.*?</form>", raw, flags=re.DOTALL)
    assert forms
    for form in forms:
        assert "{{guard()}}" in form.replace(" ", "")
        assert 'name="action"' in form
        assert "<button" in form


def test_premium_p1_same_day_four_hours_slots(available: None) -> None:
    s = fresh_state()
    verify_site(s, "premium@example.invalid", "411LY1886")
    assert booking.context(s, {})["site"]["id"] == "411LY1886"

    booking.handle(
        s,
        {
            "action": "describe",
            "reason": "depannage",
            "machine": "EQ-275562",
            "symptom": "Ne fait plus de glaçons",
            "note": "Service du midi",
        },
    )
    ctx = booking.context(s, {})
    assert ctx["blocking"] is True
    assert ctx["show_goods_question"] is True
    assert ctx["slots"] == []
    html = render(s)
    assert (
        "Avez-vous de la marchandise dans la machine, ou êtes-vous en plein service ?"
        in html
    )

    booking.handle(s, {"action": "describe", "goods_at_risk": "oui"})
    ctx = booking.context(s, {})
    assert ctx["show_goods_question"] is False
    assert [(slot["date"], slot["slot"]) for slot in ctx["slots"]] == [
        ("2026-12-01", "08:00-10:00")
    ]
    assert ctx["price"]["kind"] == "contrat"
    assert ctx["price"]["formule"] == "Premium"

    slot = ctx["slots"][0]
    booking.handle(s, {"action": "book", "date": slot["date"], "slot": slot["slot"]})
    booked_id = s["booked"]
    job = s["jobs"][booked_id]
    assert job["priorite"] == "P1"
    assert job["date_prevue"] == "2026-12-01"
    assert job["creneau_prevu"] == "08:00-10:00"
    assert job["technicien"] == "" and job["capacity_tech"] == "E092"
    assert job["offer"]["circle"] == 1
    assert job["approved"] is True
    assert job["price"]["kind"] == "contrat"
    assert job["contrat_id"] == "CT-LY-1501"
    html = render(s)
    assert "Intervention confirmée" in html
    assert "P1" not in html and "P2" not in html and "P3" not in html


def test_p2_leak_has_no_goods_question_and_within_24h(available: None) -> None:
    s = fresh_state()
    verify_site(s, "premium@example.invalid", "411LY1886")
    booking.handle(
        s,
        {
            "action": "describe",
            "reason": "depannage",
            "machine": "EQ-275562",
            "symptom": "Fuite ou flaque au sol",
        },
    )
    ctx = booking.context(s, {})
    assert ctx["blocking"] is False
    assert ctx["show_goods_question"] is False
    assert "marchandise dans la machine" not in render(s)
    deadline = s["now"].replace(hour=7, minute=30) + timedelta(hours=24)
    assert ctx["slots"]
    for slot in ctx["slots"]:
        _, end = booking._slot_bounds(parse_day(slot["date"]), slot["slot"])
        assert end <= deadline
    first = ctx["slots"][0]
    booking.handle(s, {"action": "book", "date": first["date"], "slot": first["slot"]})
    assert s["jobs"][s["booked"]]["priorite"] == "P2"
    assert s["jobs"][s["booked"]]["approved"] is True


def test_out_of_contract_requires_acceptance_and_stores_price(available: None) -> None:
    s = fresh_state()
    verify_site(s, "morel@example.invalid", "411LY1704")
    booking.handle(
        s,
        {
            "action": "describe",
            "reason": "depannage",
            "machine": "EQ-272478",
            "symptom": "Fuite ou flaque au sol",
        },
    )
    ctx = booking.context(s, {})
    price = ctx["price"]
    assert price["kind"] == "hors_contrat"
    assert price["travel"] == 6900
    assert price["labor_hourly"] == 8600
    assert price["total"] == 15500
    assert price["surcharge"] is False
    assert ctx["price_required"] is True
    assert ctx["price_accepted"] is False
    html = render(s)
    assert "69,00 €" in html and "86,00 €" in html
    assert 'value="request_price_code"' in html

    slot = ctx["slots"][0]
    with pytest.raises(ValueError, match="accepter"):
        booking.handle(
            s, {"action": "book", "date": slot["date"], "slot": slot["slot"]}
        )
    assert "booked" not in s

    approve_price(s)
    assert booking.context(s, {})["price_accepted"] is True
    booking.handle(s, {"action": "book", "date": slot["date"], "slot": slot["slot"]})
    job = s["jobs"][s["booked"]]
    assert job["approved"] is True
    assert job["price"]["kind"] == "hors_contrat"
    assert job["price"]["travel"] == 6900
    assert job["price"]["labor_hourly"] == 8600
    assert job["price"]["surcharge"] is False
    assert job["price"]["total"] == 15500


def test_stale_contract_link_is_out_of_contract_and_flagged(available: None) -> None:
    s = fresh_state()
    verify_site(s, "lycee@example.invalid", "411LY2090")
    ctx = booking.context(s, {})
    machine = next(item for item in ctx["machines"] if item["id"] == "EQ-279388")
    assert machine["coverage"] == "Hors contrat"
    assert machine["needs_review"] is True
    assert "CT-LY-1398" in machine["warning"]
    assert "28/02/2025" in machine["warning"]
    booking.handle(
        s,
        {
            "action": "describe",
            "reason": "depannage",
            "machine": "EQ-279388",
            "symptom": "Ne fait plus de glaçons",
            "goods_at_risk": "non",
        },
    )
    ctx = booking.context(s, {})
    assert ctx["price"]["kind"] == "hors_contrat"
    assert ctx["price"]["travel"] == 6900
    assert any("CT-LY-1398" in warning for warning in ctx["review_warning"].split("|"))
    approve_price(s)
    slot = booking.context(s, {})["slots"][0]
    booking.handle(s, {"action": "book", "date": slot["date"], "slot": slot["slot"]})
    job = s["jobs"][s["booked"]]
    assert job["needs_review"] is True
    assert "CT-LY-1398" in job["review_reason"]
    assert s["alerts"]


def test_signed_quote_creates_one_visit_and_is_idempotent(available: None) -> None:
    s = fresh_state()
    verify_site(s, "devis@example.invalid", "411LY2132")
    ctx = booking.context(s, {})
    assert any(
        quote["id"] == "DLY-260388" and quote["amount_cents"] == 180762
        for quote in ctx["quotes"]
    )
    booking.handle(
        s, {"action": "describe", "reason": "devis", "quote_id": "DLY-260388"}
    )
    ctx = booking.context(s, {})
    assert ctx["price"]["kind"] == "devis"
    assert ctx["price"]["total"] == 180762
    assert "1807,62 €" in render(s)
    slot = ctx["slots"][0]
    before = len(s["jobs"])
    booking.handle(s, {"action": "book", "date": slot["date"], "slot": slot["slot"]})
    assert len(s["jobs"]) == before + 1
    job_id = s["booked"]
    job = s["jobs"][job_id]
    assert job["quote_id"] == "DLY-260388"
    assert job["approved"] is True
    assert job["price"]["total"] == 180762
    assert job["priorite"] == "P3"

    booking.handle(s, {"action": "book", "date": slot["date"], "slot": slot["slot"]})
    assert len(s["jobs"]) == before + 1
    assert s["booked"] == job_id


def test_no_technician_p1_alerts_dispatch_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(booking, "candidates", lambda s, job: [])
    s = fresh_state()
    verify_site(s, "premium@example.invalid", "411LY1886")
    booking.handle(
        s,
        {
            "action": "describe",
            "reason": "depannage",
            "machine": "EQ-275562",
            "symptom": "Ne fait plus de glaçons",
            "goods_at_risk": "oui",
        },
    )
    ctx = booking.context(s, {})
    assert ctx["slots"] == []
    assert ctx["no_slots"] is True
    assert ctx["dispatch_requested"] is True
    assert len(s["alerts"]) == 1
    booking.context(s, {})
    assert len(s["alerts"]) == 1
    html = render(s)
    assert "Aucun créneau ne respecte le délai" in html
    assert "dispatch" in html.lower()
    assert 'value="book"' not in html


def test_unknown_contact_collects_intake_and_alerts() -> None:
    s = fresh_state()
    booking.handle(s, {"action": "send_code", "contact": "nouveau@exemple.fr"})
    booking.handle(s, {"action": "verify_code", "code": extract_code(s)})
    ctx = booking.context(s, {})
    assert ctx["step"] == "unknown"
    assert ctx["sites"] == []
    booking.handle(
        s,
        {
            "action": "submit_unknown",
            "name": "Café Test",
            "site_address": "1 rue du Test, Lyon",
            "machine_type": "Vitrine réfrigérée",
            "machine_brand": "Inoxa",
            "description": "Ne refroidit plus",
        },
    )
    ctx = booking.context(s, {})
    assert ctx["unknown_ref"].startswith("DEM-")
    assert len(s["alerts"]) == 1
    assert "nouveau@exemple.fr" in s["booking_requests"][ctx["unknown_ref"]]["contact"]
    html = render(s)
    assert "Demande reçue" in html and ctx["unknown_ref"] in html
    assert "booked" not in s


def test_single_use_code_and_shared_email_site_scope(available: None) -> None:
    s = fresh_state()
    booking.handle(
        s, {"action": "send_code", "contact": "gerance@fournilmorandparis-20e.fr"}
    )
    code = extract_code(s)
    booking.handle(s, {"action": "verify_code", "code": code})
    ctx = booking.context(s, {})
    assert [site["id"] for site in ctx["sites"]] == ["CLI-10106"]
    with pytest.raises(ValueError, match="déjà"):
        booking.handle(s, {"action": "verify_code", "code": code})


def test_free_text_machine_flags_review(available: None) -> None:
    s = fresh_state()
    verify_site(s, "morel@example.invalid", "411LY1704")
    booking.handle(
        s,
        {
            "action": "describe",
            "reason": "depannage",
            "machine": "autre",
            "machine_type": "Vitrine réfrigérée",
            "machine_brand": "Inoxa",
            "symptom": "Fuite ou flaque au sol",
        },
    )
    approve_price(s)
    slot = booking.context(s, {})["slots"][0]
    booking.handle(s, {"action": "book", "date": slot["date"], "slot": slot["slot"]})
    job = s["jobs"][s["booked"]]
    assert job["equipement_id"] == ""
    assert job["needs_review"] is True
    assert job["machine_label"] == "Vitrine réfrigérée Inoxa"
    assert s["alerts"]


def test_weekend_out_of_contract_applies_surcharge(available: None) -> None:
    s = fresh_state(datetime(2026, 12, 5, 9, 0))
    verify_site(s, "morel@example.invalid", "411LY1704")
    booking.handle(
        s,
        {
            "action": "describe",
            "reason": "depannage",
            "machine": "EQ-272478",
            "symptom": "Fuite ou flaque au sol",
        },
    )
    ctx = booking.context(s, {})
    assert ctx["price"]["surcharge"] is True
    assert ctx["price"]["labor_effective_hourly"] == 12900
    assert ctx["price"]["total"] == 19800
    assert all(
        slot["date"] == "2026-12-05" and slot["surcharge"] for slot in ctx["slots"]
    )
    assert "+50 %" in render(s)
    approve_price(s)
    slot = booking.context(s, {})["slots"][0]
    booking.handle(s, {"action": "book", "date": slot["date"], "slot": slot["slot"]})
    job = s["jobs"][s["booked"]]
    assert job["price"]["surcharge"] is True
    assert job["price"]["labor_effective_hourly"] == 12900
