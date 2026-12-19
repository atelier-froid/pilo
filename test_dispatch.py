from __future__ import annotations

from collections import Counter
from copy import deepcopy
from datetime import datetime
from typing import Any

from dispatch import allocate, candidates, scan
from evidence import read_csv


def fixture_jobs() -> dict[str, dict[str, Any]]:
    return {
        row["planif_id"]: dict(row)
        for row in read_csv("interventions/interventions_planifiees")
    }


def test_scan_matches_replay_counts_and_sources() -> None:
    jobs = fixture_jobs()
    result = scan(jobs)

    assert len(jobs) == 190
    assert len(result["overlaps"]) == 20
    assert sum(len(group) for group in result["overlaps"]) == 42
    assert len(result["waiting"]) == 43
    assert Counter(result["waiting"].values()) == {
        "Dépôt local": 15,
        "Véhicule local": 8,
        "Dépôt de l'autre agence": 7,
        "Véhicule de l'autre agence": 1,
        "Aucun stock enregistré": 12,
    }
    assert result["stock"]["REGUL-GLA-100"] == {
        "Gennevilliers": 0,
        "Vénissieux": 2,
    }
    assert result["waiting"]["PLAN-2026-0024"] == "Dépôt de l'autre agence"

    jobs["PLAN-2026-0024"]["held"] = True
    assert len(scan(jobs)["waiting"]) == 42


def test_candidates_filter_schedule_and_rank_travel() -> None:
    jobs = fixture_jobs()
    state = {"now": datetime(2026, 12, 1, 7, 30), "jobs": jobs}
    job = {
        "date_prevue": "2026-12-04",
        "creneau_prevu": "13:30-15:30",
        "agence": "Gennevilliers",
        "priorite": "P1",
        "type": "depannage",
    }
    result = candidates(state, job)
    assert result
    assert [item["minutes"] for item in result] == sorted(
        item["minutes"] for item in result
    )
    assert all("hypothèse de replay" in item["reason"] for item in result)
    techs = [item["tech"] for item in result]
    assert "E052" not in techs
    assert "E072" not in techs

    with_part = {**job, "piece_attendue": "COMP-KAL-114"}
    part_result = candidates(state, with_part)
    assert part_result
    by_tech = {item["tech"]: item for item in part_result}
    reference_tech = next(item["tech"] for item in result if item["tech"] in by_tech)
    first_minutes = next(
        item["minutes"] for item in result if item["tech"] == reference_tech
    )
    assert by_tech[reference_tech]["minutes"] == first_minutes + 15
    assert "retrait" in by_tech[reference_tech]["reason"]


def test_candidates_protect_priority_and_respect_skill_and_clock() -> None:
    jobs = fixture_jobs()
    state = {"now": datetime(2026, 12, 1, 7, 30), "jobs": jobs}
    p1_id = "PLAN-2026-0173"
    p2_id = "PLAN-2026-0009"
    p1_candidates = candidates(state, jobs[p1_id])
    p2_candidates = candidates(state, jobs[p2_id])
    assert "E054" in {item["tech"] for item in p1_candidates}
    assert "E054" not in {item["tech"] for item in p2_candidates}

    cuisine_job = {
        "date_prevue": "2026-12-04",
        "creneau_prevu": "08:00-10:00",
        "agence": "Vénissieux",
        "competence": "cuisine",
    }
    cuisine = candidates(state, cuisine_job)
    assert cuisine
    staff = {row["matricule"]: row for row in read_csv("rh/salaries")}
    assert "cuisine" in staff[cuisine[0]["tech"]]["poste"].lower()
    assert any("frigoriste" in staff[item["tech"]]["poste"] for item in cuisine)
    unrestricted = candidates(state, {**cuisine_job, "competence": ""})
    assert {item["tech"] for item in cuisine} == {item["tech"] for item in unrestricted}

    late_state = {"now": datetime(2026, 12, 5, 9, 50), "jobs": jobs}
    late_job = {
        "date_prevue": "2026-12-05",
        "creneau_prevu": "08:00-10:00",
        "agence": "Gennevilliers",
    }
    assert candidates(late_state, late_job) == []


def test_e054_allocation_protects_priority_and_is_pure() -> None:
    jobs = fixture_jobs()
    state = {"now": datetime(2026, 12, 1, 7, 30), "jobs": jobs}
    before = deepcopy(jobs)
    available = datetime(2026, 12, 1, 7, 30)

    assert set(allocate(state, "REGUL-GLA-100", 2, available)) == {
        "PLAN-2026-0024",
        "PLAN-2026-0089",
    }
    assert jobs == before
    assert allocate(state, "REGUL-GLA-100", 1, available) == ["PLAN-2026-0024"]
    assert allocate(state, "REGUL-GLA-100", 0, available) == []

    jobs["PLAN-2026-0024"]["held"] = True
    assert allocate(state, "REGUL-GLA-100", 2, available) == ["PLAN-2026-0089"]
    jobs["PLAN-2026-0089"]["held"] = True
    assert allocate(state, "REGUL-GLA-100", 2, available) == []


def test_allocation_compares_transfer_time_without_overholding() -> None:
    jobs = fixture_jobs()
    state = {"now": datetime(2026, 12, 1, 7, 30), "jobs": jobs}

    late = datetime(2026, 12, 4, 15, 15)
    assert allocate(state, "REGUL-GLA-100", 2, late) == ["PLAN-2026-0040"]
    early = datetime(2026, 12, 4, 12, 0)
    assert allocate(state, "REGUL-GLA-100", 2, early) == [
        "PLAN-2026-0024",
        "PLAN-2026-0089",
    ]
    assert allocate(state, "REGUL-GLA-100", 2, datetime(2026, 12, 5, 12, 0)) == []
