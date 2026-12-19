"""Language belongs to each HTTP request, including shared links."""

import ast
from pathlib import Path
from string import Formatter

import pytest
from jinja2 import nodes

import booking
import finance
import i18n
import planning
from app import MOREL, app
from messages import Alert
from test_app import post, state

EN = {"Accept-Language": "en-GB,en;q=0.9,fr;q=0.5"}


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("", "fr"),
        ("de-DE,es,*;q=0.1", "fr"),
        ("en;q=0", "fr"),
        ("en;q=0.3,fr-CA;q=0.8", "fr"),
        ("es,en-AU;q=0.9,fr;q=0.7", "en"),
        ("en-US,fr", "en"),
        ("fr-FR,en-US", "fr"),
    ],
)
def test_browser_preference(header, expected):
    response = app.test_client().get("/booking", headers={"Accept-Language": header})
    assert response.status_code == 200
    assert response.headers["Content-Language"] == expected
    assert "Accept-Language" in response.vary
    assert f'<html lang="{expected}">' in response.text
    title = "Book an appointment" if expected == "en" else "Prendre rendez-vous"
    assert f"<h1>{title}</h1>" in response.text


def test_language_is_not_shared_with_tracking_recipient():
    staff = app.test_client()
    staff.get("/")
    post(staff, "clock", when="2026-12-04T15:10")
    post(staff, "pickup")
    post(staff, "send", scope="tracking")
    workspace = state(staff)
    version = workspace["version"]
    path = "/suivi/" + workspace["links"][MOREL + ":tracking"]["token"]
    phone = app.test_client()
    page = phone.get(path, headers=EN).text
    assert "Estimated arrival" in page and "15:36 – 15:46" in page
    assert "Request a change" in page and MOREL in page
    assert "Arrivée estimée" in phone.get(path).text
    assert "15 h 36 – 15 h 46" in staff.get("/?job=" + MOREL).text
    assert state(staff)["version"] == version
    post(staff, "reset_replay")
    expired = phone.get(path, headers=EN)
    assert expired.status_code == 410 and "Link unavailable" in expired.text


def test_locale_changes_do_not_leak_through_cached_templates():
    client = app.test_client()
    path = "/office?queue=billing"
    for headers, amount in [(EN, "€69.00"), ({}, "69,00 €"), (EN, "€69.00")]:
        assert amount in client.get(path, headers=headers).text


def placeholders(message: str) -> set[str]:
    return {field for _, field, _, _ in Formatter().parse(message) if field is not None}


def test_catalog_covers_static_copy_and_preserves_fields():
    messages = set(i18n.REPORT_MESSAGES.values())
    messages.update(label for _, label in booking.REASONS)
    messages.update(label for label, _ in booking.SYMPTOM_RULES)
    messages.update(planning.COLUMNS.values())
    messages.update(planning.KINDS.values())
    messages.update(finance.INVOICE_STATES.values())
    for template in Path("templates").glob("*.html"):
        tree = app.jinja_env.parse(template.read_text(encoding="utf-8"))
        for call in tree.find_all(nodes.Call):
            if (
                isinstance(call.node, nodes.Name)
                and call.node.name == "_"
                and isinstance(call.args[0], nodes.Const)
            ):
                source = call.args[0].value
                assert placeholders(source) == {kw.key for kw in call.kwargs}, source
                messages.add(source)
    assert not messages.difference(i18n.ENGLISH)
    for source, translation in i18n.ENGLISH.items():
        assert translation.strip()
        assert placeholders(source) == placeholders(translation), source


def test_alert_templates_have_translations_and_matching_fields():
    for path in Path(".").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                continue
            if call.func.id == "Alert":
                source = ast.literal_eval(call.args[0])
                assert source in i18n.ENGLISH
                assert placeholders(source) == {kw.arg for kw in call.keywords}, source


def test_localized_filters_and_validation():
    client = app.test_client()
    board = client.get("/?kind=depannage", headers=EN).text
    assert "Remove filter Visit type · Repair" in board
    assert 'value="depannage" selected>Repair</option>' in board
    assert "Search" in board and "Clear filters" in board
    search = client.get("/finance?etat=overdue", headers=EN).text
    assert "Payment or overdue status" in search and "Days overdue" in search
    post(client, "send_code", "/booking", contact="invalid")
    assert (
        "Enter a valid mobile number or email address."
        in client.get("/booking", headers=EN).text
    )


def test_confirmed_trip_is_distinct_from_technician_experience():
    reason = (
        "Technicien frigoriste · confirmé · Arrivée estimée 13 h 10 après PLAN-2026-0031"
        " · trajet confirmé 22 min + 5 min de retrait."
    )
    assert i18n.candidate_reason(reason) == (
        "Refrigeration technician · experienced · Estimated arrival 13:10 after PLAN-2026-0031"
        " · confirmed travel 22 min + 5 min for pickup."
    )


def test_replay_alerts_keep_original_notes_and_localize_only_labels():
    client = app.test_client()
    client.get("/")
    note = "Client · {job} · <test>"
    workspace = state(client)
    workspace["alerts"]["change"] = Alert(
        "{job} · {label} · {reason}",
        job=MOREL,
        label="Demander un changement",
        reason=note,
    )
    post(client, "supply", job="PLAN-2026-0009")
    original = state(client)["alerts"].copy()
    english = client.get("/", headers=EN).text
    assert "Request a change · Client · {job} · &lt;test&gt;" in english
    assert "approve purchasing one unit at €" in english
    assert (
        "Demander un changement · Client · {job} · &lt;test&gt;" in client.get("/").text
    )
    assert state(client)["alerts"] == original
