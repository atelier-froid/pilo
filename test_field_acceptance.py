"""Replay signed reports against real bookings and pickup events from the export."""

from copy import deepcopy
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

import customer
import field
import finance
import operations
from app import app
from evidence import read_csv
from test_app import post
from test_app import state as workspace_state
from test_booking_acceptance import LEAK, approve_price, describe, reserve, visit

PARIS = "PLAN-2026-0008"
LYON = "PLAN-2026-0031"
SIGNED = {"tech_signature": "Technicien", "customer_signature": "Client"}


def work(state: dict, job_id: str, minutes: int = 60) -> None:
    act(state, "start_labor", job_id)
    state["now"] += timedelta(minutes=minutes)
    act(state, "end_labor", job_id)


def arrive(job_id: str, *, perform_work: bool = True) -> dict:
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
        if action == "pickup" and not job["piece_attendue"]:
            continue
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
    if perform_work:
        work(state, job_id)
    return state


def test_started_minute_matches_form_and_signatures():
    job = "PLAN-2026-0145"
    state = arrive(job,perform_work=False)
    act(state,"start_labor",job)
    state["now"] += timedelta(hours=1,seconds=1)
    act(state,"end_labor",job)
    minutes = field.context(state,{"job":job})["default_elapsed"]
    assert minutes == 61
    act(state,"sign_technician",job,elapsed_min=str(minutes),tech_signature="Technicien")
    act(state,"sign_customer",job,customer_signature="Client")
    assert state["reports"][job]["measured_min"] == 61
    assert state["reports"][job]["corrected_min"] is None
    assert state["drafts"][f"BRO-{job}"]["total"] == 7900+13800


@pytest.mark.parametrize(("minutes", "labor"), [(65, 13800), (25, 9200)])
def test_paris_clock_excludes_travel_and_rounds_up(minutes: int, labor: int) -> None:
    job = "PLAN-2026-0145"
    state = arrive(job, perform_work=False)
    state["now"] = datetime(2026, 12, 1, 10)
    act(state, "start_labor", job)
    state["now"] += timedelta(minutes=minutes)
    with pytest.raises(ValueError):
        act(state, "submit_report", job, **SIGNED)
    act(state, "end_labor", job)
    assert field.context(state, {"job": job})["default_elapsed"] == minutes
    state["now"] += timedelta(minutes=7)
    act(state, "submit_report", job, outcome="resolu", **SIGNED)
    assert state["reports"][job]["elapsed_min"] == minutes
    assert state["drafts"][f"BRO-{job}"]["total"] == 7900 + labor


@pytest.mark.parametrize("action", ["submit_report", "sign_technician", "save_offline"])
def test_work_requires_a_completed_clock_even_with_manual_duration(action: str) -> None:
    state = arrive(LYON, perform_work=False)
    with pytest.raises(ValueError, match="début et la fin"):
        act(state, action, elapsed_min="45", confirm_elapsed="1", **SIGNED)
    act(state, "start_labor")
    with pytest.raises(ValueError, match="Terminez"):
        act(state, action, elapsed_min="45", confirm_elapsed="1", **SIGNED)
    assert not state["reports"] and not state["drafts"]


@pytest.mark.parametrize("offline", [True, False])
def test_elapsed_override_requires_confirmation_and_preserves_measured_time(
    offline: bool,
) -> None:
    state = arrive(LYON, perform_work=False)
    work(state, LYON, 65)
    action = "save_offline" if offline else "sign_technician"
    with pytest.raises(ValueError, match="Confirmez la correction"):
        act(state, action, tech_signature="E099", elapsed_min="25")
    act(state, action, tech_signature="E099", elapsed_min="25", confirm_elapsed="1")
    if offline:
        act(state, "sync_offline")
    act(state, "sign_customer", customer_signature="Client")
    signed = state["reports"][LYON]["versions"][0]
    assert (
        signed["measured_min"] == 65
        and signed["corrected_min"] == signed["elapsed_min"] == 25
    )
    assert state["drafts"][f"BRO-{LYON}"]["total"] == 8600


def booked_breakdown(premium: bool) -> tuple[dict, str]:
    state = visit("411LY1886" if premium else "411LY1704")
    view = describe(
        state, machine="EQ-275562" if premium else "EQ-272478", symptom=LEAK
    )
    if not premium:
        approve_price(state)
    job = reserve(state, view)
    operations.handle(
        state,
        {"action": "accept", "job": job["planif_id"], "tech": job["offer"]["techs"][0]},
    )
    job_id = job["planif_id"]
    for action in ("depart", "arrive"):
        operations.handle(
            state,
            {
                "action": action,
                "job": job_id,
                "tech": job["technicien"],
                "location": "manual",
            },
        )
    state["now"] = datetime(2026, 12, 1, 9)
    return state, job_id


