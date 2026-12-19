"""Invoice lookup against the two replay ledgers."""

import finance


def test_customer_history_and_pinned_aging_bands() -> None:
    args = {"q": "411ly1464", "site": "Lyon"}
    view = finance.context({}, args)
    assert view["focus_invoice"] is None
    assert view["search"]["count"] == 11
    first = view["search"]["rows"][0]
    assert first["number"] == "LY-F2026-03641"
    assert first["relances_unknown"] and not first["can_send_reminder"]
    for state, expected in {
        "paid": 6,
        "open": 5,
        "overdue": 5,
        "not_due": 0,
        "1-13": 1,
        "14-30": 1,
        "31-60": 1,
        "61-90": 0,
        "91-180": 0,
        "180+": 2,
    }.items():
        filtered = finance.context({}, {**args, "etat": state})
        assert filtered["search"]["count"] == expected, state
        assert filtered["receivables"] == view["receivables"]
        assert filtered["reminders"] == view["reminders"]
    assert not finance.context({}, {**args, "site": "Paris"})["search"]["rows"]


def test_name_reference_and_exact_number_at_replay_date() -> None:
    number = "LY-F2026-03641"
    for query in ("le mamma ii 96", "LY26-5904", "ly-f2026-0364"):
        view = finance.context({}, {"focus": query})
        assert view["focus_invoice"] is None
        assert number in {row["number"] for row in view["search"]["rows"]}
    assert (
        finance.context({}, {"q": number.lower()})["focus_invoice"]["number"] == number
    )
    assert finance.context({}, {"q": number, "etat": "paid"})["focus_invoice"] is None
    assert finance.context({}, {"focus": "FA2026-015471"})["focus_invoice"] is None


def test_customer_and_payment_changes_are_local_to_the_replay() -> None:
    state: dict = {}
    number = "FA2026-009295"
    args = {"q": "CLI-10201", "site": "Paris", "etat": "open"}
    finance.handle(
        state, {"action": "assign_client", "number": number, "client": args["q"]}
    )
    rows = finance.context(state, args)["search"]["rows"]
    assert any(row["number"] == number and row["needs_chain_approval"] for row in rows)
    assert not any(
        row["number"] == number for row in finance.context({}, args)["search"]["rows"]
    )
    finance.handle(state, {"action": "replay_payment", "number": number})
    assert not any(
        row["number"] == number
        for row in finance.context(state, args)["search"]["rows"]
    )
    assert finance.context(state, {**args, "focus": number})["focus_invoice"]["paid"]
    assert (
        finance.context(state, {**args, "etat": "paid"})["search"]["rows"][0]["number"]
        == number
    )


def test_filter_only_preserves_draft_scope_and_recovers_invalid_page() -> None:
    for offset in ("bad", "-12", "999999"):
        view = finance.context({}, {"site": "Lyon", "etat": "open", "debut": offset})
        assert view["agence"] == "" and view["vue"] == "all"
        assert view["search"]["start"] == 0
        assert (
            view["search"]["count"]
            == view["receivables"]["by_branch"]["Vénissieux"]["count"]
        )
        assert len(view["search"]["rows"]) == 12
        assert all(
            row["city"] == "Lyon" and not row["paid"] for row in view["search"]["rows"]
        )
