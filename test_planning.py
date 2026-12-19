"""Verify that the list and the board reflect the same replay."""

from copy import deepcopy

import pytest

from app import CONFLICT, MOREL, board, fresh


def test_columns_partition_the_schedule_without_losing_warnings():
    state = fresh()
    before = deepcopy(state)
    page = board(state, {})
    assert state == before
    assert page["view"] == "board"
    assert page["filters"] == {}
    assert page["jid"] == MOREL
    assert list(page["cols"]) == list(page["lanes"])
    assert sorted(i for lane in page["lanes"].values() for i in lane) == sorted(
        state["jobs"]
    )
    assert {k: len(v) for k, v in page["lanes"].items()} == {
        "attention": 28,
        "stock": 43,
        "planned": 103,
        "active": 16,
        "done": 0,
    }
    assert set(page["lanes"]["stock"]) == set(page["scan"]["waiting"])
    overlap = board(state, {"show": "overlap"})
    assert set(overlap["ids"]) == page["conflicts"]
    assert CONFLICT in overlap["lanes"]["stock"]
    assert "PLAN-2026-0173" in overlap["lanes"]["attention"]


def test_filters_combine_and_keep_the_hidden_conflicting_visit_in_the_scan():
    state = fresh()
    filters = {
        "branch": "Gennevilliers",
        "show": "overlap",
        "priority": "P2",
        "assignee": "E054",
        "kind": "revisite",
        "day": "2026-12-05",
        "status": "stock",
    }
    query = filters | {"view": "list", "q": "  residence bleue "}
    page = board(state, query)
    assert page["filters"] == filters | {"q": "residence bleue"}
    assert page["view"] == "list"
    assert page["ids"] == [CONFLICT]
    assert page["jid"] == CONFLICT
    assert "PLAN-2026-0173" in page["conflicts"]
    assert board(state, query | {"view": "board"})["lanes"] == page["lanes"]
    assert board(state, query | {"branch": "Vénissieux"})["ids"] == []


@pytest.mark.parametrize(
    "term",
    [
        "séBASTIEN FOURNIER",
        "Sebastien Fournier",
        "e099",
        "411ly1704",
        "eq-272478",
        "regul-kal-100",
        "plan-2026-0031",
        "maison morel",
    ],
)
def test_search_identifiers_and_names(term):
    assert MOREL in board(fresh(), {"q": term})["ids"]


def test_unknown_filters_are_ignored_and_links_retain_the_selected_visit():
    state = fresh()
    args = {
        "branch": "",
        "q": "  ",
        "kind": "unknown",
        "day": "bad",
        "job": CONFLICT,
        "tech": "E054",
    }
    page = board(state, args)
    assert page["view"] == "detail"
    assert page["filters"] == {}
    assert len(page["ids"]) == len(state["jobs"])
    assert page["jid"] == CONFLICT
    assert board(state, args | {"view": "board"})["view"] == "board"
    state["jobs"][CONFLICT]["phase"] = "cancelled"
    after = board(state, args | {"show": "stock"})
    assert CONFLICT not in after["ids"]
    assert after["jid"] == CONFLICT
    assert CONFLICT in board(state, {"status": "done"})["ids"]


def test_replay_progress_and_unassigned_returns():
    state = fresh()
    job = state["jobs"][MOREL]
    job.update(date_prevue="", creneau_prevu="", statut="a_planifier", intervention_origine=None)
    assert MOREL in board(state, {"q": "morel"})["ids"]
    assert MOREL in board(state, {})["lanes"]["attention"]
    job.update(
        date_prevue="2026-12-04",
        creneau_prevu="15:30-17:30",
        technicien="",
        statut="planifiee",
    )
    assert MOREL in board(state, {"assignee": "none"})["lanes"]["attention"]
    job.update(technicien="E099", phase="driving", departed=state["now"])
    assert MOREL in board(state, {})["lanes"]["active"]
    job.update(phase="arrived")
    assert MOREL in board(state, {})["lanes"]["active"]
    job.update(phase="signed")
    assert MOREL in board(state, {})["lanes"]["done"]
