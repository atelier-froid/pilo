"""Verify first acceptance and route constraints on the Paris/Lyon replay."""

from datetime import datetime, timedelta

import pytest

import dispatch
import operations
from app import app, guests
from test_booking_acceptance import ICE, describe, reserve, visit


def test_blocking_fault_only_reaches_senior_refrigeration_first() -> None:
    state = visit()
    job = reserve(state, describe(state, **ICE, goods_at_risk="oui"))
    assert not job["technicien"] and not operations.info(state, job)["ready"]
    assert operations.info(state, job)["difficult"]
    assert set(job["offer"]["techs"]) == {"E093", "E094"}
    eligible = {c["tech"] for c in dispatch.candidates(state, job)}
    assert "E092" in eligible
    with pytest.raises(ValueError):
        operations.handle(state, {"job": job["planif_id"], "action": "accept", "tech": "E092"})
    state["now"] += timedelta(minutes=2)
    operations.tick(state)
    assert job["offer"]["circle"] == 2 and set(job["offer"]["techs"]) == eligible
    state["now"] += timedelta(minutes=3)
    operations.tick(state)
    assert not job.get("offer") and f"offer:{job['planif_id']}" in state["alerts"]
    assert job["deadline"] == datetime(2026, 12, 1, 11, 30)


def test_simultaneous_acceptance_keeps_one_assignment_and_one_unit() -> None:
    client = app.test_client()
    client.get("/")
    with client.session_transaction() as session:
        key = session["guest"]
    state = guests[key]
    jid = "PLAN-2026-0031"
    job = state["jobs"][jid]
    operations.propose(state, job)
    first, second = job["offer"]["techs"][:2]
    payload = {"guard": state["guard"], "version": state["version"], "action": "accept", "job": jid}
    assert client.post("/tech", data={**payload, "tech": first}).status_code == 302
    duplicate = client.post("/tech", data={**payload, "tech": second})
    assert duplicate.status_code == 409 and "Mission déjà prise" in duplicate.text
    winner = guests[key]["jobs"][jid]
    assert winner["technicien"] == first and not winner.get("offer")
    assert winner["phase"] == "planned" and "departed" not in winner
    assert winner["reservation"]["ref"] == "REGUL-KAL-100"
    assert not winner["reservation"]["provisional"]
    assert "Mission déjà prise" in client.get(f"/tech?job={jid}&tech={second}").text


@pytest.mark.parametrize(("priority", "delay", "limit"), [("P2", 10, 30), ("P3", 120, 720)])
def test_circle_timing(priority: str, delay: int, limit: int) -> None:
    state = visit()
    job = state["jobs"]["PLAN-2026-0031"]
    job.update(priorite=priority, senior_required=True)
    operations.propose(state, job)
    assert job["offer"]["opens"] == state["now"] + timedelta(minutes=delay)
    assert job["offer"]["expires"] == state["now"] + timedelta(minutes=limit)
    state["now"] += timedelta(minutes=delay)
    operations.tick(state)
    assert job["offer"]["circle"] == 2


def test_previous_work_duration_and_route_override_the_standard_slot() -> None:
    state = visit()
    previous = state["jobs"]["PLAN-2026-0048"]
    state["jobs"] = {previous["planif_id"]: previous}
    target = dict(previous, planif_id="TEST", creneau_prevu="15:30-17:30", piece_attendue="")

    def arrival() -> datetime | None:
        return next((row["arrival"] for row in dispatch.candidates(state, target) if row["tech"] == "E099"), None)

    previous.update(type="preventive")
    assert arrival() == datetime(2026, 12, 4, 16, 30)
    target["travel_minutes"] = 20
    assert arrival() == datetime(2026, 12, 4, 16, 6)
    previous.update(type="revisite")
    assert arrival() == datetime(2026, 12, 4, 15, 30)
    previous.update(work_end=datetime(2026, 12, 4, 17), delay=15)
    assert arrival() is None
