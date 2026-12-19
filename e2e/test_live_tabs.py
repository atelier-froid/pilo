"""Keep Planning, Terrain, customer tracking and Finance open on one visit."""

from playwright.sync_api import Page, expect

from e2e.flows import finish_visit, morel, open_morel_mission


def test_morel_live_tabs(page: Page, phone: Page, base: str) -> None:
    morel(page, base)
    visit = page.locator("#visit")
    visit.locator("button[value=send]").click()
    link = visit.get_by_text("Suivre mon intervention", exact=True).get_attribute("href")
    assert link
    phone.goto(base + link)
    tracking = phone.locator("main")
    expect(tracking).to_contain_text("Retrait à confirmer")

    terrain = page.context.new_page()
    open_morel_mission(terrain, base)
    finance = page.context.new_page()
    finance.goto(base + "/finance?file=brouillons")
    drafts = finance.locator("#brouillons")
    expect(drafts).to_contain_text("Les interventions signées apparaîtront ici.")

    terrain.locator("button[value=pickup]").click()
    mission = terrain.locator(".phone")
    for view in (visit, mission, tracking):
        expect(view).to_contain_text("15 h 36 – 15 h 46")

    visit.locator("summary", has_text="Retard").click()
    visit.get_by_role("button", name="Encore 15 min").click()
    for view in (visit, mission, tracking):
        expect(view).to_contain_text("15 h 51 – 16 h 01")

    terrain.get_by_role("button", name="Je pars · position simulée").click()
    expect(visit).to_contain_text("En route")
    expect(tracking.locator(".marker")).to_be_visible()
    terrain.locator("button[value=arrive]").click()
    expect(visit).to_contain_text("Sur place")
    expect(tracking).to_contain_text("Sur place")
    expect(tracking.locator(".marker")).to_have_count(0)

    finish_visit(terrain)
    expect(visit).to_contain_text("Rapport signé")
    expect(tracking).to_contain_text("Compte rendu signé.")
    draft = drafts.locator("summary", has_text="BRO-PLAN-2026-0031")
    expect(draft).to_contain_text("MAISON MOREL")
    expect(draft).to_contain_text("428,66 € TTC")
    expect(draft).to_contain_text("Prêt à valider")