@pytest.mark.parametrize("premium", [False, True])
def test_absent_customer_gets_new_slots_and_only_applicable_travel(
    premium: bool,
) -> None:
    state, job_id = booked_breakdown(premium)
    act(
        state,
        "sign_technician",
        job_id,
        outcome="client_absent",
        tech_signature="Technicien",
    )
    if premium:
        assert not state["drafts"] and state["reports"][job_id]["service_only"]
    else:
        draft = state["drafts"][f"BRO-{job_id}"]
        assert draft["status"] == "review" and draft["lines"] == {
            "Déplacement Lyon": 6900
        }
    slots = field.context(state, {"job": job_id})["followup_slots"]
    assert slots and slots[0]["label"] in state["outbox"][f"field:{job_id}:reschedule:v1"]


@pytest.mark.parametrize(
    ("job_id", "amount"), [("PLAN-2026-0152", 9200), ("PLAN-2026-0174", 0)]
)
def test_missing_part_first_visit_plan_coverage(job_id: str, amount: int) -> None:
    state = arrive(job_id)
    act(state, "submit_report", job_id, outcome="piece_manquante", **SIGNED)
    assert state["supply_tasks"][f"SUP-{job_id}"]["status"] == "a_identifier"
    if amount:
        assert state["drafts"][f"BRO-{job_id}"]["total"] == amount
    else:
        assert not state["drafts"]


def test_priced_order_requires_approval_and_receipt_before_rescheduling():
    state, jid = booked_breakdown(False)
    work(state, jid)
    act(
        state,
        "submit_report",
        jid,
        outcome="piece_manquante",
        missing_ref="REGUL-KAL-100",
        missing_qty="1000",
        **SIGNED,
    )
    task = state["supply_tasks"]["SUP-" + jid]
    assert task["purchase_qty"] > 0 and task["purchase_ht"] > 0
    with pytest.raises(ValueError):
        act(state, "receive_part", jid)
    with pytest.raises(ValueError):
        act(state, "approve_purchase", jid, expected="2026-11-30")
    act(state, "approve_purchase", jid, expected="2026-12-02")
    assert task["status"] == "commandee" and not field.followup_slots(
        state, state["jobs"][jid]
    )
    assert set(state["outbox"]) == {jid + ":tracking", jid + ":depart"}
    link = state["links"][jid + ":tracking"]
    view = customer.context(state, link)["customer"]
    assert view["next_step"] == "Pièce commandée · Livraison prévue le 02/12/2026."
    act(state, "receive_part", jid)
    assert task["status"] == "recue"
    assert customer.context(state, link)["customer"]["next_step"] == "Pièce reçue."


def test_first_visit_receipt_and_return_never_double_bill_travel() -> None:
    state, job_id = booked_breakdown(False)
    work(state, job_id)
    act(
        state,
        "sign_technician",
        job_id,
        outcome="contre_visite",
        subreason="piece_manquante",
        missing_ref="REGUL-KAL-100",
        tech_signature="Technicien",
    )
    assert not state["drafts"]
    act(state, "sign_customer", job_id, customer_signature="Client")
    assert state["drafts"][f"BRO-{job_id}"]["total"] == 15500
    assert not field.context(state, {"job": job_id})["followup_slots"]
    assert state["supply_tasks"][f"SUP-{job_id}"]["sources"]["Gennevilliers"] == 3
    for _ in range(2):
        act(state, "receive_part", job_id)
    slot = field.context(state, {"job": job_id})["followup_slots"][0]
    act(state, "book_followup", job_id, date=slot["date"], slot=slot["slot"])
    scheduled = deepcopy(state)
    act(state, "receive_part", job_id)
    assert state == scheduled
    with pytest.raises(ValueError):
        act(state, "book_followup", job_id, date=slot["date"], slot=slot["slot"])
    key = f"RET-{job_id}"
    job = state["jobs"][key]
    assert job["priorite"] == state["jobs"][job_id]["priorite"]
    for action in ("pickup", "depart", "arrive"):
        operations.handle(
            state,
            {
                "job": key,
                "tech": job["technicien"],
                "action": action,
                "location": "manual",
            },
        )
    work(state, key)
    act(state, "submit_report", key, part_ref="REGUL-KAL-100", **SIGNED)
    assert state["drafts"][f"BRO-{key}"]["total"] == 8600 + 27122
    assert len(state["drafts"]) == 2 and len(state["field_stock"]) == 1


