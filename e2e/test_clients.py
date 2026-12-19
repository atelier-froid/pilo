"""Exercise the appointment wizard and private links using only visible demo data."""

import re

import pytest
from playwright.sync_api import Page, expect


def click(page: Page, action: str) -> None:
    page.locator(f'button[value="{action}"]:visible').first.click()


def code(page: Page, label: str = "Boîte simulée") -> str:
    line = page.locator("p:visible").filter(has_text=label).first.inner_text()
    match = re.search(r"\b\d{6}\b", line)
    assert match, line
    return match[0]


def verify(page: Page) -> None:
    page.locator("#code").fill(code(page))
    click(page, "verify_code")


def profile(page: Page, name: str) -> None:
    page.locator("summary", has_text="Choisir un profil").click()
    page.get_by_role("button", name=re.compile(name)).click()
    verify(page)
    click(page, "select_site")


def reserve(page: Page) -> None:
    slot = page.locator("input[name=slot]:visible").first
    value = slot.input_value()
    slot.check()
    click(page, "book")
    expect(page.locator(".booking")).to_contain_text("Intervention confirmée")
    expect(page.locator(".booking")).to_contain_text(value.split("|")[1])


def test_premium_change_request(page: Page, base: str) -> None:
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(base + "/booking")
    page.locator("#contact").fill("premium@example.invalid")
    click(page, "send_code")
    page.locator("#code").fill("000000" if code(page) != "000000" else "111111")
    click(page, "verify_code")
    expect(page.get_by_role("alert")).to_contain_text("incorrect")
    set_clock(page, "2026-12-01T07:40")
    expect(page.locator(".booking")).to_contain_text("Code expiré")
    expect(page.locator("#code")).to_have_count(0)
    click(page, "send_code")
    verify(page)
    click(page, "select_site")
    page.locator("#machine").select_option("EQ-275562")
    page.locator("#symptom").select_option(label="Ne fait plus de glaçons")
    page.locator("summary", has_text="Ajouter une précision").click()
    page.locator("#note").fill("Service du midi")
    click(page, "describe")
    page.locator("input[name=goods_at_risk][value=oui]").check()
    click(page, "describe")
    expect(page.locator(".booking")).to_contain_text("Premium")
    expect(page.locator("input[name=slot]")).to_have_count(1)
    reserve(page)
    page.get_by_role("link", name="Mon intervention").click()
    click(page, "customer_code")
    page.get_by_role("button", name="Recevoir un nouveau code").click()
    page.locator("textarea[name=reason]").fill("Demain matin")
    office = page.context.new_page()
    office.goto(base + "/access")
    page.locator("input[name=code]").fill(code(office, "Code à usage unique"))
    click(page, "customer_change")
    expect(page.locator("main")).to_contain_text("Votre rendez-vous reste confirmé")
    expect(page.locator("main button")).to_have_count(0)


def test_quote_reservation_is_unique(page: Page, base: str) -> None:
    page.goto(base + "/booking")
    for attempt in range(2):
        profile(page, "Devis DLY")
        page.locator("#reason").select_option("devis")
        expect(page.locator("#symptom")).to_be_hidden()
        page.locator("#quote_id").select_option("DLY-260388")
        page.locator("#machine").select_option("EQ-280161")
        click(page, "describe")
        if not attempt:
            expect(page.locator(".booking")).to_contain_text("Montant accepté HT")
            page.locator("#day").select_option(index=1)
            reserve(page)
            click(page, "reset")
    expect(page.locator(".booking")).to_contain_text("Rendez-vous existant")
    expect(page.locator("button[value=book]")).to_have_count(0)


