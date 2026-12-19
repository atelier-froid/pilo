"""Technician evidence checks and a single Finance record per installed part."""

from datetime import datetime, timedelta

import pytest
from flask import render_template

import field
import warranty
from app import app


def _case(part: str) -> tuple[dict, dict, dict, dict]:
    state = {"now": datetime(2026, 12, 1, 15), "drafts": {"demo": {"total": 12345}}}
    job = {
        "planif_id": "DEMO",
        "client_ref": "CLI-TEST",
        "equipement_id": "EQ-TEST",
        "date_prevue": "2026-12-01",
    }
    equipment = {
        "equipement_id": "EQ-TEST",
        "client_ref": "CLI-TEST",
        "marque": field._catalog()[part]["marque"],
        "date_mise_en_service": "01/01/2026",
        "numero_serie": "SN321",
    }
    report = {"outcome": "repare", "parts": {part: 1}}
    return state, job, report, equipment


@pytest.mark.parametrize("part", ["COMP-VUL-100", "RESIS-KAL-100"])
def test_corrected_report_supersedes_only_its_own_claim(part):
    s, job, report, machine = _case(part)
    report.update(
        retained="yes", tech_signature="T", customer_signature="C", status="signed"
    )
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    assert len(warranty.claims(s)) == 1
    warranty.withdraw(s, "AUTRE")
    assert len(warranty.claims(s)) == 1
    warranty.withdraw(s, job["planif_id"])
    warranty.withdraw(s, job["planif_id"])
    assert not warranty.claims(s) and not s.get("alerts") and not s.get("outbox")
    assert len(s["claim_history"]) == 1
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    assert len(warranty.claims(s)) == 1


def test_glaceo_requires_photo_and_sends_once_after_both_signatures() -> None:
    s, job, report, equipment = _case("COMP-GLA-100")
    with app.test_request_context():
        html = render_template(
            "warranty.html", equipment=equipment, report=report, job_id="DEMO"
        )
        assert 'name="nameplate"' in html
    with pytest.raises(ValueError, match="photo"):
        warranty.check(s, job, report, equipment, field._catalog())
    report["nameplate"] = "plaque-DEMO"
    warranty.check(s, job, report, equipment, field._catalog())
    assert not warranty.claims(s) and not s.get("outbox")
    report.update(
        tech_signature="Technicien", customer_signature="Client", status="signed"
    )
    for _ in range(2):
        warranty.check(s, job, report, equipment, field._catalog(), file=True)
    assert len(s["outbox"]) == 1
    assert "Photo de plaque jointe" in s["outbox"]["claim:DEMO:COMP-GLA-100"]
    (claim,) = warranty.claims(s)
    assert claim["stage"] == "pending" and claim["cents"] == 56_730
    assert claim["nameplate"] == "plaque-DEMO" and claim["credit"] == 0
    assert s["drafts"]["demo"]["total"] == 12_345


@pytest.mark.parametrize("part", ["COMP-FRI-100", "COMP-THE-100"])
def test_prefilled_serial_or_photo_for_missing_serial(part: str) -> None:
    s, job, report, machine = _case(part)
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    assert "SN321" in s["outbox"][f"claim:DEMO:{part}"]
    s, job, report, machine = _case(part)
    machine["numero_serie"] = ""
    with pytest.raises(ValueError, match="photo"):
        warranty.check(s, job, report, machine, field._catalog())
    report["nameplate"] = "plaque-DEMO"
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    assert warranty.claims(s)[0]["stage"] == "ticket" and not s.get("outbox")


def test_portal_and_return_tickets_have_countdown_and_expire() -> None:
    for ref in ("COMP-POL-100", "COMP-INO-100", "COMP-VUL-100"):
        s, job, report, machine = _case(ref)
        if ref == "COMP-VUL-100":
            with pytest.raises(ValueError, match="conservé"):
                warranty.check(s, job, report, machine, field._catalog())
            report["retained"] = "yes"
        warranty.check(s, job, report, machine, field._catalog(), file=True)
        assert not s.get("outbox")
        assert f"claim:DEMO:{ref}" in s["alerts"]
        if ref == "COMP-VUL-100":
            assert f"return:DEMO:{ref}" in s["alerts"]
        s["now"] += timedelta(days=60)
        (row,) = warranty.claims(s)
        assert row["owner"] == "Finance" and row["stage"] == "ticket"
        assert row["left"] == 0
        s["now"] += timedelta(days=1)
        assert warranty.claims(s)[0]["stage"] == "closed"


def test_unknown_date_needs_plate_and_does_not_send() -> None:
    s, job, report, machine = _case("RESIS-KAL-100")
    machine["date_mise_en_service"] = ""
    with pytest.raises(ValueError, match="photo"):
        warranty.check(s, job, report, machine, field._catalog())
    report["nameplate"] = "plaque-DEMO"
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    assert "mise en service" in warranty.claims(s)[0]["note"]
    assert not s.get("outbox")


def test_kalda_uses_actual_visit_date_and_skips_first_anniversary() -> None:
    s, job, report, machine = _case("RESIS-KAL-100")
    machine["date_mise_en_service"] = "2025-12-01"
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    assert not warranty.claims(s)
    job["arrived"] = datetime(2026, 11, 30, 11)
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    assert "93,24 €" in s["outbox"]["claim:DEMO:RESIS-KAL-100"]
    assert warranty.claims(s)[0]["left"] == 59


def test_exclude_prior_claim_nonrepair_consumable_and_other_brand() -> None:
    s, job, report, machine = _case("REGUL-KAL-100")
    job["planif_id"] = "INT-IDF-2024-00613"
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    job["planif_id"] = "DEMO"
    report["outcome"] = "piece_manquante"
    warranty.check(s, job, report, machine, field._catalog(), file=True)
    report.update(outcome="repare", parts={"COMP-POL-100": 1, "JOINT-TEST": 1})
    catalog = {
        **field._catalog(),
        "JOINT-TEST": {"famille": "JOINT", "marque": "Kalda"},
    }
    warranty.check(s, job, report, machine, catalog, file=True)
    assert not warranty.claims(s)
