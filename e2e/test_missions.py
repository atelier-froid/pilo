"""Navigate Terrain from a specific planning visit on a technician's phone."""

from playwright.sync_api import expect


def test_terrain_filters_and_returns_to_the_same_day(phone, base):
    phone.goto(base + "/?job=PLAN-2026-0009")
    phone.get_by_role("button", name="Menu", exact=True).click()
    phone.get_by_role("link", name="Terrain").click()
    expect(phone.get_by_role("heading", name="Mes missions")).to_be_visible()
    expect(phone.locator(".mission")).to_have_count(2)
    expect(phone.locator(".featured")).to_contain_text("Supérette Express")
    phone.locator(".featured").click()
    expect(phone.get_by_role("heading", level=1)).to_contain_text("Supérette Express")
    phone.get_by_role("link", name="Mes missions").click()
    phone.get_by_label("Technicien de démonstration").select_option("E054")
    phone.get_by_label("Date", exact=True).select_option("2026-12-04")
    phone.get_by_role("button", name="Afficher").click()
    expect(phone.locator(".missions")).to_contain_text("Aucune mission attribuée")
    phone.get_by_label("Date", exact=True).select_option("2026-12-05")
    phone.get_by_role("button", name="Afficher").click()
    expect(phone.locator(".featured")).to_contain_text("PLAN-2026-0173")
    phone.locator(".mission", has_text="PLAN-2026-0009").click()
    expect(phone.locator(".phone button")).to_have_count(0)
    phone.get_by_role("link", name="Mes missions").click()
    expect(phone.get_by_label("Technicien de démonstration")).to_have_value("E054")
    expect(phone.get_by_label("Date", exact=True)).to_have_value("2026-12-05")
