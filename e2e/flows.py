"""Shared actions for the Lyon demo, using visible controls only."""

import re

from playwright.sync_api import Page, expect


def advance(page: Page, when: str) -> None:
    page.locator(".clock summary").click()
    page.locator(".clock input[type=datetime-local]").fill(when)
    page.locator(".clock form.stack button").click()
    expect(page.locator(".clock summary")).to_contain_text(when[-5:])


def morel(page: Page, base: str) -> None:
    page.goto(base + "/")
    page.locator(".clock summary").click()
    page.get_by_role(
        "button", name=re.compile("Passer au 4 déc|Jump to 4 Dec")
    ).first.click()
    expect(page.locator(".clock summary")).to_contain_text("15:10")


def open_morel_mission(page: Page, base: str) -> None:
    page.goto(base + "/tech")
    page.get_by_role("link", name=re.compile("Maison Morel")).click()
    expect(page.get_by_role("heading", level=1)).to_contain_text("Maison Morel")


def finish_visit(page: Page) -> None:
    page.locator("a[href*='/field?job=']").first.click()
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator("button[value=prepare_quote]").first.click()
    match = re.search(
        r"(?:SMS acheteur simulé|Simulated buyer text) · (\d+)",
        page.locator("body").inner_text(),
    )
    assert match
    page.locator("input[name=code]").fill(match[1])
    page.locator("button[value=approve_quote]").click()
    page.locator("button[value=start_labor]").click()
    advance(page, "2026-12-04T16:05")
    page.locator("button[value=end_labor]").click()
    page.locator("input[name=tech_signature]").fill("Sébastien Fournier")
    page.locator("button[value=sign_technician]").click()
    page.locator("input[name=customer_signature]").fill("Client Morel")
    page.locator("button[value=sign_customer]").click()
    expect(page.locator("a[href*='/finance?focus=BRO']")).to_be_visible()


def sign_morel(page: Page, base: str) -> None:
    morel(page, base)
    open_morel_mission(page, base)
    for action in ("pickup", "depart", "arrive"):
        page.locator(f"button[value={action}]").first.click()
    finish_visit(page)
    page.set_viewport_size({"width": 1366, "height": 920})
