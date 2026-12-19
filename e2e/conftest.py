"""Exercise the real Flask workspace in a clean browser context per journey."""

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from playwright.sync_api import Browser, Page, sync_playwright
from werkzeug.serving import make_server

from app import app

_seen: set[str] = set()
_used: set[str] = set()


@pytest.fixture(scope="session")
def base() -> Iterator[str]:
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.getenv("PILO_BROWSER", "chrome"))
        yield browser
        browser.close()


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    with guest(browser) as tab:
        yield tab


@pytest.fixture
def phone(browser: Browser) -> Iterator[Page]:
    with guest(browser) as tab:
        tab.set_viewport_size({"width": 390, "height": 844})
        yield tab


@contextmanager
def guest(browser: Browser, locale: str = "fr-FR") -> Iterator[Page]:
    context = browser.new_context(
        viewport={"width": 1366, "height": 920}, locale=locale
    )
    errors: list[str] = []
    context.on("weberror", lambda error: errors.append(str(error.error)))
    context.on(
        "response",
        lambda r: (
            errors.append(f"{r.status} {r.request.resource_type}")
            if r.status >= 500
            else None
        ),
    )

    def log(message):
        if message.text.startswith("pilo:seen:"):
            _seen.update(message.text[10:].split())
        if message.text.startswith("pilo:used:"):
            _used.add(message.text[10:])

    context.on("console", log)
    context.add_init_script("""
        document.addEventListener('DOMContentLoaded', () => {
          const actions = Array.from(document.querySelectorAll('button[name=action]'), b => b.value)
          console.debug('pilo:seen:' + actions.join(' '))
        })
        document.addEventListener('submit', event => {
          const button = event.submitter
          if (button?.name === 'action') console.debug('pilo:used:' + button.value)
        }, true)
    """)
    context.set_default_timeout(6500)
    try:
        yield context.new_page()
    finally:
        context.close()
    assert not errors, errors


def pytest_terminal_summary(terminalreporter):
    if _seen:
        terminalreporter.write_line(
            f"Form actions attempted: {len(_used)}. Encountered but untried: {', '.join(sorted(_seen - _used)) or 'none'}"
        )