def test_senior_offer_and_replacement_diagnosis_are_separate_from_billing() -> None:
    state, job_id = booked_breakdown(False)
    work(state, job_id)
    act(
        state,
        "submit_report",
        job_id,
        outcome="contre_visite",
        subreason="a_revoir",
        reason="Diagnostic à reprendre",
        **SIGNED,
    )
    followup = state["field_followups"][job_id]
    senior = next(
        row
        for row in read_csv("rh/salaries")
        if row["matricule"] == followup["offered_to"]
    )
    assert senior["niveau_technique"] == "senior"
    assert followup["status"] == "ouvert" and not state["drafts"]
    act(state, "reopen_report", job_id)
    act(
        state,
        "submit_report",
        job_id,
        outcome="contre_visite",
        subreason="remplacement",
        diagnosis="Machine irréparable",
        **SIGNED,
    )
    quote = state["quotes"][f"REM-{job_id}"]
    assert (
        quote["diagnosis"] == "Machine irréparable" and quote["kind"] == "remplacement"
    )
    assert state["drafts"][f"BRO-{job_id}"]["total"] == 15500
    assert not state["reschedule_requests"]


@pytest.mark.parametrize("status", ["draft", "approved"])
def test_final_report_preserves_priced_replacement(status: str) -> None:
    job_id = "PLAN-2026-0174"
    state = arrive(job_id)
    details = {"outcome": "remplacement", "diagnosis": "Machine irréparable"}
    act(state, "prepare_replacement_quote", job_id, **details)
    qid = f"REM-{job_id}"
    quote = state["quotes"][qid]
    quote.update(total=40500, lines={"Machine": 40500}, status=status)
    before = deepcopy(quote)
    act(state, "submit_report", job_id, **details, **SIGNED)
    assert state["reports"][job_id]["replacement_quote_id"] == qid
    assert state["quotes"][qid] == before


@pytest.mark.parametrize(
    ("job_id", "amount"),
    [("PLAN-2026-0145", 17100), ("PLAN-2026-0152", 9200), ("PLAN-2026-0174", 0)],
)
def test_replacement_diagnosis_is_billed_separately_by_plan(
    job_id: str, amount: int
) -> None:
    state = arrive(job_id, perform_work=False)
    work(state, job_id, 45)
    job = state["jobs"][job_id]
    if amount == 17100:
        act(state, "prepare_quote", job_id)
        visit_quote = state["quotes"][f"DEV-{job_id}"]
        act(state, "approve_quote", job_id, code=visit_quote["code"])
    act(
        state,
        "submit_report",
        job_id,
        outcome="remplacement",
        diagnosis="Machine irréparable",
        **SIGNED,
    )
    report = state["reports"][job_id]
    replacement = state["quotes"][report["replacement_quote_id"]]
    assert replacement["diagnosis"] == "Machine irréparable"
    assert replacement["total"] is None and not replacement["lines"]
    assert "code" not in replacement and replacement["status"] == "draft"
    if amount == 17100:
        assert visit_quote["status"] == "approved" and job["approved"]
        assert sorted(state["drafts"][f"BRO-{job_id}"]["lines"].values()) == [
            7900,
            9200,
        ]
    finance.tick(state)
    if not amount:
        assert report["service_only"] and not state["drafts"]
        return
    key = f"BRO-{job_id}"
    assert state["drafts"][key]["total"] == amount
    assert state["drafts"][key]["status"] == "ready"
    del state["drafts"][key]
    finance.tick(state)
    assert state["drafts"][key]["total"] == amount
    finance.handle(state, {"action": "approve_draft", "id": key})
    assert state["drafts"][key]["status"] == "issued"
    assert replacement["status"] == "draft"


def test_scheduled_prequote_visit_is_free_even_when_replacement_is_needed() -> None:
    jid = "PLAN-2026-0145"
    state = arrive(jid)
    state["jobs"][jid]["type"] = "visite_devis"
    act(
        state,
        "submit_report",
        jid,
        outcome="remplacement",
        diagnosis="Hors service",
        **SIGNED,
    )
    report = state["reports"][jid]
    assert report["service_only"] and not state["drafts"]
    assert (
        state["quotes"][report["replacement_quote_id"]]["diagnosis"] == "Hors service"
    )
    del report["service_only"]
    finance.tick(state)
    assert not state["drafts"]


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
    act(state, "submit_report", elapsed_min="120", confirm_elapsed="1")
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
    accepted = deepcopy(state)
    approved_code = quote["code"]
    act(state, "approve_quote", code=approved_code)
    assert state == accepted
    with pytest.raises(ValueError):
        act(state, "decline_quote", code=approved_code)
    act(state, "submit_report", parts="REGUL-KAL-100:2", **SIGNED)
    with pytest.raises(ValueError):
        act(state, "approve_quote", code=approved_code)
    assert quote["status"] == "pending" and quote["version"] == 3
    assert state["drafts"][f"BRO-{LYON}"]["status"] == "review"


