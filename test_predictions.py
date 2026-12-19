"""Check that optional reservations cannot block a known repair."""

import pytest

import predictions as p


def test_yield_and_recheck(monkeypatch):
    site = "Vénissieux"
    first: dict = {"agence": site, "planif_id": "a"}
    firm: dict = {"agence": site, "planif_id": "b", "piece_attendue": "REF"}
    s: dict = {"jobs": {"a": first, "b": firm}}
    source = {
        "key": "van:E001:REF",
        "quantity": 1,
        "transfer": True,
        "floor": 0,
        "location": "Véhicule E001",
    }
    monkeypatch.setattr(p, "sources", lambda job, ref: [source])
    monkeypatch.setattr(
        p, "suggestions", lambda job: [{"ref": "REF", "confidence": 0.60}]
    )
    p.reserve(s, first)
    assert first["reservation"]["provisional"]
    p.reserve(s, firm)
    assert "reservation" not in first
    assert not firm["reservation"]["provisional"]
    with pytest.raises(ValueError):
        p.collect(s, firm)
    firm["reservation"]["confirmed"] = True
    p.reserve(s, firm)
    assert firm["reservation"]["confirmed"]
    p.collect(s, firm)
    p.reserve(s, first)
    assert "reservation" not in first
    with pytest.raises(ValueError):
        p.collect(s, firm)


def test_last_depot_unit(monkeypatch):
    job: dict = {"planif_id": "a"}
    s: dict = {"jobs": {"a": job}}
    source = {
        "key": "magasin:Vénissieux:REF",
        "quantity": 1,
        "transfer": False,
        "floor": 1,
    }
    monkeypatch.setattr(p, "sources", lambda job, ref: [source])
    monkeypatch.setattr(
        p, "suggestions", lambda job: [{"ref": "REF", "confidence": 0.80}]
    )
    p.reserve(s, job)
    assert "reservation" not in job
    source["quantity"] = 2
    p.reserve(s, job)
    assert job["reservation"]["confirmed"]
    p.release(s, job)
    s["prediction_threshold"] = 0.9
    p.reserve(s, job)
    assert "reservation" not in job


def test_confirmed_receipt_supersedes_provisional_stock(monkeypatch):
    import dispatch
    import operations

    job: dict = {"planif_id":"a"}
    state: dict = {"jobs":{"a":job},"alerts":{},"now":dispatch.DEFAULT_NOW}
    source={"key":"van:E001:REF","quantity":1,"transfer":False,"floor":0}
    monkeypatch.setattr(p,"sources",lambda job,ref:[source])
    monkeypatch.setattr(p,"suggestions",lambda job:[{"ref":"REF","confidence":.80}])
    p.reserve(state,job)
    assert job["reservation"]["provisional"]
    operations._allocate(state,"REF",1,state["now"])
    assert "reservation" not in job and "suggestion:a" in state["alerts"]
    p.reserve(state,job)
    assert "reservation" not in job


def test_retry_preserves_receipt_allocation():
    job = {"held":True,"piece_attendue":"REF","statut":"en_attente_piece"}
    state = {"supply":{"REF":(1,None)},"jobs":{"job":job}}
    p.reserve(state,job)
    assert job["held"] and "reservation" not in job and "alerts" not in state


def test_real_history():
    job: dict = {
        "equipement_id": "EQ-275562",
        "type": "depannage",
        "symptom": "Ne fait plus de glaçons",
        "blocking": True,
        "agence": "Vénissieux",
    }
    assert p.difficult(job)
    results = p.suggestions(job)
    assert 0 < len(results) <= 3
    assert all(0 < r["confidence"] <= 1 and r["location"] for r in results)
    assert not p.suggestions(job | {"piece_attendue": "REF"})
