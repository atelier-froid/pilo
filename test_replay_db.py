"""Run against a disposable PostgreSQL database selected by PILO_TEST_DSN."""

import os
from concurrent.futures import ThreadPoolExecutor
from secrets import token_urlsafe

import pytest

import app
from replay_db import ReplayDB


@pytest.fixture()
def store():
    dsn = os.environ.get("PILO_TEST_DSN")
    if not dsn:
        pytest.skip("Set PILO_TEST_DSN to run PostgreSQL integration tests")
    return ReplayDB(dsn)


def test_persistent_replay(monkeypatch, store):
    monkeypatch.setattr(app, "database", store)
    monkeypatch.setitem(app.app.config, "SECRET_KEY", store.secret)
    office = app.app.test_client()
    customer = app.app.test_client()
    health = office.get("/healthz").get_json()
    assert health and health["storage"] == "postgresql"
    assert office.get("/tech").status_code == 200
    with office.session_transaction() as session:
        key = session["guest"]
    with store.open(key, None) as states:
        form = {
            "guard": states[key]["guard"],
            "version": 0,
            "job": app.MOREL,
            "action": "send",
            "scope": "tracking",
        }
    assert office.post("/", data=form).status_code == 302
    with store.open(key, None) as states:
        token = states[key]["links"][app.MOREL + ":tracking"]["token"]
    restarted = ReplayDB(store.dsn)
    monkeypatch.setattr(app, "database", restarted)
    monkeypatch.setitem(app.app.config, "SECRET_KEY", restarted.secret)
    assert office.get("/version/workspace").text == "1"
    assert office.post("/", data=form).status_code == 409
    assert customer.get("/suivi/" + token).status_code == 200
    assert customer.get("/version/" + token).text == "1"
    assert customer.get("/qr/" + token).status_code == 404
    assert (
        office.post(
            "/", data=form | {"action": "reset_replay", "version": 1}
        ).status_code
        == 302
    )
    assert customer.get("/suivi/" + token).status_code == 410
    assert customer.get("/version/" + token).text == "expired"


def test_missing_guest_is_never_reused(monkeypatch, store):
    monkeypatch.setattr(app, "database", store)
    missing = token_urlsafe()

    def first_visit(_):
        with app.app.test_request_context():
            app.session["guest"] = missing
            with app.replays() as states:
                app.guest(states)
                return app.session["guest"]

    with ThreadPoolExecutor(max_workers=2) as executor:
        keys = list(executor.map(first_visit, range(2)))
    assert missing not in keys and len(set(keys)) == 2
    for key in keys:
        assert store.version(key, "workspace") == "0"
        with store.open(key, None) as states:
            del states[key]


def test_concurrent_updates_and_rollback(store):
    key = token_urlsafe()
    with store.open(key, None) as states:
        states[key] = app.fresh()

    def increment(_):
        with store.open(key, None) as locked:
            locked[key]["version"] += 1

    with ThreadPoolExecutor(max_workers=4) as executor:
        list(executor.map(increment, range(8)))
    with pytest.raises(ValueError), store.open(key, None) as locked:
        locked[key]["version"] = 99
        raise ValueError("Cancel")
    assert store.version(key, "workspace") == "8"
    with store.open(key, None) as states:
        del states[key]
