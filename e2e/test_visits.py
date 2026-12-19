"""Planning and technician journeys against the live replay."""

import pytest
from playwright.sync_api import Page, expect

import predictions
from e2e.flows import open_morel_mission


def act(page: Page, name: str):
    return page.locator(f'main button[value="{name}"]')


def advance(page: Page, stamp: str):
    page.locator(".clock summary").click()
    form = page.locator(".clock form:has(input[type=datetime-local])")
    form.locator("input[name=when]").fill(stamp)
    form.locator("button[value=clock]").click()


def arrive(page: Page, base: str):
    page.set_viewport_size({"width": 390, "height": 844})
    open_morel_mission(page, base)
    expect(act(page, "depart")).to_have_count(0)
    act(page, "pickup").click()
    page.get_by_role("button", name="Partir sans localisation").click()
    expect(act(page, "stop")).to_have_count(0)
    act(page, "arrive").click()
    expect(act(page, "depart")).to_have_count(0)
    page.locator(".phone a[href^='/field?']").click()
    expect(page.locator("#field-report")).to_be_visible()


def work(page: Page):
    act(page, "start_labor").click()
    expect(act(page, "end_labor")).to_have_count(0)
    advance(page, "2026-12-01T08:30")
    expect(page.locator("main")).to_contain_text("60 min sur place")
    act(page, "end_labor").click()
    expect(page.locator("input[name=elapsed_min]")).to_have_value("60")


def sign(page: Page):
    page.locator("input[name=tech_signature]").fill("Sébastien Fournier")
    act(page, "sign_technician").click()
    page.locator("input[name=customer_signature]").fill("Client Morel")
    act(page, "sign_customer").click()
    expect(page.locator("main")).to_contain_text("Client signataire")


def test_combined_filters_and_empty_selection(page, base):
    page.goto(base)
    page.get_by_role("link", name="Liste", exact=True).click()
    page.get_by_role("button", name="Filtres").click()
    page.get_by_label("Points de vigilance").select_option(label="Conflits")
    page.get_by_role("button", name="Appliquer", exact=True).click()
    expect(page.locator(".stop")).to_have_count(42)
    page.get_by_label("Agence", exact=True).select_option(label="Paris")
    page.get_by_label("Rechercher").fill("E054")
    page.get_by_role("button", name="Appliquer", exact=True).click()
    expect(page.locator(".stop.active")).to_have_count(1)
    page.locator(".stop", has_text="PLAN-2026-0009").click()
    expect(page.locator("#visit")).to_contain_text("Conflit E054")
    page.locator("#visit .notice a", has_text="0173").click()
    expect(page.locator("#visit")).to_contain_text("Chez des Amis")
    page.get_by_text("Effacer les filtres").click()
    page.get_by_role("button", name="Filtres").click()
    page.get_by_label("Points de vigilance").select_option(label="Pièces attendues")
    page.get_by_role("button", name="Appliquer", exact=True).click()
    expect(page.locator(".stop")).to_have_count(43)
    page.get_by_label("Rechercher").fill("PLAN-2026-0031")
    page.get_by_role("button", name="Appliquer", exact=True).click()
    expect(page.locator(".list")).to_contain_text("Aucun résultat")
    expect(page.locator("#visit")).to_have_count(0)
    page.get_by_text("Effacer les filtres").click()
    expect(page.locator(".stop")).to_have_count(190)


def test_one_receipt_blocks_early_pickup(page, base):
    page.goto(base)
    page.locator("#card-PLAN-2026-0031").click()
    page.get_by_text("Comparer les deux visites").click()
    expect(page.locator("#visit")).to_contain_text("PLAN-2026-0001")
    page.get_by_text("Comparer les deux visites").click()
    expect(page.locator("#visit")).to_contain_text("PLAN-2026-0031")
    page.goto(base + "/?job=PLAN-2026-0009")
    act(page, "supply").click()
    expect(act(page, "supply")).to_have_count(0)
    page.get_by_role("link", name="Alertes").click()
    expect(page.locator("#alerts")).to_contain_text("REGUL-GLA-100")
    page.locator("input[name=available]").fill("2026-12-04T10:00")
    act(page, "hold").click()
    held = page.locator("#visit a", has_text="Réservée")
    expect(held).to_have_count(1)
    held.click()
    dispatch_url = page.url
    expect(act(page, "supply")).to_have_count(0)
    page.locator("#visit a", has_text="Ouvrir la mission").click()
    expect(act(page, "pickup")).to_have_count(0)
    expect(page.locator(".phone")).to_contain_text("Retrait possible")
    advance(page, "2026-12-04T10:00")
    act(page, "pickup").click()
    expect(act(page, "depart")).to_have_count(2)
    page.goto(dispatch_url)
    expect(page.locator("#visit")).to_contain_text("Pièce récupérée")
    expect(act(page, "supply")).to_have_count(0)


