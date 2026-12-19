"""Staff searches use the replay clock and never expose an excluded selection."""

from datetime import timedelta

import access
import followup
import leaks
from app import fresh


def test_followup_deadlines_track_replay_and_preserve_totals() -> None:
    s = fresh()
    original = followup.context(s, {})
    criteria = {"queue": "claims", "branch": "Gennevilliers", "deadline": "later"}
    ctx = followup.context(s, {**criteria, "job": "LY26-5211"})
    assert ctx["metrics"] == original["metrics"]
    assert ctx["focus"] == ctx["rows"][0]
    assert all(r["city"] == "Paris" and r["left"] > 7 for r in ctx["rows"])
    row = ctx["focus"]
    s["now"] += timedelta(days=row["left"] - 7)
    criteria.update(job=row["key"], q=row["key"].lower())
    assert followup.context(s, criteria)["focus"] is None
    criteria["deadline"] = "week"
    assert followup.context(s, criteria)["focus"]["left"] == 7
    s["now"] += timedelta(days=7)
    assert followup.context(s, criteria)["focus"]["left"] == 0
    s["now"] += timedelta(days=1)
    criteria.update(deadline="late", archive="1")
    assert followup.context(s, criteria)["focus"]["status"] == "Délai dépassé"


def test_leak_search_paginates_matches_and_ignores_stale_machine() -> None:
    s = fresh()
    criteria = {
        "branch": "Vénissieux",
        "fluid": "R404A",
        "group": "missing",
        "q": "eq-",
    }
    first = leaks.context(s, criteria)
    second = leaks.context(s, {**criteria, "offset": "40", "equipment": "EQ-106807"})
    assert second["matches"] == first["matches"] > 40
    assert second["offset"] == 40
    assert second["focus"] == second["rows"][0]
    assert all(
        row["machine"]["fluide"] == "R404A" and row["city"] == "Lyon"
        for row in second["rows"]
    )
    empty = leaks.context(s, {**criteria, "q": "EQ-106807", "equipment": "EQ-106807"})
    assert empty["focus"] is None and not empty["slots"] and not empty["rows"]
    assert empty["counts"] == first["counts"]


def test_site_search_without_text_and_invalid_page() -> None:
    criteria = {"city": "Paris 15e", "branch": "Gennevilliers"}
    first = access.context({}, criteria)
    assert first["matches"] > len(first["sites"]) == 12
    assert all(site["city"] == "Paris 15e" for site in first["sites"])
    for offset in ("-1", "5", "99999", "4" * 5000):
        assert (
            access.context({}, {**criteria, "offset": offset})["sites"]
            == first["sites"]
        )
    ctx = access.context({}, {**criteria, "client": "411LY1886", "offset": "12"})
    assert ctx["site"] is None and not ctx["machines"]
    assert not any(site in first["sites"] for site in ctx["sites"])
    assert not access.context({}, {**criteria, "branch": "Vénissieux"})["sites"]
    assert not access.context({}, {})["sites"]
