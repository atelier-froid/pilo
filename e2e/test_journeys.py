"""End-to-end checks for navigation, cross-role changes and offline reports."""

import re

import pytest
from playwright.sync_api import expect

from e2e.flows import advance, finish_visit, morel, open_morel_mission


@pytest.mark.parametrize("width", [320, 390, 768, 1024, 1366])
def test_navigation(page, base, width):
    page.set_viewport_size({"width": width, "height": 844})
    page.goto(base + "/")
    expect(page.locator("#sections > a strong")).to_have_text(
        ["Client", "Planificateur", "Technicien", "Comptable"]
    )
    for route, title in [
        ("tech", "Technicien · Terrain"),
        ("booking", "Client · Rendez-vous"),
        ("finance", "Comptable · Finance"),
        ("office", "Responsable garanties · Réclamations pièces"),
        ("access", "Service client · Demandes"),
        ("leaks", "Responsable QHSE · Étanchéité"),
        ("pilot", "Direction · Pilote"),
        ("", "Planificateur · Planning"),
    ]:
        if width <= 600:
            page.locator("button.menu").click()
        elif route in ("office", "access", "leaks", "pilot"):
            page.locator(".more summary").click()
        link = page.locator(
            f'nav a[href^="/{route}"]' if route else 'nav a[href="/"]'
        ).first
        role, section = title.split(" · ")
        expect(link.locator("strong")).to_be_visible()
        expect(link.locator("strong")).to_have_text(role)
        expect(link.locator("small")).to_be_visible()
        expect(link.locator("small")).to_have_text(
            "Suivi financier" if route == "office" else section
        )
        link.click()
        expect(page).to_have_title(title + " · Pilo")
        expect(page.locator("main")).not_to_be_empty()
        assert page.evaluate("document.documentElement.scrollWidth") <= width + 1, route
        for button in page.get_by_role("button").all():
            if button.is_visible():
                expect(button).to_have_accessible_name(re.compile(r"\S"))
                assert button.bounding_box()["height"] >= 43.9, button.inner_text()
    page.locator(".clock summary").press("Enter")
    expect(page.locator(".clock input[name=when]").first).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(".clock .popover")).to_be_hidden()
    page.locator(".clock summary").press("Enter")
    page.locator(".clock button[value=reset_replay]").press("Tab")
    expect(page.locator(".clock .popover")).to_be_hidden()
    page.locator(".clock summary").press("Enter")
    page.locator(".clock a").first.click()
    expect(page.locator(".stop.active")).to_contain_text("PLAN-2026-0009")
    page.go_back()
    expect(page.locator("#card-PLAN-2026-0031")).to_contain_text("Maison Morel")


