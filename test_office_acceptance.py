"""Reconcile each distinct office cohort against the pinned source export."""

from reconcile import Bill, Quote, Warranty, quotes, visits


def test_quote_followup_and_early_competition() -> None:
    reviews = quotes()
    assert len(reviews) == 125
    assert reviews["DV26-01439"].sent_age is None
    assert reviews["DV26-01278"].sent_age == 37
    assert {key for key, q in reviews.items() if q.warning} == {
        "DV26-01623",
        "DV26-01663",
        "DV26-01695",
    }
    assert reviews.pop("DV26-01695") == Quote(
        "en_attente", 1_826_144, 11, 3, "", ("M036742", "M036743")
    )
    for status, count, value in [
        ("a_envoyer", 26, 39_524_401),
        ("en_attente", 47, 42_624_737),
        ("sans_reponse", 51, 71_711_309),
    ]:
        cohort = [q for q in reviews.values() if q.status == status]
        assert len(cohort) == count
        assert sum(q.cents for q in cohort) == value
    sent = [q for q in reviews.values() if q.sent_age is not None]
    assert len(sent) == 98
    assert sum(bool(q.outbound) for q in sent) == 45


def test_invoice_reconciliation_and_warranty_deadlines() -> None:
    bills, warranties = visits()
    assert len(bills) == 9
    assert all(key.startswith("LY") for key in bills)
    assert bills["LY26-5211"] == Bill(24_100, 7, ("LY-F2026-04025",))
    assert sum(b.cents for b in bills.values() if b.candidates) == 127_400
    assert {key: b.cents for key, b in bills.items() if not b.candidates} == {
        "LY26-5251": 32_700,
        "LY26-5231": 15_500,
        "LY26-5307": 15_500,
    }
    assert len(warranties) == 18
    assert sum(key.startswith("LY") for key, part in warranties) == 2
    assert sum(w.cents for w in warranties.values()) == 472_250
    urgent = [w for w in warranties.values() if 0 <= w.days_left <= 7]
    assert len(urgent) == 4
    assert sum(w.cents for w in urgent) == 108_565
    assert {key: w for key, w in warranties.items() if w.days_left == 0} == {
        ("INT-IDF-2026-19110", "RESIS-KAL-100"): Warranty(9_324, 0),
        ("INT-IDF-2026-18971", "VEVAP-POL-135"): Warranty(18_087, 0),
    }
