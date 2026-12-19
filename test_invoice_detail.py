"""Staff price review and customer invoice amounts for one signed visit."""

from copy import deepcopy
from datetime import datetime, timedelta

import pytest

import documents
import finance

JOB = "PLAN-2026-0031"
DRAFT = f"BRO-{JOB}"


@pytest.fixture
def replay() -> dict:
    now = datetime(2026, 12, 4, 17)
    return {
        "now": now,
        "jobs": {JOB: {"phase": "signed", "client_ref": "411LY1704", "client_nom": "Client"}},
        "reports": {JOB: {
            "draft_id": DRAFT, "status": "signed",
            "tech_signature": "Technicien", "customer_signature": "Client",
        }},
        "drafts": {DRAFT: {
            "id": DRAFT, "status": "ready", "client": "411LY1704", "branch": "Vénissieux",
            "date": now.date(), "total": 35722,
            "lines": {"Pièce": 27122, "Main-d’œuvre": 8600, "Contrôle": 0},
            "price_details": {"Pièce": "135,61 € HT × 2", "Main-d’œuvre": "43,00 € HT × 2"},
            "included": ["Déplacement inclus"],
        }},
        "links": {f"{JOB}:documents": {
            "job": JOB, "scope": "documents", "expires": now + timedelta(days=1),
        }},
    }


def test_issued_price_uses_saved_details_and_zero_lines_without_changing_the_draft(replay: dict) -> None:
    finance.handle(replay, {"action": "approve_draft", "id": DRAFT})
    draft = replay["drafts"][DRAFT]
    saved = deepcopy(draft)
    view = finance.context(replay, {"focus": DRAFT})["focus_draft"]
    assert view["price_lines"] == [
        {"label": "Pièce", "cents": 27122, "text": "271,22 €", "detail": "135,61 € HT × 2"},
        {"label": "Main-d’œuvre", "cents": 8600, "text": "86,00 €", "detail": "43,00 € HT × 2"},
        {"label": "Contrôle", "cents": 0, "text": "0,00 €", "detail": ""},
        {"label": "Déplacement inclus", "cents": 0, "text": "0,00 €", "detail": ""},
    ]
    assert (view["vat_cents"], view["vat_text"], view["ttc_text"]) == (7144, "71,44 €", "428,66 €")
    assert draft == saved and not replay["outbox"]


def test_vat_rounds_once_on_the_total_and_incomplete_details_do_not_add_charges(replay: dict) -> None:
    draft = replay["drafts"][DRAFT]
    draft.update(lines={"A": 6902, "B": 4002}, total=10904,
                 included=["A", "", None], price_details={"B": {}, "C": "Absent"})
    view = finance.context(replay, {"focus": DRAFT})["focus_draft"]
    assert [(row["label"], row["detail"]) for row in view["price_lines"]] == [("A", ""), ("B", "")]
    assert (view["vat_cents"], view["ttc_cents"]) == (2181, 13085)


def test_repeated_corrections_keep_one_net_adjustment_and_private_reason(replay: dict) -> None:
    correct = {"action": "correct_draft", "id": DRAFT}
    finance.handle(replay, correct | {"montant_ht": "360", "reason": "Premier calcul"})
    finance.handle(replay, correct | {"montant_ht": "349,98", "reason": "Remise interne"})
    finance.handle(replay, {"action": "approve_draft", "id": DRAFT})
    view = finance.context(replay, {"focus": DRAFT})["focus_draft"]
    rows = view["price_lines"]
    assert [row["cents"] for row in rows] == [27122, 8600, 0, 0, -724]
    assert rows[0]["detail"] == "135,61 € HT × 2"
    assert rows[-1] == {
        "label": "Ajustement manuel", "cents": -724, "text": "-7,24 €", "detail": "Remise interne",
    }
    assert sum(row["cents"] for row in rows) == view["total"] == 34998
    assert view["lines"] == {"Montant corrigé": 34998}
    finance.handle(replay, {"action": "send_invoice", "id": DRAFT})
    invoice = documents._documents(replay, replay["links"][f"{JOB}:documents"])["invoice"]
    assert invoice[-1] == "Total TTC · 419,98 €"
    assert "419,98 € TTC" in replay["outbox"][f"invoice:{view['number']}"]
    for reason in ("Premier calcul", "Remise interne"):
        assert reason not in str(invoice) and reason not in str(replay["outbox"])


def test_missing_line_amount_is_separate_from_a_later_correction(replay: dict) -> None:
    draft = replay["drafts"][DRAFT]
    draft.update(lines={"Main-d’œuvre": 8600, "Pièce": None}, included=None, price_details=None)
    finance.handle(replay, {"action": "correct_draft", "id": DRAFT, "total": "360", "reason": "Révision"})
    rows = finance.context(replay, {"focus": DRAFT})["focus_draft"]["price_lines"]
    assert [(row["label"], row["cents"]) for row in rows] == [
        ("Main-d’œuvre", 8600), ("Montant non détaillé", 27122), ("Ajustement manuel", 278),
    ]
    assert sum(row["cents"] for row in rows) == draft["total"] == 36000
