"""Keep context in the three staff lookups during selection and navigation."""

from playwright.sync_api import Page, expect

from e2e.test_clients import click, verify


def search(page: Page, query: str, agency: str, label: str, choice: str) -> None:
    page.locator("input[name=q]").fill(query)
    page.get_by_text("Filtres", exact=True).click()
    page.get_by_label("Agence", exact=True).select_option(label=agency)
    page.get_by_label(label, exact=True).select_option(label=choice)
    page.get_by_role("button", name="Rechercher").click()


def test_office_filters_and_empty_history(page: Page, base: str) -> None:
    page.goto(base + "/office?queue=quotes")
    expect(page).to_have_title("Commercial · Devis · Pilo")
    expect(page.locator(".more summary strong")).to_have_text("Commercial")
    search(page, "411Ly", "Lyon", "Échéance", "En retard")
    row = page.locator(".stop").nth(1)
    key = row.locator("small").first.inner_text().split(" · ")[0]
    row.click()
    expect(page.locator("#dossier")).to_contain_text(key)
    expect(page.get_by_label("Recherche", exact=True)).to_have_value("411Ly")
    expect(page.get_by_label("Agence")).to_have_value("Vénissieux")
    expect(page.get_by_label("Échéance")).to_have_value("late")
    page.get_by_role("link", name="Historique", exact=True).click()
    expect(page.locator(".list")).to_contain_text("Aucun dossier")
    expect(page.locator("#dossier")).to_have_count(0)
    page.get_by_role("link", name="Effacer les filtres").click()
    expect(page.locator("input[name=q]")).to_have_value("")
    expect(page.get_by_role("link", name="À traiter", exact=True)).to_be_visible()


def test_machine_search_on_phone(phone: Page, base: str) -> None:
    phone.goto(base + "/leaks")
    search(phone, "Eq-", "Paris", "Fluide", "R404A")
    phone.get_by_role("link", name="Suivantes").click()
    row = phone.locator(".stop").nth(1)
    key = row.locator("small").first.inner_text().split(" · ")[1]
    row.click()
    expect(phone.locator("#machine")).to_contain_text(key)
    expect(phone.locator(".list summary")).to_have_text("Filtres · Paris · R404A")
    expect(phone.locator(".list details")).not_to_have_attribute("open", "")
    expect(phone.get_by_label("Fluide")).to_have_value("R404A")
    expect(phone.get_by_label("Agence")).to_have_value("Gennevilliers")
    expect(phone.locator("input[name=q]")).to_have_value("Eq-")
    phone.get_by_role("link", name="Précédentes").click()
    expect(phone.locator("#machine")).not_to_contain_text(key)
    phone.get_by_role("link", name="Effacer les filtres").click()
    expect(phone.locator("input[name=q]")).to_have_value("")


def test_site_picker_resumes_page_and_criteria(page: Page, base: str) -> None:
    page.goto(base + "/booking")
    page.locator("#contact").fill("bureau@example.invalid")
    click(page, "send_code")
    verify(page)
    for name, value in {
        "name": "Camille",
        "site": "Paris",
        "type": "Machine à glaçons",
        "brand": "Kalda",
        "description": "Ne fait plus de glaçons",
    }.items():
        page.locator("#unknown-" + name).fill(value)
    click(page, "submit_unknown")
    page.goto(base + "/access")
    search(page, "cli-", "Paris", "Ville", "Paris 15e")
    page.get_by_role("link", name="Suivants").click()
    match = page.locator('a[href*="client="]').first
    site = match.inner_text()
    match.click()
    expect(page.get_by_label("Machine confirmée")).to_be_visible()
    page.get_by_role("link", name="Changer de site").click()
    expect(match).to_have_text(site)
    expect(page.get_by_label("Ville")).to_have_value("Paris 15e")
    expect(page.get_by_label("Agence")).to_have_value("Gennevilliers")
    expect(page.locator("input[name=q]")).to_have_value("cli-")
    page.get_by_role("link", name="Précédents").click()
    expect(match).not_to_have_text(site)
    page.get_by_role("link", name="Effacer les filtres").click()
    expect(match).to_have_count(0)
