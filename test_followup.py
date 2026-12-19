"""Replay office decisions against the pinned quote, invoice and claim records."""

from datetime import timedelta

import pytest
from flask import render_template

from app import app, fresh
from followup import _records, claims, context, handle


def _show(s: dict, key: str) -> str:
    with app.test_request_context():
        return render_template(
            "base.html",
            page="followup",
            pages={"followup": "Suivi financier"},
            s=s,
            **context(s, {"job": key}),
        )


def test_quote_reply_cancels_draft_without_contacting_customer() -> None:
    s = fresh()
    assert "Préparer le devis" in _show(s, "DV26-01439")
    assert "Réponse à vérifier" in _show(s, "DV26-01278")
    key = "DV26-01695"
    for _ in range(2):
        screen = _show(s, key)
        assert "M036742 · M036743" in screen
        assert "il y a 3 jours" in screen
        assert context(s, {})["metrics"]["quotes"][0] == 125
    form = {"job": key, "action": "prepare", "current": "on"}
    with pytest.raises(ValueError, match="remise"):
        handle(s, form)
    handle(s, {**form, "delivery": "on", "thread": "on"})
    assert "Bonjour" in _show(s, key)
    handle(s, {"job": key, "action": "reply"})
    assert "Bonjour" not in _show(s, key)
    assert not s["outbox"]
    assert context(s, {})["metrics"]["quotes"][0] == 124
    assert context(fresh(), {})["metrics"]["quotes"][0] == 125


def test_invoice_proof_and_billing_cutoff() -> None:
    s = fresh()
    matched, missing = "LY26-5211", "LY26-5231"
    assert "LY-F2026-04025" in _show(s, matched)
    with pytest.raises(ValueError, match="Rapprochez"):
        handle(s, {"job": matched, "action": "verify"})
    with pytest.raises(ValueError, match="preuve"):
        handle(s, {"job": missing, "action": "verify"})
    assert not s["drafts"]
    handle(
        s,
        {
            "job": matched,
            "action": "link",
            "invoice": "LY-F2026-04025",
            "verified": "on",
        },
    )
    assert context(s, {})["metrics"]["billing"][0] == 8
    form = {
        "job": missing,
        "action": "verify",
        "proof": "Bon papier",
        "reason": "Oubli de saisie",
        "operator": "Léa",
        "signed": "on",
    }
    handle(s, form)
    assert s["drafts"][missing]["status"] == "review"
    assert s["drafts"][missing]["total"] == 15_500
    late = fresh()
    late["now"] += timedelta(days=9)
    with pytest.raises(ValueError, match="délai"):
        handle(late, form)


def test_claim_day_sixty_and_duplicate_import() -> None:
    s = fresh()
    key = "INT-IDF-2026-19110"
    screen = _show(s, key)
    for label in ("RESIS-KAL-100", "Aujourd’hui", "28,24 €", "65,00 €", "93,24 €"):
        assert label in screen
    s["now"] += timedelta(days=1)
    assert "Rejouer la clôture" not in _show(s, key)
    with pytest.raises(ValueError, match="délai"):
        handle(s, {"job": key, "action": "prepare"})
    s = fresh()
    for _ in range(2):
        handle(s, {"job": key, "action": "pending"})
        assert "0 € d’avoir réalisé" in _show(s, key)
        assert context(s, {})["metrics"]["claims"][0] == 17
    assert "draft" not in s["followup"][key]
    assert len(s["followup"][key]["history"]) == 1
    assert not s["outbox"]


def test_closeout_routes_complete_email_claims_and_finance_tickets_once() -> None:
    s = fresh()
    initial = claims(s)
    assert len(initial) == 18
    assert all(row["owner"] == "Finance" for row in initial)
    for row in initial:
        handle(s, {"job": row["key"], "action": "prepare"})
    assert len(s["outbox"]) == 5
    assert sum(row["stage"] == "ticket" for row in claims(s)) == 13
    assert sum(row["credit"] for row in claims(s)) == 0
    assert not s["drafts"]
    kalda = "INT-IDF-2026-19110"
    handle(s, {"job": kalda, "action": "prepare"})
    assert len(s["outbox"]) == 5
    assert "93,24 €" in s["outbox"][f"claim:{kalda}:RESIS-KAL-100"]
    assert "Série FR26045027" in s["outbox"]["claim:INT-IDF-2026-19277:POMPE-FRI-142"]
    polarys = "INT-IDF-2026-18971"
    screen = _show(s, polarys)
    assert "Ticket Finance" in screen and "Aujourd’hui" in screen
    with pytest.raises(ValueError, match="portail"):
        handle(s, {"job": polarys, "action": "file"})
    handle(s, {"job": polarys, "action": "file", "portal": "on"})
    assert len(s["outbox"]) == 5


@pytest.mark.parametrize(
    ("job", "evidence"), [("LY26-5928", "photo"), ("INT-IDF-2026-19245", "returned")]
)
def test_ticket_waits_for_required_evidence(job: str, evidence: str) -> None:
    s = fresh()
    handle(s, {"job": job, "action": "prepare"})
    assert not s["outbox"]
    with pytest.raises(ValueError):
        handle(s, {"job": job, "action": "file", "proof": "on"})
    for _ in range(2):
        handle(s, {"job": job, "action": "file", evidence: "on"})
    assert len(s["outbox"]) == 1
    assert not s["alerts"]


@pytest.mark.parametrize("action", ["pending", "dismiss"])
def test_abandoning_vulcane_draft_clears_its_return_alert(action: str) -> None:
    s = fresh()
    job = "INT-IDF-2026-19245"
    s["alerts"]["other"] = "Autre dossier"
    handle(s, {"job": job, "action": "prepare"})
    assert f"return:{job}:ELECV-VUL-156" in s["alerts"]
    handle(s, {"job": job, "action": action, "reason": "Déjà traité"})
    assert "draft" not in s["followup"][job]
    assert s["alerts"] == {"other": "Autre dossier"}


@pytest.mark.parametrize("job", ["INT-IDF-2026-19277", "INT-IDF-2026-19290"])
def test_filing_serial_stays_on_guest_claim(
    job: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    s = fresh()
    task = _records()[job]
    monkeypatch.setitem(task, "machine", {**task["machine"], "numero_serie": ""})
    handle(s, {"job": job, "action": "prepare"})
    handle(s, {"job": job, "action": "file", "serial": "  SN1234  "})
    assert s["followup"][job]["serial"] == "SN1234"
    s["outbox"].clear()
    assert "Série SN1234" in _show(s, job)
    assert "Série à vérifier" in _show(fresh(), job)


def test_only_verified_supplier_credit_counts_even_after_deadline() -> None:
    s = fresh()
    job = "INT-IDF-2026-19110"
    form = {"job": job, "action": "credit", "credit_ref": "AV-TEST", "amount": "90,31"}
    handle(s, {"job": job, "action": "prepare"})
    s["now"] += timedelta(days=2)
    assert "Rapprocher l’avoir" in _show(s, job)
    with pytest.raises(ValueError):
        handle(s, form)
    with pytest.raises(ValueError):
        handle(s, {**form, "amount": "95", "verified": "on"})
    assert sum(r["credit"] for r in claims(s)) == 0
    handle(s, {**form, "verified": "on"})
    assert sum(r["credit"] for r in claims(s)) == 9031
    assert "AV-TEST" in _show(s, job)
    assert sum(r["credit"] for r in claims(fresh())) == 0
