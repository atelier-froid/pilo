"""Replay invariants that plain JSON conversion would lose."""

from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

import access
import tracking
from messages import Alert
from replay_codec import dumps, loads
from test_field_acceptance import LYON, act, arrive


def test_tracking_revocation_and_quote_changes_after_reload() -> None:
    state = arrive(LYON)
    act(state, "prepare_quote")
    key = LYON + ":tracking"
    tracking.issue(
        state, state["jobs"][LYON], "tracking", "lyon@example.invalid", "Suivi"
    )
    state["booking_requests"] = {
        "request": {
            "type": "inconnue",
            "reference": "request",
            "booking": {"booked_planif_id": LYON},
            "tracking": state["links"][key],
        }
    }

    restored = loads(dumps(state))
    assert restored == state
    quote = restored["quotes"][f"DEV-{LYON}"]
    assert quote["lines"] is quote["versions"][-1]["lines"]
    act(restored, "approve_quote", code=quote["code"])
    assert quote["status"] == "approved"
    access.handle(restored, {"action": "revoke_request", "job": "request"})
    assert key not in restored["links"]
    assert key in state["links"]


def test_typed_values_key_order_and_aliases() -> None:
    sent = {1, 3}
    events = [(datetime(2026, 12, 1, 7, 30, 0, 123), timedelta(microseconds=-1))]
    alert = Alert(
        "{job} · {ref} · Vérifier le transfert ou autoriser l’achat de 1 unité à {price} HT. Délai fournisseur inconnu.",
        job=LYON, ref="Pièce {test}", price=12345,
    )
    state = {
        "events": events,
        (LYON, date(2026, 12, 1)): sent,
        "1": ["ref", 0],
        1: Decimal("123.4500"),
        "aliases": [events, sent, sent.copy()],
        "alert": alert,
    }
    restored = loads(dumps(state))
    assert restored == state
    assert list(restored) == list(state)
    assert str(restored[1]) == "123.4500"
    assert restored["aliases"][0] is restored["events"]
    assert restored["aliases"][1] is restored[LYON, date(2026, 12, 1)]
    assert restored["aliases"][2] is not restored["aliases"][1]
    message = restored["alert"]
    assert isinstance(message, Alert)
    assert message.template == alert.template
    assert message.fields == alert.fields
    assert message.price == alert.price


def test_unknown_types_and_invalid_references_are_rejected() -> None:
    with pytest.raises(TypeError):
        dumps({"unexpected": object()})
    for payload in (
        '["pilo-2",["dict",[]]]',
        '["pilo-1",["list",[]]]',
        '["pilo-1",["dict",[["x",["ref",-1]]]]]',
        '["pilo-1",["dict",[["x",["unknown",{}]]]]]',
    ):
        with pytest.raises(ValueError):
            loads(payload)


def test_set_order_does_not_trigger_a_write() -> None:
    items = [1, 33, 65, "Paris", "Lyon", (LYON, 3)]
    payload = dumps({"items": set(items)})
    items.reverse()
    assert dumps({"items": set(items)}) == payload
    assert dumps(loads(payload)) == payload