def test_invoice_reference_blocks_even_if_matching_metadata_is_missing() -> None:
    rows = {
        "FA-REF": {"intervention_id": LYON, "montant_ht": "NaN"},
        "LY-REF": {"Réf. bon": LYON, "Date": "?", "Total HT": "250,00"},
    }
    with patch.object(field, "invoices", return_value=rows):
        field._invoice_index.cache_clear()
        try:
            clients, refs = field._invoice_index()
            assert not clients and len(refs[LYON]) == 2
            state = arrive(LYON)
            act(state, "prepare_quote")
            act(state, "approve_quote", code=state["quotes"][f"DEV-{LYON}"]["code"])
            act(state, "submit_report", part_ref="REGUL-KAL-100", **SIGNED)
            draft = state["drafts"][f"BRO-{LYON}"]
            assert draft["status"] == "review"
            assert all(ref in draft["reason"] for ref in rows)
        finally:
            field._invoice_index.cache_clear()


def test_reopen_and_reprice_preserve_installed_extra_parts() -> None:
    client = app.test_client()
    client.get("/")
    path = f"/field?job={LYON}"
    post(client, "pickup")
    post(client, "depart", location="manual")
    post(client, "arrive")
    post(client, "start_labor", path)
    post(client, "clock", when="2026-12-01T08:30")
    post(client, "end_labor", path)
    form = {
        "qty_REGUL-KAL-100": "1",
        "extra_ref_1": "SONDE-UNI-100",
        "extra_qty_1": "2",
        "extra_ref_2": "",
        "extra_qty_2": "",
        "elapsed_min": "60",
    }
    post(client, "submit_report", path, **form, **SIGNED)
    post(client, "reopen_report", path)
    for action in ("prepare_quote", "submit_report"):
        html = client.get(path).text
        assert 'name="extra_ref_1" value="SONDE-UNI-100"' in html
        assert 'name="extra_qty_1" value="2"' in html
        post(client, action, path, **form, **SIGNED)
    state = workspace_state(client)
    assert state["reports"][LYON]["status"] == "signed"
    assert state["field_stock"][f"{LYON}:SONDE-UNI-100"]["qty"] == 2
    assert state["quotes"][f"DEV-{LYON}"]["total"] == 35722 + 2 * 1539
    assert state["drafts"][f"BRO-{LYON}"]["total"] == 35722 + 2 * 1539


def test_offline_replay_keeps_original_workspace_revision() -> None:
    client = app.test_client()
    client.get("/")
    path = f"/field?job={LYON}"
    post(client, "pickup")
    post(client, "depart", location="manual")
    post(client, "arrive")
    post(client, "start_labor", path)
    post(client, "clock", when="2026-12-01T08:35")
    post(client, "end_labor", path)
    assert 'name="elapsed_min" value="65"' in client.get(path).text
    post(client, "save_offline", path, note="Essai", offline_id="saved")
    assert 'data-offline-id="saved"' in client.get(path).text
    version = workspace_state(client)["version"]
    post(
        client, "sign_technician", path, tech_signature="E099", note="Contrôle terminé"
    )
    current = deepcopy(workspace_state(client)["reports"][LYON])
    assert current["status"] == "awaiting_signatures"
    stale = post(client, "save_offline", path, version=version, note="Ancien relevé")
    assert stale.status_code == 409
    assert workspace_state(client)["reports"][LYON] == current


@pytest.mark.parametrize("outcome", ["remplacement", "piece_manquante", "a_revoir"])
def test_changed_outcome_reverses_installed_stock_and_supersedes_repair_draft(
    outcome: str,
) -> None:
    state = arrive(LYON)
    act(state, "submit_report", part_ref="REGUL-KAL-100", **SIGNED)
    key = f"BRO-{LYON}"
    assert state["field_stock"] and state["drafts"][key]["total"] == 35722
    act(state, "reopen_report")
    act(
        state,
        "submit_report",
        outcome=outcome,
        reason="Nouvelle intervention",
        **SIGNED,
    )
    assert not state["field_stock"]
    if outcome in {"piece_manquante", "remplacement"}:
        assert state["drafts"][key]["total"] == 8600
    else:
        assert key not in state["drafts"] and state["reports"][LYON]["service_only"]


@pytest.mark.parametrize("status", ["issued", "sent"])
def test_no_report_correction_after_issuance(status: str) -> None:
    state = arrive(LYON)
    act(state, "submit_report", part_ref="REGUL-KAL-100", **SIGNED)
    state["drafts"][f"BRO-{LYON}"]["status"] = status
    before = deepcopy(state)
    with pytest.raises(ValueError, match="déjà émise"):
        act(state, "reopen_report")
    assert state == before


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
    operations.handle(
        state,
        {"action": "accept", "job": job["planif_id"], "tech": job["offer"]["techs"][0]},
    )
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
    work(state, job_id)
    act(state, "submit_report", job_id, **SIGNED)
    assert (
        state["drafts"][f"BRO-{job_id}"]["total"] == job["price"]["total"] == expected
    )
