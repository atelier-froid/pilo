"""Verify the document view, challenge and PDF using an isolated replay."""

from base64 import b64decode
from datetime import datetime, timedelta

import pytest
from flask import render_template

import documents
from app import app


@pytest.fixture()
def replay():
    now = datetime(2026, 12, 4, 17)
    link = {
        "job": "J1",
        "scope": "documents",
        "token": "private-link",
        "expires": now + timedelta(days=7),
    }
    job = {"phase": "signed", "client_ref": "C1", "client_nom": "Maison Morel"}
    invoice = {
        "client": "C1",
        "date": now.date(),
        "status": "issued",
        "number": "F1",
        "lines": {"Déplacement": 6900, "Pièce": 4003},
        "total": 10903,
        "reason": "Note interne",
    }
    state = {
        "jobs": {"J1": job},
        "drafts": {"J1": invoice},
        "reports": {"J1": {"summary": "Pièce remplacée."}},
        "links": {"J1:documents": link},
        "inbox": {},
        "version": 1,
        "audit": [],
        "now": now,
    }
    with app.test_request_context():
        yield state, link


def request_code(s, link, kind):
    documents.handle(s, link, {"action": "code", "document": kind})
    code = s["inbox"]["J1:documents"].split()[-1]
    return {"action": "download", "document": kind, "code": code}


def test_invoice_link_follows_the_signed_report_draft(replay):
    state, link = replay
    state["reports"]["J1"]["draft_id"] = "BRO-J1"
    state["drafts"]["BRO-J1"] = state["drafts"].pop("J1")
    form = request_code(state, link, "invoice")
    response = documents.handle(state, link, form)
    assert response and response.mimetype == "application/pdf"


@pytest.mark.parametrize("kind", ["report", "invoice"])
def test_download(replay, kind):
    s, link = replay
    form = request_code(s, link, kind)
    page = render_template("documents.html", link=link, **documents.context(s, link))
    action = "Voir ma facture" if kind == "invoice" else "Télécharger le PDF"
    assert action in page and form["code"] not in page
    assert "130,84 €" not in page and "base64," not in page
    response = documents.handle(s, link, form)
    assert response and response.mimetype == "application/pdf"
    assert "attachment" in response.headers["Content-Disposition"]
    assert b"".join(response.iter_encoded()).startswith(b"%PDF-")
    assert not s["inbox"]
    assert form["code"] not in str(s["audit"]) and link["token"] not in str(s["audit"])
    with pytest.raises(ValueError):
        documents.handle(s, link, form)


def test_verified_customer_sees_the_same_amounts_and_pdf(replay):
    s, link = replay
    draft = s["drafts"]["J1"]
    draft.update(
        original_price={"total": 11000, "lines": {"Pièce": 11000}},
        price_details={"Pièce": "2 × 55,00 €"},
        correction_reason="Remise interne",
    )
    form = request_code(s, link, "invoice") | {"action": "view_invoice"}
    response = documents.handle(s, link, form)
    assert response and response.mimetype == "text/html"
    page = response.get_data(as_text=True)
    rows = "\n".join(documents._documents(s, link)["invoice"])
    for item in ("2 × 55,00 €", "Ajustement", "-0,97 €", "109,03 €", "21,81 €", "130,84 €"):
        assert item in page and item in rows
    assert "interne" not in page + rows
    assert "C1" not in rows and "J1" not in rows
    assert 'download="facture-F1.pdf"' in page
    assert b64decode(page.split("base64,")[1].split('"')[0]).startswith(b"%PDF-")
    assert not s["inbox"]
    with pytest.raises(ValueError):
        documents.handle(s, link, form)


def test_english_invoice_preview_keeps_french_pdf_amounts(replay):
    s, link = replay
    with app.test_request_context(headers={"Accept-Language": "en-GB"}):
        form = request_code(s, link, "invoice") | {"action": "view_invoice"}
        page = render_template("documents.html", link=link, **documents.context(s, link))
        assert "View my invoice" in page and "€130.84" not in page
        response = documents.handle(s, link, form)
        assert response
        preview = response.get_data(as_text=True)
        for text in ('lang="en"', "Invoice F1", "Download PDF", "VAT (20%)", "€130.84"):
            assert text in preview
        assert "130,84 €" in "\n".join(documents._documents(s, link)["invoice"])


def test_invoice_preview_needs_a_current_invoice_code(replay):
    s, link = replay
    for kind in ("report", "invoice"):
        form = request_code(s, link, kind) | {"action": "view_invoice"}
        with pytest.raises(ValueError):
            documents.handle(s, link, form if kind == "report" else form | {"code": ""})
    form = request_code(s, link, "invoice") | {"action": "view_invoice"}
    s["drafts"]["J1"]["price_details"] = {"Pièce": "1 × 40,03 €"}
    with pytest.raises(ValueError):
        documents.handle(s, link, form)


def test_scope_and_invoice(replay):
    s, link = replay
    rows = documents._documents(s, link)["invoice"]
    assert rows[-1] == "Total TTC · 130,84 €" and "Note interne" not in str(rows)
    for field, value in [("status", "review"), ("client", "C2"), ("number", "")]:
        previous = s["drafts"]["J1"][field]
        s["drafts"]["J1"][field] = value
        assert "invoice" not in documents.context(s, link)["documents"]
        with pytest.raises(ValueError):
            request_code(s, link, "invoice")
        s["drafts"]["J1"][field] = previous
    link["scope"] = "tracking"
    assert not documents.context(s, link)["documents"]
    with pytest.raises(ValueError):
        request_code(s, link, "report")


def test_new_action_version_or_expiration(replay):
    s, link = replay
    form = request_code(s, link, "report")
    with pytest.raises(ValueError):
        documents.handle(s, link, form | {"document": "invoice"})
    form = request_code(s, link, "report")
    s["reports"]["J1"]["summary"] = "Correction"
    with pytest.raises(ValueError):
        documents.handle(s, link, form)
    form = request_code(s, link, "invoice")
    s["now"] += timedelta(minutes=10)
    with pytest.raises(ValueError):
        documents.handle(s, link, form)
    form = request_code(s, link, "invoice")
    new = s["links"]["J1:documents"] = {
        "job": "J1",
        "scope": "documents",
        "expires": link["expires"],
        "token": "new",
    }
    for target in (link, new):
        with pytest.raises(ValueError):
            documents.handle(s, target, form)


def test_link_and_recipient_rechecked_on_download(replay):
    s, link = replay
    form = request_code(s, link, "report")
    link["client"] = "C2"
    with pytest.raises(ValueError):
        documents.handle(s, link, form)
    link["client"] = "C1"
    s["jobs"]["J1"]["phase"] = "arrived"
    assert not documents.context(s, link)["documents"]
    s["jobs"]["J1"]["phase"] = "signed"
    s["now"] = link["expires"]
    assert not documents.context(s, link)["documents"]
    with pytest.raises(ValueError):
        documents.handle(s, link, form)
