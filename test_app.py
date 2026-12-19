"""Exercise the same HTTP surface used by a judge and a second phone."""

import pytest

from app import MOREL, app, guests, money


@pytest.fixture()
def browser():
    app.config["TESTING"] = True
    client = app.test_client()
    assert client.get("/").status_code == 200
    return client


def state(client):
    with client.session_transaction() as session:
        return guests[session["guest"]]


def post(client, action, path="/", **data):
    s = state(client)
    return client.post(
        path,
        data={
            "guard": s["guard"],
            "version": s["version"],
            "action": action,
            "job": MOREL,
            "tech": "E099",
        }
        | data,
    )


def test_replay(browser):
    assert "Maison Morel" in browser.get("/tech").text
    post(browser, "clock", when="2026-12-04T15:10")
    post(browser, "pickup")
    post(browser, "send", scope="tracking")
    token = state(browser)["links"][MOREL + ":tracking"]["token"]
    url = "/suivi/" + token
    phone = app.test_client()
    assert browser.get("/qr/" + token).mimetype == "image/png"
    assert phone.get("/qr/" + token).status_code == 404
    assert "15 h 30" in phone.get(url).text
    post(browser, "delay", minutes=15)
    page = phone.get(url).text
    assert "15 h 45" in page and "PLAN-2026-0048" not in page
    assert "15 h 45" in browser.get("/").text
    assert not state(phone)["links"]
    assert phone.post(url, data={"action": "accept"}).status_code == 403
    post(browser, "depart", location="simulated")
    assert 'class="marker"' in phone.get(url).text
    post(browser, "arrive")
    assert 'class="marker"' not in phone.get(url).text
    post(browser, "reset_replay")
    assert phone.get(url).status_code == 410


def test_links_and_retries(browser):
    first = state(browser)
    assert browser.post("/", data={"action": "reset_replay"}).status_code == 403
    post(browser, "send", scope="tracking")
    assert (
        browser.post(
            "/", data={"guard": first["guard"], "version": 0, "action": "reset_replay"}
        ).status_code
        == 409
    )
    url = "/suivi/" + state(browser)["links"][MOREL + ":tracking"]["token"]
    post(browser, "clock", when="2026-12-08T07:30")
    assert browser.get(url).status_code == 410
    browser.post(url, data={"action": "renew"})
    new = "/suivi/" + state(browser)["links"][MOREL + ":tracking"]["token"]
    assert browser.get(new).status_code == 200 and browser.get(url).status_code == 410
    post(browser, "revoke", scope="tracking")
    assert browser.get(new).status_code == 410


def test_landline(browser):
    jid = "PLAN-2026-0081"
    post(browser, "send", job=jid, scope="tracking")
    assert (
        not state(browser)["outbox"] and "callback:" + jid in state(browser)["alerts"]
    )
    post(
        browser, "send", job=jid, scope="tracking", mobile="0612345678", verified="yes"
    )
    assert len(state(browser)["outbox"]) == 1
    assert money(193592189) == "1 935 921,89 €"


def test_premium_guest(browser):
    def send(action, **fields):
        response = post(browser, action, path="/booking", **fields)
        assert response.status_code == 302
        return browser.get(response.location).text

    assert "Premium" in browser.get("/booking").text
    page = send("send_code", contact="premium@example.invalid")
    assert "EQ-275562" not in page
    page = send("verify_code", code=state(browser)["booking"]["code"])
    assert "Choisir ce site" in page
    page = send("select_site", site="411LY1886")
    assert "EQ-275562" in page
    need = {
        "reason": "depannage",
        "machine": "EQ-275562",
        "symptom": "Ne fait plus de glaçons",
    }
    assert "marchandise" in send("describe", **need)
    page = send("describe", **need, goods_at_risk="oui")
    assert "08:00-10:00" in page and "P1" not in page
    page = send("book", slot="08:00-10:00", date="2026-12-01")
    s = state(browser)
    assert "Mon intervention" in page
    assert len(s["jobs"]) == 191
    assert browser.get("/?job=" + s["booked"]).status_code == 200
    token = s["links"][s["booked"] + ":tracking"]["token"]
    phone = app.test_client()
    assert "Vos sites" not in phone.get("/suivi/" + token).text
    assert "EQ-275562" not in phone.get("/booking").text
    send("reset")
    assert len(state(browser)["jobs"]) == 191