def test_tariff_and_edit(page: Page, base: str) -> None:
    page.goto(base + "/booking")
    profile(page, "Maison Morel")
    page.locator("#machine").select_option("autre")
    page.locator("#machine_type").fill("Machine à glaçons")
    page.locator("#machine_brand").fill("Kalda")
    page.locator("#reason").select_option("etancheite")
    click(page, "describe")
    expect(page.locator(".booking")).to_contain_text("135,00 €")
    page.get_by_role("link", name="Modifier").click()
    page.locator("#machine").select_option("EQ-272478")
    expect(page.locator("#machine_brand")).to_be_hidden()
    page.locator("#reason").select_option("depannage")
    page.locator("#symptom").select_option(label="Fuite ou flaque au sol")
    click(page, "describe")
    expect(page.locator(".booking")).to_contain_text("155,00 €")
    expect(page.locator("button[value=book]")).to_have_count(0)
    click(page, "request_price_code")
    click(page, "request_price_code")
    page.locator("input[name=code]").fill(code(page))
    click(page, "accept_price")
    expect(page.locator(".booking")).to_contain_text("Tarif accepté")
    reserve(page)


def test_preventive_visit(page: Page, base: str) -> None:
    page.goto(base + "/booking")
    profile(page, "Premium")
    page.locator("#reason").select_option("preventive")
    expect(page.locator("#machine option[value=autre]")).to_be_disabled()
    page.locator("#machine").select_option("EQ-275562")
    click(page, "describe")
    reserve(page)


@pytest.mark.parametrize(
    ("client", "machine"), [("411LY1886", "EQ-275562"), ("411LY1704", "EQ-272478")]
)
def test_private_request(
    page: Page, phone: Page, base: str, client: str, machine: str
) -> None:
    page.goto(base + "/access")
    page.get_by_role("link", name="Prendre rendez-vous").click()
    page.locator("#contact").fill("lyon@example.invalid")
    click(page, "send_code")
    verify(page)
    for key, value in {
        "name": "Camille",
        "site": "Lyon",
        "type": "Machine à glaçons"
        if client == "411LY1886"
        else "Chambre froide positive",
        "brand": "Kalda",
        "description": "Ne fait plus de glaçons"
        if client == "411LY1886"
        else "Ne refroidit plus",
        "photo": "https://example.invalid/photo",
    }.items():
        page.locator("#unknown-" + key).fill(value)
    click(page, "submit_unknown")
    link = page.get_by_role("link", name="Suivre ma demande").get_attribute("href")
    assert link
    phone.goto(base + link)
    expect(phone).to_have_title("Client · Ma demande · Pilo")
    expect(phone.locator("h1")).to_have_text("Demande reçue")
    expect(phone.locator("body")).not_to_contain_text("Camille")
    expect(phone.locator("form")).to_have_count(0)

    page.goto(base + "/access")
    for candidate in ("411LY2090", client):
        page.locator("input[name=q]").fill(candidate)
        page.get_by_role("button", name="Rechercher").click()
        page.locator(f'a[href*="client={candidate}"]').click()
        if candidate != client:
            page.get_by_role("link", name="Changer de site").click()
    page.locator("select[name=machine]").select_option(machine)
    page.locator("[name=site_confirmed]").check()
    page.locator("[name=authorized]").check()
    click(page, "confirm_request")
    expect(page.locator(".detail")).to_contain_text("Lien envoyé")
    phone.reload()
    expect(phone.locator("h1")).to_have_text("Lien indisponible")

    def follow() -> None:
        private = page.locator('.detail a[href*="/demande/"]').get_attribute("href")
        assert private and private != link
        phone.goto(base + private)

    follow()
    if client == "411LY1704":
        phone.locator("button[name=goods][value=non]").click()
        click(phone, "request_price_code")
        page.reload()
        page.locator("summary", has_text="Gérer l’accès").click()
        click(page, "reissue_request")
        phone.reload()
        expect(phone.locator("h1")).to_have_text("Lien indisponible")
        follow()
        expect(phone.locator("input[name=code]")).to_have_count(0)
        click(phone, "request_price_code")
        click(phone, "request_price_code")
        page.reload()
        phone.locator("input[name=code]").fill(code(page, "Boîte de réception simulée"))
        click(phone, "accept_price")
    else:
        phone.locator("button[name=goods][value=oui]").click()
    phone.locator("button[name=slot]").first.click()
    expect(phone.locator("h1")).to_have_text("Rendez-vous confirmé")
    phone.get_by_role("link", name="Mon intervention").click()
    expect(phone.locator("main")).to_contain_text("Créneau prévu")
    page.reload()
    page.locator("summary", has_text="Gérer l’accès").click()
    click(page, "revoke_request")
    phone.reload()
    expect(phone.locator("h1")).to_have_text("Lien indisponible")


