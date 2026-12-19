"""Checks against the pinned Brévane export and the pilot tariff."""

from pilot import _billing, _possible_links, _price, context


def test_sizing_is_separate_from_replay_and_collections() -> None:
    state: dict = {"outbox": {}, "drafts": {}}
    study = context(state, {})
    assert state == {"outbox": {}, "drafts": {}}
    assert study["risk"]["counts"] == {
        "references": 6902,
        "exact": 6222,
        "billable": 4591,
        "linked": 3360,
        "late": 63,
        "possible": 814,
        "unmatched": 417,
        "entered": 416,
        "covered": 214,
    }
    assert study["risk"]["totals"] == {
        "late": 1_123_742,
        "possible": 15_886_901,
        "unmatched": 8_543_692,
        "covered": 3_947_784,
    }
    assert study["monthly"] == 79_000
    assert study["annual"] == 948_000
    assert [row[-1] for row in study["forecast"]] == [-748_000, 870_000, 3_418_000]


def test_reporting_and_billing_have_distinct_cohorts() -> None:
    study = context({}, {})
    assert study["reporting"] == {
        "count": 6232,
        "returns": 1360,
        "entries": 6102,
        "days": 7,
    }
    assert study["lyon"] == {
        "count": 3518,
        "days": 15,
        "entries": 2897,
        "after_entry": 9,
        "gross": 87_521_527,
        "capital": 1_608_770,
    }
    assert (study["paris"]["count"], study["paris"]["days"]) == (13803, 2)


def test_only_unique_and_consistent_bills_count() -> None:
    visit = {
        "N° bon": "L",
        "Etat": "TERMINEE",
        "Date interv": "01/01/26",
        "Code client": "C",
        "Saisi le": "",
    }
    bill = {
        "Réf. bon": "L",
        "Nature": "INTERVENTION",
        "Date": "02/01/2026",
        "Code client": "C",
        "Total TTC": "1 000,00",
    }
    assert _billing([visit], [bill], True)["count"] == 1
    assert _billing([visit, visit], [bill], True)["count"] == 0
    assert _billing([visit], [bill, bill], True)["count"] == 0
    for changed in [{"Date": "31/12/25"}, {"Code client": "D"}, {"Total TTC": "0,00"}]:
        assert _billing([visit], [bill | changed], True)["count"] == 0


def test_possible_link_is_unique_and_expires_after_day_sixty() -> None:
    old = {"N° bon": "A", "Code client": "C", "Date interv": "01/01/26"}
    new = old | {"N° bon": "B", "Date interv": "15/01/26"}
    bill = {"N° pièce": "F", "Réf. bon": "", "Code client": "C", "Date": "02/03/26"}
    assert _possible_links([new, old], [bill], {}) == {"A": "F"}
    assert _possible_links([new, old], [bill | {"Date": "03/03/26"}], {}) == {"B": "F"}
    assert _possible_links([new, old], [bill], {"A": bill}) == {"B": "F"}


def test_lyon_rate_card() -> None:
    job = {"Etat": "TERMINEE", "Type": "DEP", "Durée": "1h01"}
    assert _price(job, "", 0) == 19_800
    assert _price(job | {"Durée": "5"}, "", 0) == 15_500
    assert _price(job, "Essentiel", 1200) == 14_100
    assert _price(job | {"Type": "RETOUR"}, "Essentiel", 1200) == 1200
    assert _price(job | {"Type": "RETOUR"}, "", 0) == 12_900
    assert _price(job, "Premium", 1200) == 0
    assert _price(job | {"Etat": "CLIENT ABSENT"}, "", 0) == 6900
    assert _price(job | {"Type": "CTRL FLUIDE"}, "", 0) == 13_500
