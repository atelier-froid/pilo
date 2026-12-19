"""Replay signed reports against real bookings and pickup events from the export."""

from copy import deepcopy
from datetime import datetime, timedelta

import pytest

import field
import operations
from evidence import read_csv
from test_booking_acceptance import LEAK, approve_price, describe, reserve, visit

PARIS = "PLAN-2026-0008"
LYON = "PLAN-2026-0031"
SIGNED = {"tech_signature": "Technicien", "customer_signature": "Client"}


def arrive(job_id: str) -> dict:
    jobs = {
        row["planif_id"]: row
        for row in read_csv("interventions/interventions_planifiees")
    }
    job = jobs[job_id]
    state: dict = {
        "now": datetime.fromisoformat(job["date_prevue"] + "T07:30"),
        "jobs": jobs,
        "alerts": {},
        "outbox": {},
    }
    for action in ("pickup", "depart", "arrive"):
        operations.handle(
            state,
            {
                "action": action,
                "job": job_id,
                "tech": job["technicien"],
                "location": "simulated",
            },
        )
    assert not operations.info(state, job)["marker"]
    return state


def act(state: dict, action: str, job: str = LYON, **form: str) -> None:
    field.handle(state, {"action": action, "job": job, **form})


@pytest.mark.parametrize(
    ("job", "part", "expected", "status"),
    [(PARIS, "COMP-KAL-114", 71811, "review"), (LYON, "REGUL-KAL-100", 35722, "ready")],
)
def test_approved_return_replayed_offline(
    job: str, part: str, expected: int, status: str
) -> None:
    state = arrive(job)
    act(state, "prepare_quote", job)
    quote = state["quotes"][f"DEV-{job}"]
    assert quote["total"] == expected
    with pytest.raises(ValueError):
        act(
            state,
            "approve_quote",
            LYON if job == PARIS else PARIS,
            quote_id=quote["id"],
            code=quote["code"],
        )
    act(state, "approve_quote", job, code=quote["code"])
    act(state, "save_offline", job, part_ref=part, **SIGNED)
    assert not state["field_stock"] and not state["drafts"]
    for _ in range(2):
        act(state, "sync_offline", job)
    assert len(state["drafts"]) == len(state["field_stock"]) == 1
    draft = state["drafts"][f"BRO-{job}"]
    assert draft["total"] == sum(draft["lines"].values()) == expected
    assert draft["status"] == status
    if job == PARIS:
        assert "FA2026-013806" in draft["reason"]
    movement = state["field_stock"][f"{job}:{part}"]
    assert movement["qty"] == 1 and movement["allocations"][0]["type"] == "retrait"


def test_signature_cannot_cover_changed_work() -> None:
    state = arrive(LYON)
    act(state, "sign_technician", tech_signature="E099", note="Contrôle")
    with pytest.raises(ValueError):
        act(state, "sign_customer", customer_signature="Client", elapsed_min="120")
    act(state, "submit_report", elapsed_min="120")
    assert not state["reports"][LYON]["tech_signature"]
    assert not state["drafts"] and not state["field_stock"]
    act(state, "submit_report", **SIGNED)
    assert not state["field_stock"]
    assert state["jobs"][LYON]["reservation_status"] == "liberee"
    assert state["drafts"][f"BRO-{LYON}"]["total"] == 17200


def test_signed_correction_replaces_quantity_and_preserves_service_date() -> None:
    state = arrive(LYON)
    act(state, "submit_report", parts="REGUL-KAL-100:2", **SIGNED)
    first = deepcopy(state["reports"][LYON]["versions"][0])
    original_day = state["now"].date()
    state["now"] += timedelta(days=4)
    act(state, "reopen_report")
    act(state, "submit_report", parts="REGUL-KAL-100:1")
    assert state["reports"][LYON]["status"] == "awaiting_signatures"
    act(state, "sign_technician", tech_signature="E099")
    stamp = state["reports"][LYON]["tech_signed_at"]
    state["now"] += timedelta(minutes=5)
    act(state, "sign_customer", customer_signature="Client")
    old, new = state["reports"][LYON]["versions"]
    assert old == first and new["version"] == 2
    assert new["tech_signed_at"] == stamp != new["customer_signed_at"]
    assert state["field_stock"][f"{LYON}:REGUL-KAL-100"]["qty"] == 1
    assert state["drafts"][f"BRO-{LYON}"]["date"] == original_day
    assert state["drafts"][f"BRO-{LYON}"]["total"] == 35722
    act(state, "reopen_report")
    act(state, "submit_report", parts="", **SIGNED)
    assert not state["field_stock"] and len(state["drafts"]) == 1


def test_quote_revision_requires_new_code_and_version() -> None:
    state = arrive(LYON)
    act(state, "prepare_quote")
    quote = state["quotes"][f"DEV-{LYON}"]
    code = quote["code"]
    act(state, "revise_quote")
    assert quote["code"] != code
    with pytest.raises(ValueError):
        act(state, "approve_quote", code=code)
    with pytest.raises(ValueError):
        act(state, "approve_quote", quote_id=quote["id"] + ":v1", code=quote["code"])
    act(state, "approve_quote", code=quote["code"])
    with pytest.raises(ValueError):
        act(state, "approve_quote", code=quote["code"])
    act(state, "submit_report", parts="REGUL-KAL-100:2", **SIGNED)
    assert quote["status"] == "pending" and quote["version"] == 3
    assert state["drafts"][f"BRO-{LYON}"]["status"] == "review"


@pytest.mark.parametrize(
    ("reason", "day", "expected"),
    [("devis", 1, 180762), ("etancheite", 5, 13500), ("depannage", 5, 19800)],
)
def test_booked_price_survives_closeout(reason: str, day: int, expected: int) -> None:
    state = visit("411LY2132" if reason == "devis" else "411LY1704")
    state["now"] = datetime(2026, 12, day, 7, 30)
    if reason == "devis":
        view = describe(state, reason, machine="EQ-280161", quote_id="DLY-260388")
    else:
        view = describe(state, reason, machine="EQ-272478", symptom=LEAK)
        approve_price(state)
    job = reserve(state, view)
    job_id = job["planif_id"]
    for action in ("depart", "arrive"):
        operations.handle(
            state,
            {
                "job": job_id,
                "action": action,
                "tech": job["technicien"],
                "location": "manual",
            },
        )
    act(state, "submit_report", job_id, **SIGNED)
    assert (
        state["drafts"][f"BRO-{job_id}"]["total"] == job["price"]["total"] == expected
    )
