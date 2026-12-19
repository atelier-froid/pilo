"""Browse and refine the same queue on the dispatch board and in the list."""

import pytest
from playwright.sync_api import expect


@pytest.mark.parametrize("width", [320, 390, 1366])
def test_board_to_detail_and_back(page, base, width):
    page.set_viewport_size({"width": width, "height": 844})
    page.goto(base)
    expect(page.locator(".ticket")).to_have_count(190)
    expect(page.locator("#visit")).to_have_count(0)
    expect(page.locator(".lane")).to_have_count(4)
    expect(page.locator(".ticket .blocker")).to_have_count(42)
    expect(page.locator(".lane.stock .blocker")).to_have_count(10)
    expect(page.locator("#more-filters")).to_be_hidden()
    page.get_by_role("button", name="Filtres").click()
    page.get_by_label("Rechercher").fill("Residence Bleue")
    for key, value in {
        "priority": "P2",
        "branch": "Gennevilliers",
        "assignee": "E054",
        "day": "2026-12-05",
        "kind": "revisite",
        "show": "overlap",
        "status": "stock",
    }.items():
        page.locator(f"select[name={key}]").select_option(value)
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    page.get_by_role("button", name="Appliquer").click()
    expect(page.locator(".ticket")).to_have_count(1)
    page.locator(".ticket").click()
    expect(page.locator("#visit")).to_contain_text("PLAN-2026-0009")
    expect(page.locator("#visit")).to_contain_text("Conflit E054")
    expect(page.locator(".stop")).to_have_count(1)
    page.get_by_role("link", name="Tableau", exact=True).click()
    expect(page.locator(".ticket")).to_have_count(1)
    page.get_by_role("link", name="Retirer le filtre Priorité").click()
    expect(page.locator("[name=priority]")).to_have_value("")
    expect(page.locator("[name=assignee]")).to_have_value("E054")
    page.get_by_label("Rechercher").fill("xyz-no-client")
    page.get_by_role("button", name="Appliquer").click()
    expect(page.locator("main")).to_contain_text("Aucune intervention")
    expect(page.locator(".ticket")).to_have_count(0)
    page.get_by_role("link", name="Effacer les filtres").click()
    expect(page.locator(".ticket")).to_have_count(190)
    assert page.evaluate("document.documentElement.scrollWidth") <= width


def test_cancel_moves_one_card_without_switching_clients(page, base):
    page.goto(base + "/?status=planned")
    page.locator("#card-PLAN-2026-0031").click()
    page.locator("summary", has_text="Annuler cette visite").click()
    page.get_by_label("Motif", exact=True).fill("Accès impossible")
    page.get_by_role("button", name="Confirmer l’annulation").click()
    expect(page.locator("#visit")).to_contain_text("Maison Morel")
    expect(page.locator("#visit")).to_contain_text("ne correspond plus")
    page.get_by_role("link", name="Tableau", exact=True).click()
    expect(page.locator(".ticket")).to_have_count(102)
    page.get_by_text("Effacer les filtres").click()
    expect(page.locator(".lane.done .ticket")).to_have_count(1)
    expect(page.locator(".lane.done")).to_contain_text("Annulée")
    expect(page.locator(".ticket")).to_have_count(190)
