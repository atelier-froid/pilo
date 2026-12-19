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
    assert "Maison Morel" in browser.get("/tech?job=" + MOREL).text
    post(browser, "clock", when="2026-12-04T15:10")
    post(browser, "pickup")
    post(browser, "send", scope="tracking")
    token = state(browser)["links"][MOREL + ":tracking"]["token"]
    url = "/suivi/" + token
    phone = app.test_client()
    assert browser.get("/qr/" + token).mimetype == "image/png"
    assert phone.get("/qr/" + token).status_code == 404
    assert "15 h 36 – 15 h 46" in phone.get(url).text
    post(browser, "delay", minutes=15)
    page = phone.get(url).text
    assert "15 h 51 – 16 h 01" in page and "PLAN-2026-0048" not in page
    assert "15 h 51 – 16 h 01" in browser.get("/?job=" + MOREL).text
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


@pytest.mark.parametrize("reason", ["documents", "revoked", "expired"])
def test_departure_requires_current_tracking_recipient(browser, reason):
    post(browser, "send", scope="documents")
    if reason != "documents":
        post(browser, "send", scope="tracking")
        if reason == "revoked":
            post(browser, "revoke", scope="tracking")
        else:
            post(browser, "clock", when="2026-12-08T07:30")
    sent = dict(state(browser)["outbox"])
    post(browser, "pickup")
    post(browser, "depart", location="manual")
    s = state(browser)
    assert s["jobs"][MOREL]["phase"] == "driving"
    assert s["outbox"] == sent
    assert "callback:" + MOREL in s["alerts"]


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
    jid = s["booked"]
    assert list(s["outbox"]) == [jid + ":tracking"]
    assert s["outbox"][jid + ":tracking"].startswith("E-mail simulé")
    assert "premium@example.invalid" not in str(s["outbox"])
    tech = s["jobs"][jid]["offer"]["techs"][0]
    post(browser, "accept", job=jid, tech=tech)
    post(browser, "depart", job=jid, tech=tech, location="manual")
    messages = state(browser)["outbox"]
    assert list(messages) == [jid + ":tracking", jid + ":depart"]
    assert messages[jid + ":depart"].startswith("E-mail simulé")
    assert len(s["jobs"]) == 191
    assert browser.get("/?job=" + s["booked"]).status_code == 200
    token = s["links"][s["booked"] + ":tracking"]["token"]
    phone = app.test_client()
    assert "Vos sites" not in phone.get("/suivi/" + token).text
    assert "EQ-275562" not in phone.get("/booking").text
    send("reset")
    assert len(state(browser)["jobs"]) == 191


def test_approved_work_reaches_lyon_batch_and_private_invoice(browser):
    post(browser, "clock", when="2026-12-04T15:10")
    post(browser, "pickup")
    post(browser, "depart", location="manual")
    post(browser, "arrive")
    path = "/field?job=" + MOREL
    post(browser, "prepare_quote", path)
    post(browser, "send", scope="documents")
    key = MOREL + ":documents"
    phone = app.test_client()
    url = "/suivi/" + state(browser)["links"][key]["token"]
    assert "Mon devis" in phone.get(url).text

    def decide(action, **data):
        return phone.post(url, data={"action": action, **data})

    assert decide("customer_code", target="customer_approve_quote").status_code == 302
    buyer_code = state(browser)["inbox"][key][-6:]
    assert decide("customer_approve_quote", code=buyer_code).status_code == 302
    post(browser, "start_labor", path)
    post(browser, "clock", when="2026-12-04T16:05")
    post(browser, "end_labor", path)
    post(
        browser,
        "sign_technician",
        path,
        tech_signature="Sébastien",
        **{"qty_REGUL-KAL-100": "1"},
    )
    post(browser, "sign_customer", path, customer_signature="Morel")
    draft_id = "BRO-" + MOREL
    assert state(browser)["drafts"][draft_id]["status"] == "ready"
    for action in ("approve_batch", "approve_batch", "send_batch", "send_batch"):
        post(browser, action, "/finance", branch="Lyon")
    end = state(browser)
    draft = end["drafts"][draft_id]
    assert draft["status"] == "sent" and draft["total"] == 35722
    assert [k for k in end["outbox"] if k.startswith("invoice:")] == [
        "invoice:" + draft["number"]
    ]
    assert "Facture · PDF" in phone.get(url).text
    assert decide("code", document="invoice").status_code == 302
    code = state(browser)["inbox"][key][-6:]
    pdf = decide("download", document="invoice", code=code)
    assert pdf.mimetype == "application/pdf" and pdf.data.startswith(b"%PDF")
    assert decide("download", document="invoice", code=code).mimetype == "text/html"
