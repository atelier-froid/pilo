"""Replay accounting and reminder decisions against the pinned export."""

from datetime import date, datetime

import pytest

import finance

LYON = "LY-F2026-03641"
DISPUTE = "LY-F2025-00340"


def test_paris_first_reminder_for_a_chain_requires_approval() -> None:
    number = "FA2026-011415"
    state: dict = {}
    finance.tick(state)
    row = finance.context(state, {"focus": number})["focus_invoice"]
    assert (row["due"], row["ttc_cents"]) == (date(2026, 11, 14), 31560)
    assert row["relances_raw"] == 0 and row["needs_chain_approval"]
    key = f"reminder:{number}:1"
    assert key not in state["outbox"]
    finance.handle(state, {"action": "approve_reminder", "number": number})
    assert key in state["outbox"]
    sent = dict(state["outbox"])
    finance.tick(state)
    assert state["outbox"] == sent


def test_unknown_history_needs_confirmation_in_each_replay() -> None:
    state: dict = {}
    finance.tick(state)
    view = finance.context(state, {"focus": LYON})
    row = view["focus_invoice"]
    assert (row["due"], row["ttc_cents"]) == (date(2026, 11, 18), 23760)
    assert row["relances_unknown"] and not row["can_send_reminder"]
    assert not row["sent_steps"]
    assert view["reminders"]["first_unknown"] == {"count": 219, "cents": 14926725}
    with pytest.raises(ValueError):
        finance.handle(state, {"action": "approve_reminder", "number": LYON})
    confirm = {"action": "confirm_no_reminders", "number": LYON}
    finance.handle(state, confirm)
    sent = dict(state["outbox"])
    assert f"reminder:{LYON}:1" in sent
    finance.handle(state, confirm)
    finance.tick(state)
    assert state["outbox"] == sent
    assert finance.context({}, {"focus": LYON})["focus_invoice"]["relances_unknown"]


@pytest.mark.parametrize("hold", ["pause_reminders", "replay_payment"])
def test_confirmation_rechecks_for_a_later_hold(hold: str) -> None:
    state: dict = {}
    finance.handle(state, {"action": hold, "number": LYON})
    finance.handle(state, {"action": "confirm_no_reminders", "number": LYON})
    finance.tick(state)
    assert f"reminder:{LYON}:1" not in state["outbox"]


def test_payment_effective_on_second_reminder_day_stops_sequence() -> None:
    state: dict = {}
    finance.handle(state, {"action": "confirm_no_reminders", "number": LYON})
    finance.handle(state, {"action": "replay_payment", "number": LYON, "date": "2026-12-21"})
    state["now"] = datetime(2026, 12, 21, 9)
    finance.tick(state)
    row = finance.context(state, {"focus": LYON})["focus_invoice"]
    assert row["paid"] and row["sent_steps"] == [1]
    with pytest.raises(ValueError, match="payée"):
        finance.handle(state, {"action": "approve_reminder", "number": LYON})


def test_disputes_include_unpaid_invoices_before_the_due_date() -> None:
    state: dict = {}
    finance.tick(state)
    view = finance.context(state, {"focus": DISPUTE})
    rows = view["disputed_invoices"]
    assert len(rows) == 27 and sum(row["overdue"] for row in rows) == 18
    assert sum(row["ttc_cents"] for row in rows) == 684506
    assert view["focus_invoice"]["relances_raw"] == 4
    assert view["focus_invoice"]["paused"]
    with pytest.raises(ValueError, match="litige"):
        finance.handle(state, {"action": "approve_notice", "number": DISPUTE})


def test_identifying_an_invoice_as_a_chain_requires_approval() -> None:
    state: dict = {}
    number = "FA2026-009295"
    finance.handle(state, {"action": "assign_client", "number": number, "client": "CLI-10201"})
    finance.tick(state)
    row = finance.context(state, {"focus": number})["focus_invoice"]
    assert row["needs_chain_approval"] and not row["sent_steps"]
    finance.handle(state, {"action": "approve_reminder", "number": number})
    finance.tick(state)
    assert f"reminder:{number}:1" in state["outbox"]
    assert f"reminder:{number}:2" not in state["outbox"]


