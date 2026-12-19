"""Finance lookup on desktop and phone."""

from playwright.sync_api import Page, expect

from e2e.flows import sign_morel


def test_search_preserves_page_and_keeps_batches_separate(
    page: Page, base: str
) -> None:
    sign_morel(page, base)
    page.goto(base + "/finance?q=BRO-PLAN-2026-0031&site=Paris&etat=paid")
    expect(page.locator("#brouillons")).to_contain_text("BRO-PLAN-2026-0031")
    expect(page.locator("#suivi")).to_have_count(0)
    page.goto(base + "/finance?file=brouillons&branch=Vénissieux")
    expect(page.locator("button[value=approve_batch]")).to_be_visible()
    totals = page.locator(".metrics").inner_text()
    form = page.get_by_role("search")
    form.get_by_label("Client ou référence").fill("2026")
    form.locator("summary").click()
    form.get_by_label("Agence de facturation").select_option("Lyon")
    form.get_by_label("Paiement ou retard").select_option("paid")
    form.get_by_role("button", name="Rechercher").click()

    expect(page.locator("#brouillons, #facture, .metric[aria-current]")).to_have_count(
        0
    )
    assert page.locator(".metrics").inner_text() == totals
    results = page.locator("#suivi")
    expect(results.locator("button")).to_have_count(0)
    expect(results.locator("small")).to_have_count(12)
    assert all(
        "Lyon" in text and "Payée" in text
        for text in results.locator("small").all_text_contents()
    )
    results.get_by_role("link", name="Suivant").click()
    expect(results).to_contain_text("13–24 sur")
    second = results.inner_text()
    results.locator("a[href*='focus=']").first.click()
    expect(page.locator("#facture")).to_contain_text("Règlement enregistré")
    expect(page.locator("#facture button")).to_have_count(0)
    page.get_by_role("link", name="Retour à la liste").click()
    expect(form.locator("summary")).to_contain_text("Lyon · Payées")
    expect(form.get_by_label("Client ou référence")).to_have_value("2026")
    assert results.inner_text() == second
    results.get_by_role("link", name="Précédent").click()
    expect(results).to_contain_text("1–12 sur")
    form.get_by_role("link", name="Effacer").click()
    expect(page.locator("#brouillons")).to_be_visible()
    expect(page.locator("button[value=approve_batch]")).to_have_count(0)


def test_phone_customer_search_after_payment(phone: Page, base: str) -> None:
    phone.goto(base + "/finance?q=LY-F2026-03641&site=Lyon&etat=overdue")
    expect(phone.locator("#facture")).to_contain_text("LY-F2026-03641")
    phone.get_by_role("link", name="Retour à la liste").click()
    expect(phone.locator("#facture")).to_have_count(0)
    expect(phone.locator("#suivi")).to_contain_text("Résultats")
    expect(phone.get_by_label("Client ou référence")).to_have_value("")
    expect(phone.locator("form[role=search] summary")).to_contain_text("Lyon · En retard")
    phone.goto(base + "/finance")
    form = phone.get_by_role("search")
    form.get_by_label("Client ou référence").fill("le mamma ii 96")
    form.locator("summary").click()
    form.get_by_label("Paiement ou retard").select_option("1-13")
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390
    form.get_by_role("button", name="Rechercher").click()
    results = phone.locator("#suivi")
    expect(results).to_contain_text("1–1 sur 1")
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390
    results.get_by_role("link", name="LY-F2026-03641", exact=False).click()
    expect(phone.locator("#facture")).to_contain_text("Inconnu")
    phone.locator("summary", has_text="Enregistrer un règlement").click()
    phone.locator("button[value=replay_payment]").click()
    expect(phone.locator("#facture")).to_contain_text("Règlement enregistré")
    phone.get_by_role("link", name="Retour à la liste").click()
    expect(results).to_contain_text("Aucune facture trouvée.")
    form.get_by_role("link", name="Effacer").click()
    expect(form.get_by_label("Client ou référence")).to_have_value("")
    expect(results).to_contain_text("Suivi des factures")
