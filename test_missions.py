"""Technician list and direct entry points share the same replay assignments."""

from datetime import datetime

import missions
from app import MOREL, app, directory, fresh, guests, staff

FIRST = "PLAN-2026-0048"


def test_order_follows_the_replay_clock_and_in_progress_work():
    s = fresh()

    def view(**args):
        return missions.context(s, args, staff, directory())

    first, morel = s["jobs"][FIRST], s["jobs"][MOREL]
    assert view()["lead"] == first
    assert view()["groups"] == {"2026-12-04": [morel]}
    s["now"] = datetime(2026, 12, 4, 15, 30)
    assert view()["lead"] == morel
    first["phase"] = "arrived"
    assert view()["lead"] == first
    first["phase"] = "signed"
    morel["phase"] = "cancelled"
    assert view()["lead"] is None
    assert view()["groups"] == {"2026-12-04": [first, morel]}
    assert view()["statuses"] == {FIRST: "Rapport signé", MOREL: "Annulée"}


def test_missing_slots_do_not_displace_or_break_scheduled_visits():
    s = fresh()
    job = s["jobs"][FIRST]
    job["creneau_prevu"] = None
    job["phase"] = "arrived"
    result = missions.context(s, {}, staff, directory())
    assert result["lead"] == s["jobs"][MOREL]
    assert result["groups"]["2026-12-04"] == [job]
    s["now"] = datetime(2026, 12, 5)
    job["date_prevue"] = None
    result = missions.context(s, {}, staff, directory())
    assert result["lead"] is None
    assert list(result["groups"]) == ["2026-12-04", ""]
    assert result["groups"][""] == [job]
    day = missions.context(s, {"day": "2026-12-04"}, staff, directory())
    assert day["groups"] == {"2026-12-04": [s["jobs"][MOREL]]}


def test_only_current_assignments_are_listed_and_actionable():
    browser = app.test_client()
    page = browser.get("/tech").text
    assert "Mes missions" in page
    assert page.index("Supérette Express Nord 5") < page.index("Maison Morel Nord 54")
    with browser.session_transaction() as session:
        jobs = guests[session["guest"]]["jobs"]
    jobs[MOREL].update(technicien="E054", accepted_by="E054")
    jobs[FIRST].update(technicien="", capacity_tech="E099")
    assert "Aucune mission attribuée" in browser.get("/tech?tech=E099").text
    assert "Maison Morel Nord 54" in browser.get("/tech?tech=E054").text
    for path in (f"/tech?job={MOREL}&tech=E099", f"/tech?job={FIRST}"):
        assert 'value="pickup"' not in browser.get(path).text
    assert 'value="pickup"' in browser.get("/tech?job=" + MOREL).text
    assert browser.get("/tech?job=absent").status_code == 404


def test_grouping_keeps_every_assigned_visit_once():
    s = fresh()
    result = missions.context(s, {"tech": "E085"}, staff, directory())
    groups = result["groups"]
    assert len(groups) > 1 and list(groups) == sorted(groups)
    assigned = [result["lead"]] + [j for group in groups.values() for j in group]
    assert assigned == [j for j in s["jobs"].values() if j["technicien"] == "E085"]