def set_clock(page: Page, when: str) -> None:
    page.locator(".clock summary").click()
    page.locator(".clock input[type=datetime-local]").fill(when)
    page.get_by_role("button", name="Avancer", exact=True).click()


def send_link(page: Page, base: str, scope: str) -> str:
    page.goto(base + "/?job=PLAN-2026-0031")
    page.locator("select[name=scope]").select_option(scope)
    click(page, "send")
    label = "Documents" if scope == "documents" else "Suivi seul"
    link = (
        page.locator(".row").filter(has_text="SMS simulé · " + label).locator("a").first
    )
    expect(link).to_be_visible()
    path = link.get_attribute("href")
    assert path
    return base + path


def visit(page: Page, base: str) -> None:
    page.goto(base + "/tech?job=PLAN-2026-0031")
    set_clock(page, "2026-12-04T15:10")
    for action in ("pickup", "depart", "arrive"):
        click(page, action)
    page.locator("a[href*='/field?job=']").first.click()


def decide(page: Page, phone: Page, action: str) -> None:
    phone.locator(
        f'form.stack:has(input[value="{action}"]) button[value=customer_code]'
    ).click()
    page.reload()
    if action in ("customer_revise_quote", "customer_dispute"):
        phone.locator("textarea[name=reason]").fill("Durée à vérifier")
    elif action == "customer_sign":
        phone.locator("input[name=signature]").fill("Client Morel")
    phone.locator("input[name=code]").fill(code(page, "Code à usage unique"))
    click(phone, action)


@pytest.mark.parametrize(
    ("decision", "result"),
    [
        ("customer_decline_quote", "Devis refusé."),
        ("customer_revise_quote", "Demande de révision transmise"),
        ("customer_sign", "Compte rendu signé."),
        ("customer_dispute", "Désaccord enregistré."),
    ],
)
def test_remote_decisions(
    page: Page, phone: Page, base: str, decision: str, result: str
) -> None:
    visit(page, base)
    click(page, "prepare_quote")
    docs = send_link(page, base, "documents")
    phone.goto(docs)
    expect(phone.locator("main")).to_contain_text("Mon devis")
    expect(phone.locator(".map, .van")).to_have_count(0)
    if decision.endswith("_quote"):
        if decision == "customer_revise_quote":
            click(phone, "customer_code")
            phone.locator("summary", has_text="Autre décision").click()
        decide(page, phone, decision)
    else:
        decide(page, phone, "customer_approve_quote")
        expect(phone.locator("main")).to_contain_text("Devis accepté.")
        page.goto(base + "/field?job=PLAN-2026-0031")
        click(page, "start_labor")
        set_clock(page, "2026-12-04T16:05")
        click(page, "end_labor")
        page.locator("input[name=tech_signature]").fill("Sébastien Fournier")
        click(page, "sign_technician")
        phone.goto(send_link(page, base, "tracking"))
        expect(phone.locator("main")).to_contain_text("Compte rendu à signer")
        expect(phone.locator("main")).not_to_contain_text("Mon devis")
        decide(page, phone, decision)
    expect(phone.locator("main")).to_contain_text(result)
    expect(phone.locator("button[value=customer_code]")).to_have_count(0)
    if decision == "customer_sign":
        phone.goto(docs)
        click(phone, "code")
        click(phone, "code")
        page.reload()
        phone.locator("input[name=code]").fill(code(page, "Rapport signé · Code"))
        with phone.expect_download() as download:
            click(phone, "download")
        assert download.value.suggested_filename == "rapport-PLAN-2026-0031.pdf"
        assert download.value.path().read_bytes().startswith(b"%PDF")


