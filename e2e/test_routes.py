"""The local basemap and the customer-visible portion of a trip."""

from playwright.sync_api import expect

from e2e.flows import open_morel_mission


def test_depot_previous_and_unresolved(page, base):
    page.goto(base + "/?job=PLAN-2026-0008")
    expect(page.locator("figcaption")).to_contain_text("Gennevilliers → Paris 15e")
    expect(page.locator("figcaption")).to_contain_text("16,6 km · ≈ 37 min")
    paris = page.locator(".map polyline").first.get_attribute("points")
    expect(page.locator(".map image")).to_have_attribute("href", "/static/paris.webp")
    page.goto(base + "/")
    page.locator("#card-PLAN-2026-0031").click()
    expect(page.locator(".map image")).to_have_attribute("href", "/static/lyon.webp")
    expect(page.locator("figcaption")).to_contain_text("6,0 km · ≈ 20 min")
    assert page.locator(".map polyline").first.get_attribute("points") != paris
    page.goto(base + "/?job=PLAN-2026-0082")
    expect(page.locator(".map")).to_have_count(0)


def test_phone_sharing_omits_start_and_expires(page, phone, base):
    page.goto(base + "/")
    page.locator("#card-PLAN-2026-0031").click()
    page.locator("button[value=send]").click()
    phone.goto(base + page.locator("a[href*='/suivi/']").first.get_attribute("href"))
    expect(phone.locator(".map")).to_have_count(0)
    open_morel_mission(page, base)
    page.locator("button[value=pickup]").click()
    page.locator("button[value=depart]").first.click()
    expect(phone.locator(".marker")).to_be_visible()
    assert "Lyon 7e" not in phone.content()
    assert (
        page.locator(".map polyline").first.get_attribute("points")
        not in phone.content()
    )
    assert page.locator(".marker path").first.get_attribute("d") == phone.locator(
        ".marker path"
    ).first.get_attribute("d")
    page.locator(".clock summary").click()
    form = page.locator(".clock form:has(input[type=datetime-local])")
    form.locator("input[name=when]").fill("2026-12-01T07:32")
    form.locator("button[value=clock]").click()
    expect(phone.locator(".map")).to_have_count(0)
    expect(page.locator(".marker")).to_have_count(0)


def test_same_district_uses_area_without_a_made_up_route(page, phone, base):
    page.goto(base + "/?job=PLAN-2026-0184")
    page.locator("button[value=send]").click()
    phone.goto(base + page.locator("a[href*='/suivi/']").first.get_attribute("href"))
    page.goto(base + "/tech?job=PLAN-2026-0184")
    page.locator("button[value=depart]").first.click()
    expect(phone.locator(".marker")).to_be_visible()
    expect(phone.locator("figcaption")).to_contain_text("Position simulée à 07 h 30")
    expect(phone.locator("figcaption")).to_contain_text("secteur approximatif")
    expect(phone.locator("polyline")).to_have_count(0)
    page.locator("button[value=arrive]").click()
    expect(phone.locator(".map")).to_have_count(0)
