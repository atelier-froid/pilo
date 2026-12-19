"""Customer invoice amounts use the signed breakdown without review notes."""

from copy import deepcopy

import pytest

import finance


def test_customer_price_preserves_signed_items_and_only_exposes_public_fields() -> None:
    draft = {
        "original_price": {"lines": {"Pièce": 27122, "Main-d’œuvre": 8600}, "total": 35722},
        "lines": {"Montant corrigé": 34998},
        "total": 34998,
        "price_details": {"Pièce": "2 × 135,61 €", "Main-d’œuvre": "2 × 43,00 € par demi-heure"},
        "included": ["Déplacement inclus"],
        "correction_reason": "Remise interne",
        "reason": "À vérifier en agence",
    }
    saved = deepcopy(draft)
    assert finance.customer_price(draft) == {
        "price_lines": [
            {"label": "Pièce", "cents": 27122, "text": "271,22 €", "detail": "2 × 135,61 €"},
            {"label": "Main-d’œuvre", "cents": 8600, "text": "86,00 €", "detail": "2 × 43,00 € par demi-heure"},
            {"label": "Déplacement inclus", "cents": 0, "text": "0,00 €", "detail": ""},
            {"label": "Ajustement", "cents": -724, "text": "-7,24 €", "detail": ""},
        ],
        "total": 34998,
        "vat_cents": 7000,
        "ttc_cents": 41998,
        "total_text": "349,98 €",
        "vat_text": "70,00 €",
        "ttc_text": "419,98 €",
    }
    assert draft == saved


@pytest.mark.parametrize("label", ["Montant corrigé — Motif privé", "Montant corrigé", "Ajustement manuel"])
def test_legacy_adjustment_hides_both_label_and_detail(label: str) -> None:
    draft = {"lines": {label: 4500}, "total": 4500, "price_details": {label: "Motif privé"}}
    assert finance.customer_price(draft)["price_lines"] == [
        {"label": "Ajustement", "cents": 4500, "text": "45,00 €", "detail": ""},
    ]


def test_incomplete_breakdown_keeps_invoice_total_and_rounds_vat_once() -> None:
    draft = {"lines": {"Déplacement": 6902, "Pièce": None}, "total": 10904}
    assert finance.customer_price(draft) == {
        "price_lines": [
            {"label": "Déplacement", "cents": 6902, "text": "69,02 €", "detail": ""},
            {"label": "Montant non détaillé", "cents": 4002, "text": "40,02 €", "detail": ""},
        ],
        "total": 10904,
        "vat_cents": 2181,
        "ttc_cents": 13085,
        "total_text": "109,04 €",
        "vat_text": "21,81 €",
        "ttc_text": "130,85 €",
    }