def test_reassign_after_refusal_and_confirm_transfer(page, base):
    page.goto(base)
    page.locator("#card-PLAN-2026-0031").click()
    page.locator("summary", has_text="Qui envoyer").click()
    act(page, "offer").click()
    page.get_by_text("Voir la proposition").first.click()
    refused = page.url
    act(page, "decline").click()
    expect(act(page, "accept")).to_have_count(0)
    page.goto(base)
    page.locator("#card-PLAN-2026-0031").click()
    page.get_by_text("Voir la proposition").first.click()
    act(page, "accept").click()
    expect(act(page, "pickup")).to_have_count(0)
    expect(act(page, "depart")).to_have_count(0)
    page.get_by_text("Transfert à confirmer").click()
    act(page, "confirm_transfer").click()
    expect(act(page, "confirm_transfer")).to_have_count(0)
    page.get_by_text("Ouvrir la mission").click()
    act(page, "pickup").click()
    expect(act(page, "depart")).to_have_count(2)
    page.goto(refused)
    expect(page.locator(".phone")).to_contain_text("Mission déjà prise")
    expect(act(page, "depart")).to_have_count(0)


def test_provisional_part_is_optional(page, base, monkeypatch):
    # Exercise the configurable threshold with the original synthetic visit.
    monkeypatch.setattr(predictions, "THRESHOLD", 0.01)
    page.goto(base + "/?job=PLAN-2026-0145")
    page.locator("summary", has_text="Qui envoyer").click()
    act(page, "offer").click()
    page.get_by_text("Voir la proposition").first.click()
    act(page, "accept").click()
    expect(act(page, "depart")).to_have_count(2)
    if page.get_by_text("Transfert à confirmer").count():
        page.get_by_text("Transfert à confirmer").click()
        act(page, "confirm_transfer").click()
        page.get_by_text("Ouvrir la mission").click()
    act(page, "collect_optional").click()
    expect(act(page, "collect_optional")).to_have_count(0)
    expect(page.locator(".phone")).to_contain_text("Pièce récupérée")


def test_verified_mobile_and_revocation(page, base):
    page.goto(base + "/?job=PLAN-2026-0081")
    page.locator("input[name=mobile]").fill("0612345678")
    act(page, "send").click()
    expect(act(page, "revoke")).to_have_count(0)
    page.locator("input[name=verified]").check()
    act(page, "send").click()
    link = page.locator("#visit a[href^='/suivi/']").get_attribute("href")
    act(page, "revoke").click()
    expect(act(page, "revoke")).to_have_count(0)
    assert page.goto(base + link).status == 410


def test_delay_end_sharing_and_cancel(page, base):
    open_morel_mission(page, base)
    advance(page, "2026-12-04T15:10")
    act(page, "pickup").click()
    page.locator("summary", has_text="Retard").click()
    page.get_by_text("Encore 30 min").click()
    expect(page.locator(".phone")).to_contain_text("16 h 06 – 16 h 16")
    act(page, "depart").first.click()
    expect(page.locator(".marker")).to_be_visible()
    act(page, "stop").click()
    expect(page.locator(".marker")).to_have_count(0)
    page.goto(base)
    page.locator("#card-PLAN-2026-0031").click()
    page.locator("summary", has_text="Annuler cette visite").click()
    act(page, "cancel").click()
    expect(page.locator("input[name=reason]")).to_be_visible()
    page.locator("input[name=reason]").fill("Annulation client")
    act(page, "cancel").click()
    expect(page.locator("#visit")).to_contain_text("Annulée")
    expect(page.locator("#visit button")).to_have_count(0)
    open_morel_mission(page, base)
    expect(page.locator(".phone button")).to_have_count(0)
    page.get_by_role("link", name="Mes missions").click()
    closed = page.locator(".mission.closed", has_text="Maison Morel")
    expect(closed).to_contain_text("Annulée")
    expect(page.locator(".featured")).to_contain_text("Supérette Express")