def test_absent_customer_rebooks(page: Page, phone: Page, base: str) -> None:
    visit(page, base)
    page.locator("summary", has_text="Client absent").click()
    page.locator("input[name=tech_signature]:visible").fill("Sébastien Fournier")
    click(page, "sign_technician")
    phone.goto(send_link(page, base, "tracking"))
    click(phone, "customer_code")
    phone.locator("summary", has_text="Changer de créneau").click()
    phone.locator("select[name=choice]").select_option(index=1)
    decide(page, phone, "customer_followup")
    expect(phone.locator("main")).to_contain_text("Visite confirmée le")
    expect(phone.locator("select[name=choice]")).to_have_count(0)


def test_tracking_link_renewal(page: Page, base: str) -> None:
    link = send_link(page, base, "tracking")
    set_clock(page, "2026-12-08T07:30")
    customer = page.context.new_page()
    customer.goto(link)
    expect(customer.locator("h1")).to_have_text("Lien indisponible")
    click(customer, "renew")
    expect(customer.locator("main")).to_contain_text("Demande de renouvellement reçue")
    page.reload()
    fresh_link = page.locator("a[href*='/suivi/']").first.get_attribute("href")
    assert fresh_link and base + fresh_link != link
    customer.goto(base + fresh_link)
    expect(customer.locator("main")).to_contain_text("Créneau prévu")


def test_switch_explicitly_authorized_sites(page, base, monkeypatch):
    import app

    original = app.fresh

    def multi_site():
        workspace = original()
        workspace["booking_rights"]["premium@example.invalid"].append("411LY1704")
        return workspace

    monkeypatch.setattr(app, "fresh", multi_site)
    page.goto(base + "/booking")
    page.locator("#contact").fill("premium@example.invalid")
    click(page, "send_code")
    verify(page)
    page.locator("form:has(input[value='411LY1886']) button").click()
    page.locator("#machine").select_option("EQ-275562")
    click(page, "clear_site")
    expect(page.locator("button[value=select_site]")).to_have_count(2)
    page.locator("form:has(input[value='411LY1704']) button").click()
    expect(page.locator("#machine option[value=EQ-275562]")).to_have_count(0)
    expect(page.locator("#machine option[value=EQ-272478]")).to_have_count(1)


def test_shared_contact_and_expired_contract(page: Page, base: str) -> None:
    page.goto(base + "/booking")
    page.locator("summary", has_text="Choisir un profil").click()
    page.get_by_role("button", name=re.compile("Contact partagé")).click()
    verify(page)
    expect(page.locator("input[name=site]")).to_have_count(1)
    expect(page.locator("input[name=site]")).to_have_value("CLI-10106")
    click(page, "reset")
    profile(page, "Contrat échu")
    page.locator("#machine").select_option("EQ-279388")
    page.locator("#symptom").select_option(label="Fuite ou flaque au sol")
    click(page, "describe")
    expect(page.locator(".booking")).to_contain_text("CT-LY-1398")
    expect(page.locator(".booking")).to_contain_text("Tarif hors contrat")
    expect(page.locator("button[value=book]")).to_have_count(0)


def test_late_urgent_request_has_no_tariff_action(page: Page, base: str) -> None:
    page.goto(base + "/booking")
    set_clock(page, "2026-12-01T18:00")
    profile(page, "Maison Morel")
    page.locator("#machine").select_option("EQ-272478")
    page.locator("#symptom").select_option(label="Ne refroidit plus")
    click(page, "describe")
    page.locator("input[name=goods_at_risk][value=oui]").check()
    click(page, "describe")
    expect(page.locator(".booking")).to_contain_text("Aucun créneau")
    expect(
        page.locator("button[value=book], button[value=request_price_code]")
    ).to_have_count(0)