@pytest.fixture
def signed_visits() -> dict:
    state: dict = {"jobs": {}, "reports": {}, "drafts": {}, "now": datetime(2026, 12, 4, 17)}
    for jid, client, branch in (
        ("PLAN-2026-0031", "411LY1704", "Vénissieux"),
        ("PLAN-2026-0009", "CLI-20940", "Gennevilliers"),
    ):
        key = f"BRO-{jid}"
        state["jobs"][jid] = {"client_ref": client, "phase": "signed"}
        state["reports"][jid] = {
            "status": "signed", "draft_id": key,
            "tech_signature": "Technicien", "customer_signature": "Client",
        }
        state["drafts"][key] = {
            "id": key, "client": client, "branch": branch, "status": "ready",
            "date": state["now"].date(), "lines": {"Réparation": 35722}, "total": 35722,
        }
    return state


def test_rebuilt_draft_keeps_report_reference_and_issued_status(signed_visits: dict) -> None:
    state = signed_visits
    jid = "PLAN-2026-0031"
    key = state["reports"][jid]["draft_id"]
    del state["drafts"][key]
    finance.tick(state)
    draft = state["drafts"][key]
    assert draft["id"] == key
    draft.update(status="issued", number="LY-F2026-00001")
    finance.tick(state)
    assert jid not in state["drafts"]
    assert state["drafts"][key] is draft
    assert draft["status"] == "issued" and draft["number"] == "LY-F2026-00001"


def test_branch_batch_uses_existing_field_draft_and_rounds_vat(signed_visits: dict) -> None:
    state = signed_visits
    key = "BRO-PLAN-2026-0031"
    view = finance.context(state, {"focus": key})
    assert len(view["ready_drafts"]) == 2
    assert view["focus_draft"]["ttc_cents"] == 42866
    finance.handle(state, {"action": "approve_batch", "branch": "Lyon"})
    assert state["drafts"]["BRO-PLAN-2026-0009"]["status"] == "ready"
    number = state["drafts"][key]["number"]
    assert number.startswith("LY-F2026-")
    finance.handle(state, {"action": "approve_batch", "branch": "Paris"})
    finance.handle(state, {"action": "send_batch", "branch": "Vénissieux"})
    assert list(state["outbox"]) == [f"invoice:{number}"]
    assert "428,66 € TTC" in state["outbox"][f"invoice:{number}"]


@pytest.mark.parametrize("cutoff", [True, False])
def test_recheck_before_batch_manual_approval_and_correction(signed_visits: dict, cutoff: bool) -> None:
    state = signed_visits
    jid = "PLAN-2026-0031"
    key = f"BRO-{jid}"
    if cutoff:
        state["now"] = datetime(2027, 1, 15)
    else:
        state["reports"][jid]["customer_signature"] = ""
    with pytest.raises(ValueError, match="agence"):
        finance.handle(state, {"action": "approve_batch"})
    finance.handle(state, {"action": "approve_batch", "branch": "Lyon"})
    assert state["drafts"][key]["status"] == "review"
    for action in ("correct_draft", "approve_draft"):
        with pytest.raises(ValueError, match="6 semaines" if cutoff else "signatures"):
            finance.handle(state, {"action": action, "id": key, "reason": "Relecture", "total": "10"})
    assert state["drafts"][key]["total"] == 35722


def test_absence_waiver_is_only_for_initial_travel(signed_visits: dict) -> None:
    s = signed_visits
    jid = "PLAN-2026-0031"
    draft = s["drafts"]["BRO-" + jid]
    s["reports"][jid].update(outcome="client_absent", customer_signature="")
    s["jobs"][jid].update(agence="Vénissieux", equipement_id="EQ-272478", type="depannage")
    assert "Absence" in finance._billing_block(s, draft)
    draft.update(total=6900, lines={"Déplacement Lyon":6900})
    assert not finance._billing_block(s, draft)
    s["jobs"][jid]["type"]="revisite"
    assert "Absence" in finance._billing_block(s, draft)
    s["jobs"][jid].update(type="depannage",equipement_id="EQ-275562",client_ref="411LY1886")
    assert "Absence" in finance._billing_block(s,draft)


def test_fully_covered_repair_keeps_only_the_signed_report(signed_visits: dict) -> None:
    state = signed_visits
    jid = "PLAN-2026-0009"
    report = state["reports"][jid]
    del state["drafts"][report.pop("draft_id")]
    report["service_only"] = True
    finance.tick(state)
    assert list(state["drafts"]) == ["BRO-PLAN-2026-0031"]


def test_new_quote_version_blocks_an_old_draft(signed_visits: dict) -> None:
    state = signed_visits
    jid = "PLAN-2026-0031"
    state["quotes"] = {f"DEV-{jid}": {"version": 2, "status": "pending"}}
    with pytest.raises(ValueError, match="devis"):
        finance.handle(state, {"action": "approve_draft", "id": f"BRO-{jid}"})
    assert state["drafts"][f"BRO-{jid}"]["status"] == "review"
