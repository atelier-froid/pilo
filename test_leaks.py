"""Replay contract inspections from dispatch approval through the signed register."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from flask import render_template

import leaks
from app import app, fresh, update


def test_linked_contracts_are_checked_before_including_the_inspection() -> None:
    s = fresh()
    ctx = leaks.context(s, {"group": "review"})
    assert ctx["counts"]["linked"] == {"total": 537, "paris": 449, "lyon": 88}
    assert ctx["counts"]["due"] == {"total": 302, "paris": 258, "lyon": 44}
    assert ctx["counts"]["review"]["total"] == 235
    assert ctx["counts"]["missing"] == {"total": 2794, "paris": 940, "lyon": 1854}
    assert not ctx["slots"]
    with pytest.raises(ValueError, match="contrat"):
        leaks.handle(
            s,
            {"equipment": ctx["focus"]["id"], "action": "schedule", "confirmed": "yes"},
        )
    assert len(s["jobs"]) == 190


@pytest.mark.parametrize(
    ("key", "plan", "value", "months", "due"),
    [
        ("EQ-100009", "CT-IDF-1491", "85,8", 6, date(2026, 3, 5)),
        ("EQ-106807", "CT-LY-0096", "37,6", 12, date(2026, 7, 10)),
    ],
)
def test_inspection_is_proposed_then_booked_once_without_billing(
    key: str, plan: str, value: str, months: int, due: date
) -> None:
    s = fresh()
    ctx = leaks.context(s, {"equipment": key})
    row = ctx["focus"]
    assert row["display"] == value and row["months"] == months and row["due"] == due
    assert row["contract"]["contrat_id"] == plan
    assert len(s["jobs"]) == 190
    slot = ctx["slots"][0]
    form = {
        "action": "schedule",
        "equipment": key,
        "choice": f"{slot['date']}|{slot['slot']}",
    }
    with pytest.raises(ValueError, match="Confirmez"):
        leaks.handle(s, form)
    form["confirmed"] = "yes"
    for _ in range(2):
        leaks.handle(s, form)
    assert len(s["jobs"]) == 191
    jid = leaks.scan(s)[key]["job"]
    job = s["jobs"][jid]
    assert (job["priorite"], job["type"], job["contrat_id"]) == (
        "P3",
        leaks.CHECK,
        plan,
    )
    tech = job["capacity_tech"]
    for action in ("accept", "depart", "arrive"):
        update(
            s,
            "dispatch",
            {"job": jid, "action": action, "location": "manual", "tech": tech},
        )
    update(s, "field", {"job": jid, "action": "start_labor"})
    s["now"] += timedelta(minutes=47)
    update(s, "field", {"job": jid, "action": "end_labor"})
    update(
        s,
        "field",
        {
            "job": jid,
            "action": "save_offline",
            "note": "Mesure à confirmer",
            "leak_result": "",
            "charge_kg": "12,50",
            "tech_signature": tech,
        },
    )
    draft = s["reports"][jid]
    assert draft["incomplete_reading"] and not draft["tech_signature"]
    assert draft["refrigerant"]["kg"] == "12.50"
    assert draft["note"] == "Mesure à confirmer" and not s.get("refrigerants")
    with pytest.raises(ValueError, match="Complétez"):
        update(s, "field", {"job": jid, "action": "sync_offline"})
    assert not s.get("refrigerants") and not s["drafts"]
    offline = key == "EQ-100009"
    update(
        s,
        "field",
        {
            "job": jid,
            "action": "save_offline" if offline else "sign_technician",
            "tech_signature": tech,
            "leak_result": "clear",
        },
    )
    assert not s["reports"][jid].get("incomplete_reading")
    if offline:
        update(s, "field", {"job": jid, "action": "sync_offline"})
    assert s["reports"][jid]["status"] == "awaiting_signatures"
    assert not s.get("refrigerants")
    update(
        s,
        "field",
        {"job": jid, "action": "sign_customer", "customer_signature": "Client"},
    )
    report = s["reports"][jid]
    leaks.record(s, job, report, {})
    assert list(s["refrigerants"]) == [jid]
    assert s["refrigerants"][jid]["equipment"] == key
    assert report["versions"][-1]["refrigerant"]["result"] == "Aucune fuite détectée"
    assert key not in leaks.scan(s)
    assert not s["drafts"]


def test_unknown_charge_measured_at_next_visit_is_not_a_completed_check() -> None:
    s = fresh()
    machine = leaks.context(s, {"group": "missing"})["focus"]["machine"]
    job = {
        **machine,
        "planif_id": "DEMO",
        "type": "depannage",
        "technicien": "E050",
        "date_prevue": "2026-12-01",
    }
    with app.test_request_context():
        html = render_template("refrigerant.html", equipment=machine, job=job)
        assert 'name="fluid"' in html and 'name="charge_kg"' in html
    report = {
        "outcome": "repare",
        "status": "awaiting_signatures",
        "tech_signature": "Technicien",
    }
    form = {"action": "sign_technician", "charge_kg": "-1", "fluid": "R404A"}
    with pytest.raises(ValueError):
        leaks.record(s, job, report, form)
    leaks.record(s, job, report, {**form, "charge_kg": "12,25"})
    report.update(status="signed", customer_signature="Client")
    leaks.record(s, job, report, {})
    assert s["refrigerants"]["DEMO"]["kg"] == "12.25"
    assert not s["refrigerants"]["DEMO"]["result"]
    assert leaks.context(s, {})["counts"]["missing"]["total"] == 2793
    assert leaks.context(fresh(), {})["counts"]["missing"]["total"] == 2794


def test_thresholds_calendar_period_and_approaching_checks() -> None:
    assert [leaks.period(Decimal(v)) for v in ("4.999", "5", "49.99", "50")] == [
        0,
        12,
        12,
        6,
    ]
    assert leaks._due(date(2024, 2, 29), 12) == date(2025, 2, 28)
    s = fresh()
    ctx = leaks.context(s, {"group": "soon"})
    assert ctx["slots"]
    assert all(
        s["now"].date() <= date.fromisoformat(slot["date"]) <= ctx["focus"]["due"]
        for slot in ctx["slots"]
    )
    row = next(
        r for r in leaks.scan(s).values() if r["group"] == "due" and not r["last"]
    )
    with pytest.raises(ValueError, match="Confirmez"):
        leaks.handle(s, {"action": "schedule", "equipment": row["id"]})
