"""Route coverage, sharing boundaries and arrival estimates on the replay."""

from datetime import datetime

import operations
import roads
from app import MOREL, fresh


def test_routes_match_the_replay_and_share_only_the_final_section():
    s = fresh()
    missing = set()
    for jid, job in s["jobs"].items():
        info = operations.info(s, job)
        view = roads.map_view(info)
        if "line" not in view:
            missing.add(jid)
            assert info["leg"]["origin"] == info["leg"]["area"]
            assert info["minutes"] == 44
            continue
        assert info["minutes"] == view["duration"]
        for pair in view["line"].split():
            x, y = map(float, pair.split(","))
            assert 0 <= x < view["width"] and 0 <= y < view["height"]
        public = roads.map_view(dict(info, marker=True), shared=True)
        if "line" in public:
            assert not public["origin"]
            assert public["start"] != view["start"]
            assert public["end"] == view["end"]
            assert public["marker"] == roads.map_view(dict(info, marker=True))["marker"]
    assert missing == {f"PLAN-2026-{n:04}" for n in (82, 179, 78, 184)}


def test_never_route_between_identical_centres(monkeypatch):
    s = fresh()
    job = s["jobs"]["PLAN-2026-0184"]
    monkeypatch.setitem(roads._routes(), "Lyon 3e|Lyon 3e", {"minutes": 1})
    job.update(drive_origin="Lyon 3e", phase="arrived")
    assert roads.leg(job, [])["route"] is None


def test_missing_address_never_invents_a_departure():
    job = {"agence": "Gennevilliers", "client_ref": "inconnu"}
    assert roads.leg(job, [])["route"] is None
    assert roads.minutes(job, []) == 44
    assert "line" not in roads.map_view({"leg": roads.leg(job, [])})


def test_route_frozen_after_departure():
    s = fresh()
    job = s["jobs"][MOREL]
    s["now"] = datetime(2026, 12, 4, 15, 10)
    for action in ("pickup", "depart"):
        operations.handle(
            s, {"job": MOREL, "action": action, "location": "simulated", "tech": "E099"}
        )
    before = operations.info(s, job)
    assert before["minutes"] == 20
    s["jobs"][before["previous"]]["phase"] = "cancelled"
    after = operations.info(s, job)
    assert before["leg"] == after["leg"]
    assert before["eta"] == after["eta"]
    operations.handle(s, {"job": MOREL, "action": "arrive", "tech": "E099"})
    arrived = operations.info(s, job)
    assert arrived["leg"] == before["leg"]
    assert arrived["minutes"] == before["minutes"]
