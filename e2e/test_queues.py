"""Follow each decision through the live guest workspace, using the synthetic export."""

import re

import pytest
from playwright.sync_api import Page, expect

from e2e.flows import advance, sign_morel


def act(page: Page, action: str) -> None:
    page.locator(f"button[value={action}]").click()


def expand(page: Page, title: str) -> None:
    page.locator("summary", has_text=title).click()


def test_hold_resolve_remind_and_pay(page: Page, base: str) -> None:
    page.goto(base + "/finance")
    page.get_by_label("Client ou référence").fill("LY-F2026-03641")
    page.get_by_role("button", name="Rechercher").click()
    invoice = page.locator("#facture")
    expect(invoice).to_contain_text("237,60 € TTC")
    expect(invoice).to_contain_text("Inconnu")
    expand(page, "Signaler un litige")
    page.get_by_label("Motif du litige").fill("Contrat à vérifier")
    act(page, "pause_reminders")
    expect(invoice).to_contain_text("Contrat à vérifier")
    expect(invoice.locator("[value=confirm_no_reminders]")).to_have_count(0)
    page.get_by_label("Conclusion du contrôle").fill("Prestation hors contrat vérifiée")
    act(page, "resolve_dispute")
    act(page, "confirm_no_reminders")
    expect(invoice).to_contain_text("Envois simulés · 1")
    expect(invoice.locator("[value=confirm_no_reminders]")).to_have_count(0)
    expand(page, "Enregistrer un règlement")
    act(page, "replay_payment")
    expect(invoice).to_contain_text("Règlement enregistré le 01/12/2026")
    expect(invoice.locator("button")).to_have_count(0)


def test_identify_and_approve_chain(page: Page, base: str) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(base + "/finance?focus=FA2026-009295")
    page.get_by_label("Identifiant CRM").fill("CLI-10201")
    act(page, "assign_client")
    expect(page.locator("#facture")).to_contain_text("CLI-10201")
    act(page, "approve_reminder")
    expect(page.locator("#facture")).to_contain_text("Envois simulés · 1")
    expect(page.locator("button[value=approve_reminder]")).to_have_count(0)


def test_finance_lists_and_notice(page: Page, base: str) -> None:
    page.goto(base + "/finance")
    for key in ["brouillons", "litiges", "historique", "retards"]:
        page.locator(f'a[href="?file={key}"]').click()
        expect(page.locator(".metric[aria-current]")).to_have_count(1)
    page.get_by_role("link", name="Suivant", exact=True).click()
    page.get_by_role("link", name="Précédent").click()
    expand(page, "Encours et calendrier")
    expand(page, "Rapprocher avec le bilan")
    expect(page.get_by_text("Le bilan au 30/11", exact=False)).to_be_visible()
    for title in ["Clients à identifier", "Enseignes", "Mises en demeure"]:
        page.locator("#suivi a", has_text=title).click()
        expect(page.locator("#suivi strong").first).to_contain_text(title)
    page.locator('#suivi a[href*="focus="]').first.click()
    act(page, "approve_notice")
    expect(page.locator("#facture")).to_contain_text("Envois simulés · 4")
    expect(page.locator("button[value=approve_notice]")).to_have_count(0)
    page.get_by_role("link", name="Retour à la liste").click()
    expect(page.locator("#suivi")).to_contain_text("Mises en demeure · 2")


@pytest.mark.parametrize(
    ("action", "result"),
    [
        ("reply", "Réponse reçue"),
        ("won", "Accepté, transmis au planning"),
        ("lost", "Refusé"),
    ],
)
def test_quote_decision(page: Page, base: str, action: str, result: str) -> None:
    page.goto(base + "/office?job=DV26-01695")
    if action == "reply":
        for field in ("thread", "delivery", "current"):
            page.locator(f"[name={field}]").check()
        act(page, "prepare")
        expect(page.locator("#dossier")).to_contain_text("Bonjour")
    else:
        expand(page, "Réponse du client")
    act(page, action)
    expect(page.locator("#dossier")).to_contain_text(result)
    expect(page.locator("#dossier")).to_contain_text("Un concurrent est mentionné")
    expect(page.locator("#dossier button")).to_have_count(0)
    expect(page.locator("#dossier")).not_to_contain_text("Bonjour")


