"""The browser locale changes the labels but keeps canonical booking values."""

from playwright.sync_api import Browser, expect

from .conftest import guest
from .flows import advance, sign_morel
from .test_clients import click, code


def test_english_booking(browser: Browser, base: str) -> None:
    with guest(browser, locale="en-US") as page:
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(base + "/booking")
        expect(page.locator("html")).to_have_attribute("lang", "en")
        page.get_by_label("Mobile number or email").fill("premium@example.invalid")
        click(page, "send_code")
        page.get_by_label("Verification code").fill(code(page, "Simulated inbox"))
        click(page, "verify_code")
        click(page, "select_site")
        page.locator("#machine").select_option("EQ-275562")
        page.locator("#symptom").select_option(label="No longer makes ice")
        expect(page.locator("#symptom")).to_have_value("Ne fait plus de glaçons")
        click(page, "describe")
        page.get_by_role("radio", name="Yes").check()
        click(page, "describe")
        expect(page.locator(".booking")).to_contain_text("Tuesday 1 December 2026")
        page.locator("input[name=slot]").first.check()
        click(page, "book")
        expect(page.locator(".booking")).to_contain_text("Visit confirmed")
        page.get_by_role("link", name="My visit").click()
        expect(page.locator("main")).to_contain_text("Scheduled slot")


def test_english_field_report(browser: Browser, base: str) -> None:
    with guest(browser, locale="en-GB") as page:
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(base)
        page.get_by_role("button", name="Filters").click()
        page.get_by_label("Visit type").select_option(label="Repair")
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.goto(base + "/tech")
        expect(page.locator("nav a[aria-current=page] strong")).to_have_text("Technician")
        expect(page.locator("nav a[aria-current=page] small")).to_have_text("Field")
        expect(page.get_by_role("heading", level=1)).to_have_text("My assignments")
        expect(page.get_by_label("Date", exact=True)).to_contain_text("Friday 4 December")
        page.locator(".mission", has_text="Maison Morel").click()
        page.get_by_role("button", name="Confirm pickup").click()
        page.get_by_role("button", name="Set off without location sharing").click()
        page.get_by_role("button", name="On site").click()
        page.get_by_role("link", name="Service report").click()
        click(page, "start_labor")
        advance(page, "2026-12-01T08:30")
        click(page, "end_labor")
        sign = page.locator("button[value=sign_technician]")
        page.get_by_role("radio", name="Customer absent").check()
        expect(sign).to_have_text("Sign attempted visit")
        page.get_by_role("radio", name="Resolved").check()
        expect(sign).to_have_text("Sign and request signature")
        page.locator("[name=note]").fill("Test {label}")
        page.context.set_offline(True)
        try:
            click(page, "save_offline")
            page.locator("#pending summary").click()
            expect(page.locator("#pending dl")).to_contain_text("Resolved")
            expect(page.locator("#pending dl")).to_contain_text("Test {label}")
            page.locator("#discard-draft").click()
        finally:
            page.context.set_offline(False)


def test_english_price_breakdown(browser: Browser, base: str) -> None:
    with guest(browser, locale="en-GB") as page:
        sign_morel(page, base)
        page.locator('a[href*="/finance?focus=BRO"]').click()
        click(page, "approve_draft")
        page.set_viewport_size({"width": 320, "height": 780})
        preview = page.get_by_role("region", name="Price breakdown")
        expect(preview).to_contain_text("1 × €271.22")
        expect(preview).to_contain_text("2 × €43.00 per half hour")
        expect(preview).to_contain_text("VAT (20%)")
        expect(preview.locator("dd")).to_have_text(
            ["€271.22", "€86.00", "€0.00", "€357.22", "€71.44", "€428.66"]
        )
        assert page.evaluate("document.documentElement.scrollWidth") <= 320
