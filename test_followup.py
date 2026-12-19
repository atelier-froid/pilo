"""Replay office decisions against the pinned quote, invoice and claim records."""

from datetime import timedelta

import pytest
from flask import render_template

from app import app, fresh
from followup import context, handle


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
    handle(s, {"job": key, "action": "prepare"})
    s["now"] += timedelta(days=1)
    assert "Approuver le dépôt" not in _show(s, key)
    with pytest.raises(ValueError, match="délai"):
        handle(s, {"job": key, "action": "file", "proof": "on"})
    s = fresh()
    handle(s, {"job": key, "action": "prepare"})
    for _ in range(2):
        handle(s, {"job": key, "action": "pending"})
        assert "0 € d’avoir réalisé" in _show(s, key)
        assert context(s, {})["metrics"]["claims"][0] == 17
    assert "draft" not in s["followup"][key]
    assert len(s["followup"][key]["history"]) == 2
    assert not s["outbox"]