def test_sales_queue_assignment_and_defer(page: Page, base: str) -> None:
    page.goto(base + "/office")
    page.locator('a[href="?queue=quotes"]').click()
    page.get_by_label("Recherche").fill("DV26-01686")
    page.get_by_role("button", name="Rechercher").click()
    page.locator(".stop").click()
    page.locator("[name=approved]").check()
    act(page, "prepare")
    expect(page.locator("#dossier")).to_contain_text("Brouillon")
    expand(page, "Attribuer")
    page.locator("[name=owner]").fill("Service commercial")
    act(page, "assign")
    expect(page.locator("#dossier")).to_contain_text("Service commercial")
    expand(page, "Attribuer")
    page.locator("[name=until]").fill("2026-12-03")
    act(page, "defer")
    expect(page.locator("#dossier")).to_contain_text("Reporté au 03/12/2026")
    expand(page, "Décisions")
    expect(page.get_by_text("Confié à Service commercial", exact=False)).to_be_visible()
    page.locator(".list").get_by_role("link", name="À traiter", exact=True).click()
    page.get_by_role("link", name="Historique", exact=True).click()
    expect(page.locator(".list")).to_contain_text("DV26-01686")


def test_expired_billing_keeps_duplicate_warning(page: Page, base: str) -> None:
    page.goto(base + "/office?job=LY26-5211")
    advance(page, "2026-12-09T08:00")
    dossier = page.locator("#dossier")
    expect(dossier).to_contain_text("Délai dépassé")
    expect(dossier).to_contain_text("LY-F2026-04025 · Facture possible")
    expect(dossier.locator("button")).to_have_count(0)


def test_deferred_quote_keeps_thread_warning(page: Page, base: str) -> None:
    page.goto(base + "/office?job=DV26-01695")
    expand(page, "Attribuer")
    page.locator("[name=until]").fill("2026-12-03")
    act(page, "defer")
    dossier = page.locator("#dossier")
    expect(dossier).to_contain_text("Reporté au 03/12/2026")
    expect(dossier).to_contain_text("M036742 · M036743")
    expect(dossier.locator("button")).to_have_count(0)


def create_held_draft(page: Page, base: str) -> None:
    page.goto(base + "/office?job=LY26-5231")
    for name, value in [
        ("operator", "Léa"),
        ("reason", "Oubli de saisie"),
        ("proof", "Bon papier"),
    ]:
        page.locator(f"#dossier form:has([value=verify]) [name={name}]").fill(value)
    page.locator("[name=signed]").check()
    act(page, "verify")
    page.get_by_role("link", name="Ouvrir le brouillon").click()


def test_batch_only_processes_visible_drafts(page: Page, base: str) -> None:
    create_held_draft(page, base)
    sign_morel(page, base)
    page.locator('a[href*="/finance?focus=BRO"]').click()
    drafts = page.locator("#brouillons")
    drafts.get_by_label("Agence").select_option(label="Lyon · EBP")
    expect(drafts.locator("button[value=approve_batch]")).to_contain_text("· 1")
    drafts.get_by_label("Statut").select_option("review")
    drafts.get_by_role("button", name="Filtrer").click()
    expect(drafts.locator("button[value=approve_batch]")).to_have_count(0)
    expect(drafts).not_to_contain_text("BRO-PLAN-2026-0031")
    drafts.get_by_role("link", name="Prêts à valider · 1").click()
    expect(drafts).not_to_contain_text("LY26-5231")
    act(page, "approve_batch")
    expect(drafts.get_by_label("Agence")).to_have_value("Vénissieux")
    expect(drafts.locator("button[value=send_batch]")).to_contain_text("· 1")
    drafts.get_by_label("Statut").select_option("review")
    drafts.get_by_role("button", name="Filtrer").click()
    expect(drafts.locator("button[value=send_batch]")).to_have_count(0)
    drafts.get_by_role("link", name="Émises à envoyer · 1").click()
    act(page, "send_batch")
    expect(drafts.locator("summary", has_text="LY26-5231")).to_contain_text(
        "À vérifier"
    )
    expect(drafts.locator("summary", has_text="BRO-PLAN-2026-0031")).to_contain_text(
        "Envoyée"
    )