def test_quote_revision_decline_and_reprice(page, base):
    arrive(page, base)
    act(page, "prepare_quote").click()

    def code():
        return page.locator(".notice", has_text="SMS acheteur").inner_text().split()[-1]

    stale = code()
    act(page, "revise_quote").click()
    assert code() != stale
    page.locator("[name=code]").fill(stale)
    act(page, "approve_quote").click()
    expect(page.get_by_role("alert")).to_contain_text("Code expiré")
    page.locator("[name=code]").fill(code())
    act(page, "decline_quote").click()
    expect(page.locator("main")).to_contain_text("Refusé par le client")
    act(page, "revise_quote").click()
    page.locator("[name=code]").fill(code())
    act(page, "approve_quote").click()
    expect(page.locator("main")).to_contain_text("Devis accepté")
    work(page)
    page.get_by_text("Autres pièces").click()
    page.locator("[name=extra_ref_1]").fill("SONDE-UNI-100")
    page.locator("[name=extra_qty_1]").fill("2")
    page.locator("#report button[value=prepare_quote]").click()
    expect(page.locator("main")).to_contain_text("388,00")
    expect(act(page, "approve_quote")).to_be_visible()


def test_absent_and_rebook(page, base):
    arrive(page, base)
    page.locator("summary", has_text="Client absent").click()
    page.locator("[name=tech_signature]").fill("Sébastien Fournier")
    act(page, "sign_technician").click()
    expect(act(page, "sign_customer")).to_have_count(0)
    act(page, "book_followup").first.click()
    expect(act(page, "reopen_report")).to_have_count(0)
    page.get_by_role("link", name="Visite confirmée").click()
    expect(page.locator("#visit")).to_contain_text("RET-PLAN-2026-0031")


@pytest.mark.parametrize(
    ("reason", "field", "value", "result"),
    [
        ("piece_manquante", "missing_ref", "COMP-POL-107", "Approvisionnement"),
        ("remplacement", "diagnosis", "Irréparable", "Devis de remplacement"),
        ("a_revoir", "reason", "Contrôle", "Reprise par un technicien confirmé"),
    ],
)
def test_followup(page, base, reason, field, value, result):
    arrive(page, base)
    work(page)
    page.locator("[value=contre_visite]").check()
    page.locator("[name=subreason]").select_option(reason)
    page.locator(f"[name={field}]").fill(value)
    expect(page.locator("[name=qty_REGUL-KAL-100]")).to_be_disabled()
    sign(page)
    expect(page.locator("main")).to_contain_text(result)
    if reason == "piece_manquante":
        expect(act(page, "receive_part")).to_have_count(0)
        page.locator("[name=expected]").fill("2026-12-02")
        act(page, "approve_purchase").click()
        expect(act(page, "book_followup")).to_have_count(0)
        act(page, "receive_part").click()
        expect(page.locator("main")).to_contain_text("Réception confirmée")
        expect(act(page, "book_followup").first).to_be_visible()