def test_tracking_to_invoice(page, phone, base):
    morel(page, base)
    page.locator("button[value=send]").click()
    link = page.get_by_text("Suivre mon intervention", exact=True).first.get_attribute(
        "href"
    )
    phone.goto(base + link)
    expect(phone).to_have_title("Client · Mon intervention · Pilo")
    expect(phone.locator(".map")).to_have_count(0)
    open_morel_mission(page, base)
    page.locator("button[value=pickup]").click()
    expect(phone.locator("main")).to_contain_text("15 h 36 – 15 h 46")
    page.locator("summary", has_text="Retard").click()
    page.locator("button", has_text="Encore 15").click()
    expect(phone.locator("main")).to_contain_text("15 h 51 – 16 h 01")
    page.locator("button[value=depart]").first.click()
    expect(phone.locator(".marker")).to_be_visible()
    page.locator("button[value=arrive]").click()
    expect(phone.locator(".marker")).to_have_count(0)
    finish_visit(page)
    expect(phone.locator("main")).to_contain_text("Compte rendu signé.")
    expect(phone.locator("main")).to_contain_text("Fin d’intervention")
    sent = page.locator("details.card", has_text="Envois simulés")
    expect(sent.locator(f'a[href="{link}"]')).to_have_count(3)
    expect(sent.locator("p", has_text="SMS simulé")).to_have_count(3)
    page.locator("a[href*='/finance?focus=BRO']").click()
    page.set_viewport_size({"width": 1366, "height": 920})
    page.locator("select[name=branch]").select_option(label="Lyon · EBP")
    page.locator("button[value=approve_batch]").click()
    page.locator("button[value=send_batch]").click()
    page.goto(base + "/?job=PLAN-2026-0031")
    page.locator("select[name=scope]").select_option("documents")
    page.locator("button[value=send]").click()
    docs = (
        page.locator(".row")
        .filter(has_text="SMS simulé · Documents")
        .locator("a")
        .first.get_attribute("href")
    )
    phone.goto(base + docs)
    expect(phone).to_have_title("Client · Mes documents · Pilo")
    for category, label in [("invoice", "Facture"), ("report", "Rapport")]:
        phone.locator(f"form:has(input[value={category}]) button[value=code]").click()
        page.reload()
        code = re.search(
            label + r".*?Code à usage unique (\d+)", page.locator("body").inner_text()
        )
        assert code
        phone.locator("input[name=code]").fill(code[1])
        if category == "invoice":
            expect(phone.locator(".invoice-price")).to_have_count(0)
            phone.get_by_role("button", name="Voir ma facture").click()
            price = phone.get_by_role("region", name="Détail du prix")
            expect(price).to_contain_text("1 × 271,22 €")
            expect(price).to_contain_text("2 × 43,00 € par demi-heure")
            expect(price.locator("dd")).to_have_text([
                "271,22 €", "86,00 €", "0,00 €", "357,22 €", "71,44 €", "428,66 €"
            ])
            assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth")
            control = phone.get_by_role("link", name="Télécharger le PDF")
        else:
            control = phone.locator("button[value=download]")
        with phone.expect_download() as download:
            control.click()
        assert download.value.path().read_bytes().startswith(b"%PDF")
        if category == "invoice":
            phone.get_by_role("link", name="Mes documents").click()
            expect(phone.locator(".invoice-price")).to_have_count(0)
        else:
            phone.reload()
    # The final download consumes a code. Wait for the staff view to catch up.
    expect(page.get_by_text("SMS simulés · codes de vérification")).to_have_count(0)
    page.locator(".clock summary").click()
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.locator("button[value=reset_replay]").click()
    assert phone.reload().status == 200
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator("button[value=reset_replay]").click()
    expect(page.locator(".clock summary")).to_contain_text("01/12")
    assert phone.reload().status == 410


def test_inspection_recovers_after_two_disconnects(phone, base):
    page = phone
    page.goto(base + "/leaks?equipment=EQ-100009")
    page.locator("[name=confirmed]").check()
    page.locator("button[value=schedule]").click()
    page.get_by_text("Ouvrir la visite", exact=False).click()
    page.get_by_text("Ouvrir la mission", exact=False).click()
    for action in ["accept", "depart", "arrive"]:
        page.locator("button[value=" + action + "]").first.click()
    page.locator("a[href*='/field?job=']").first.click()
    expect(page).to_have_title("Technicien · Bon d’intervention · Pilo")
    page.locator("button[value=start_labor]").click()
    advance(page, "2026-12-01T08:17")
    page.locator("button[value=end_labor]").click()
    page.locator("[name=note]").fill("À vérifier")
    page.context.set_offline(True)
    page.locator("button[value=save_offline]").click()
    page.locator("#pending").wait_for(state="visible")
    page.context.set_offline(False)
    page.get_by_text("Brouillon enregistré.", exact=False).wait_for()
    assert page.locator("[name=note]").input_value() == "À vérifier"
    assert not page.locator("button[value=sync_offline]").count()
    page.locator("[name=leak_result]").select_option("clear")
    page.locator("[name=tech_signature]").fill("Technicien")
    page.context.set_offline(True)
    page.locator("button[value=sign_technician]").click()
    page.locator("#pending").wait_for(state="visible")
    page.context.set_offline(False)
    page.locator("button[value=sync_offline]").click()
    page.locator("[name=customer_signature]").fill("Client")
    page.locator("button[value=sign_customer]").click()
    page.goto(base + "/leaks")
    assert "EQ-100009" in page.locator("#registre").inner_text()