def test_match_and_block_duplicate_billing(page: Page, base: str) -> None:
    page.goto(base + "/office")
    page.locator('a[href="?queue=billing"]').click()
    page.locator(".stop", has_text="LY26-5211").click()
    expand(page, "Compte rendu")
    expect(page.locator("[name=invoice]")).to_have_value("LY-F2026-04025")
    page.locator("[name=verified]").check()
    act(page, "link")
    expect(page.locator("#dossier")).to_contain_text("Facture vérifiée et associée")
    expect(page.locator("#dossier")).to_contain_text("LY-F2026-04025 · Rapprochement initial")
    expect(page.locator("#dossier button")).to_have_count(0)
    create_held_draft(page, base)
    expect(page.locator("#brouillons")).to_contain_text(
        "Les deux signatures sont requises"
    )
    expect(page.locator("button[value=approve_draft]")).to_have_count(0)
    expand(page, "Retour au bureau")
    page.get_by_label("Motif du retour").fill("Numériser le bon")
    act(page, "send_back_draft")
    expect(page.locator("#brouillons")).to_contain_text("Numériser le bon")
    expect(page.locator("button[value=send_back_draft]")).to_have_count(0)


@pytest.mark.parametrize(
    ("job", "field"),
    [
        ("INT-IDF-2026-18971", "portal"),
        ("LY26-5928", "photo"),
        ("INT-IDF-2026-19245", "returned"),
    ],
)
def test_claim_evidence(page: Page, base: str, job: str, field: str) -> None:
    page.goto(base + "/office?job=" + job)
    act(page, "prepare")
    expand(page, "Brouillon de demande")
    expect(page.locator("#dossier details[open]")).to_contain_text(job)
    page.locator(f"[name={field}]").check()
    act(page, "file")
    expect(page.locator("#dossier")).to_contain_text("Avoir attendu")
    expect(page.locator("button[value=file]")).to_have_count(0)


@pytest.mark.parametrize("imported", [True, False])
def test_claim_credit(page: Page, base: str, imported: bool) -> None:
    page.goto(base + "/office?job=INT-IDF-2026-19110")
    if imported:
        expand(page, "Demande déjà déposée")
    act(page, "pending" if imported else "prepare")
    page.locator("[name=credit_ref]").fill("AV-001")
    page.locator("[name=amount]").fill("90,31")
    page.locator("[name=verified]").check()
    act(page, "credit")
    expect(page.locator("#dossier")).to_contain_text("Avoir reçu · 90,31 € HT")
    expect(page.locator("#dossier button")).to_have_count(0)
    page.get_by_role("link", name="Avoirs attendus", exact=False).click()
    expect(page.locator(".list")).to_contain_text("AV-001")


def test_expired_claim_is_read_only(page: Page, base: str) -> None:
    page.goto(base + "/office?job=INT-IDF-2026-19110")
    expect(page.locator("#dossier")).to_contain_text("Aujourd’hui")
    advance(page, "2026-12-02T08:00")
    expect(page.locator("#dossier")).to_contain_text("Délai dépassé")
    expect(page.locator("#dossier button")).to_have_count(0)


def test_dismiss_claim(page: Page, base: str) -> None:
    page.goto(base + "/office")
    expand(page, "Attribuer")
    page.locator("form:has([value=dismiss]) input[name=reason]").fill("Doublon vérifié")
    act(page, "dismiss")
    expand(page, "Décisions")
    expect(page.locator("#dossier")).to_contain_text("Doublon vérifié")
    page.locator('.metrics a[href="?queue=claims"]').click()
    expect(page.locator(".list .stop")).to_have_count(17)