def test_offline_copy_sync_dispute_and_correction(page, base):
    arrive(page, base)
    work(page)
    page.locator("[name=note]").fill("Réglage")
    page.context.set_offline(True)
    act(page, "save_offline").click()
    page.locator("#pending summary").click()
    expect(page.locator("#pending dl")).to_contain_text("Réglage")
    page.locator("#discard-draft").click()
    expect(page.locator("#pending")).to_be_hidden()
    page.locator("[name=tech_signature]").fill("Sébastien Fournier")
    act(page, "sign_technician").click()
    expect(page.locator("#pending")).to_be_visible()
    page.context.set_offline(False)
    act(page, "sync_offline").click()
    expect(page.locator("main")).to_contain_text("Réglage")
    # Typing a name before disputing must never count as a signature.
    page.locator("[name=customer_signature]").fill("Client Morel")
    act(page, "submit_report").click()
    expect(page.locator("main")).to_contain_text("Désaccord signalé")
    expect(page.locator("#report [value=repare]")).to_be_checked()
    expect(page.locator("[name=note]")).to_have_value("Réglage")
    expect(page.locator("[name=qty_REGUL-KAL-100]")).to_have_value("1")
    expect(page.locator("[name=elapsed_min]")).to_have_value("60")
    expect(page.locator("#field-report")).not_to_contain_text("Client signataire")
    page.locator("[name=elapsed_min]").fill("62")
    page.locator("[name=confirm_elapsed]").check()
    sign(page)
    expect(page.locator("main")).to_contain_text("62 min sur place")
    expect(page.locator("#field-report")).to_contain_text("Rapport contesté")
    act(page, "reopen_report").click()
    expect(act(page, "sign_technician")).to_be_visible()
    expect(page.locator("[href*='/finance?focus=']")).to_have_count(0)
    duration = page.locator("[name=elapsed_min]")
    confirmation = page.locator("[name=confirm_elapsed]")
    expect(duration).to_have_value("62")
    expect(confirmation).to_be_visible()
    expect(confirmation).to_be_checked()
    duration.fill("63")
    expect(confirmation).not_to_be_checked()
    confirmation.check()
    duration.fill("64")
    expect(confirmation).not_to_be_checked()
    duration.fill("60")
    expect(confirmation).to_be_disabled()
    expect(confirmation).to_be_hidden()
    duration.fill("62")
    expect(confirmation).to_be_checked()


def test_warranty_only_for_installed_eligible_part(page, base):
    page.goto(base + "/tech?job=PLAN-2026-0169")
    page.get_by_role("button", name="Partir sans localisation").click()
    act(page, "arrive").click()
    page.locator(".phone a[href^='/field?']").click()
    work(page)
    photo = page.locator("[name=nameplate]")
    expect(photo).to_be_disabled()
    page.get_by_text("Autres pièces").click()
    ref = page.locator("[name=extra_ref_1]")
    ref.fill("JOINT-UNI-100")
    expect(photo).to_be_disabled()
    ref.fill("COMP-GLA-100")
    expect(photo).to_be_visible()
    page.locator("[name=extra_qty_1]").fill("0")
    expect(photo).to_be_disabled()
    page.locator("[name=extra_qty_1]").fill("1")
    page.locator("[name=tech_signature]").fill("Technicien")
    act(page, "sign_technician").click()
    expect(photo).to_be_visible()
    photo.check()
    act(page, "sign_technician").click()
    expect(act(page, "sign_customer")).to_be_visible()


def test_expired_offer_and_reset(page, base):
    page.goto(base)
    page.locator("#card-PLAN-2026-0031").click()
    page.locator("summary", has_text="Qui envoyer").click()
    act(page, "offer").click()
    page.get_by_text("Voir la proposition").first.click()
    advance(page, "2026-12-01T08:01")
    expect(act(page, "accept")).to_have_count(0)
    expect(page.locator(".phone")).to_contain_text("Offre expirée")
    page.goto(base)
    expect(page.locator("#alerts")).to_contain_text("Offre expirée")
    page.locator(".clock summary").click()
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".clock button[value=reset_replay]").click()
    expect(page.locator("#alerts")).to_have_count(0)
    expect(page.locator(".clock summary")).to_contain_text("07:30")


def test_optional_transfer_cannot_be_collected_after_departure(page, base, monkeypatch):
    monkeypatch.setattr(predictions, "THRESHOLD", 0.01)
    url = base + "/?job=PLAN-2026-0145"
    page.goto(url)
    page.locator("summary", has_text="Qui envoyer").click()
    act(page, "offer").click()
    page.locator("#visit a[href*='tech=E070']").click()
    act(page, "accept").click()
    expect(page.get_by_text("Transfert à confirmer")).to_be_visible()
    act(page, "depart").first.click()
    expect(act(page, "collect_optional")).to_have_count(0)
    page.goto(url)
    expect(page.locator("#visit")).to_contain_text("En route")
    expect(act(page, "confirm_transfer")).to_have_count(0)