def test_inspection_pages_and_hold(page: Page, base: str) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(base + "/leaks")
    page.get_by_role("link", name="Suivantes").click()
    first = page.locator(".stop").first
    expect(first).to_have_class(re.compile("active"))
    page.get_by_role("link", name="Précédentes").click()
    for group in ("soon", "missing", "review", "due"):
        page.locator(f'a[href="?group={group}"]').click()
        if group in ("missing", "review"):
            expect(page.locator("#machine .warn")).to_be_visible()
            expect(page.locator("[value=schedule]")).to_have_count(0)
    page.locator("input[name=q]").fill("EQ-106807")
    page.get_by_role("button", name="Rechercher").click()
    page.locator(".stop").click()
    expect(page.locator("#machine")).to_contain_text("CT-LY-0096")
    page.locator("[name=choice]").select_option(index=1)
    page.locator("[name=confirmed]").check()
    act(page, "schedule")
    expect(page.locator("#machine")).to_contain_text("Ouvrir la visite")
    expect(page.locator("[value=schedule]")).to_have_count(0)


def test_pilot_calculations(page: Page, base: str) -> None:
    page.goto(base + "/pilot")
    for title in [
        "Pourquoi agir",
        "Comment lire",
        "Délais avant",
        "Effet possible",
        "Scénarios",
    ]:
        expand(page, title)
    for result in ["6222", "16 087,70", "790,00", "9 480,00", "34 180,00"]:
        expect(page.locator("main")).to_contain_text(result)


def test_individual_invoice_detail_on_phone(page: Page, base: str) -> None:
    sign_morel(page, base)
    page.locator('a[href*="/finance?focus=BRO"]').click()
    page.set_viewport_size({"width": 320, "height": 780})
    act(page, "approve_draft")
    preview = page.get_by_role("region", name="Détail du prix")
    expect(preview).to_be_visible()
    expect(preview).to_contain_text("1 × 271,22 €")
    expect(preview).to_contain_text("2 × 43,00 € par demi-heure")
    expect(preview).to_contain_text("Déplacement du retour non refacturé")
    expect(preview).to_contain_text("TVA (20 %)")
    expect(preview.locator("dd")).to_have_text([
        "271,22 €", "86,00 €", "0,00 €", "357,22 €", "71,44 €", "428,66 €"
    ])
    assert page.evaluate("document.documentElement.scrollWidth") <= 320
    expect(page.get_by_role("button", name="Simuler l’envoi via EBP", exact=True)).to_be_visible()
    expect(page.locator("button[value=send_batch]")).to_have_count(0)
    page.reload()
    expect(preview).to_be_visible()
    act(page, "send_invoice")
    expect(preview).to_have_count(0)
    expect(page.locator("#brouillons")).to_contain_text("Envoyée")


def test_single_invoice_correction_and_send(page: Page, base: str) -> None:
    sign_morel(page, base)
    page.locator('a[href*="/finance?focus=BRO"]').click()
    expand(page, "Corriger le montant")
    page.get_by_label("Montant HT").fill("350,05")
    page.get_by_label("Motif de correction").fill("Remise validée")
    act(page, "correct_draft")
    drafts = page.locator("#brouillons")
    expect(drafts).to_contain_text("420,06 € TTC")
    expect(drafts).to_contain_text("À vérifier")
    act(page, "approve_draft")
    expect(drafts.locator("button[value=approve_draft]")).to_have_count(0)
    preview = drafts.get_by_role("region", name="Détail du prix")
    expect(preview).to_contain_text("REGUL-KAL-100")
    expect(preview).to_contain_text("Ajustement manuel")
    expect(preview).to_contain_text("Remise validée")
    expect(preview.locator("dd")).to_have_text([
        "271,22 €", "86,00 €", "0,00 €", "-7,17 €", "350,05 €", "70,01 €", "420,06 €"
    ])
    act(page, "send_invoice")
    expect(preview).to_have_count(0)
    expect(drafts.locator("button[value=send_invoice]")).to_have_count(0)
    page.get_by_label("Statut", exact=True).select_option("sent")
    page.get_by_role("button", name="Filtrer").click()
    expect(drafts.locator("summary")).to_contain_text("Envoyée")
